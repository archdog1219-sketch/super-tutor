"""Re-read questions imported by an older importer and bring them up to date with the current one.

Usage:  python scripts/repair-underlines.py --db <super-tutor.db> <College Board export.pdf> [more.pdf ...]

It re-reads every export (in the order given) into one scratch database, and for every question whose re-read differs from
the stored one it updates the same question (matched by its College Board id) in your database: its words, underlines,
answer choices, the graph kept apart from real text, and the small equation pictures. A question the importer now leaves
out (a later copy of another question, or one whose PDF printed a math error) is removed, unless you have already
answered, flagged or saved it. Nothing about your own work changes: not your answers, mistakes or flags.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from supertutor.bank import BankStore  # noqa: E402
from supertutor.cbexport import import_cb_export  # noqa: E402
from supertutor.db import connect  # noqa: E402
from supertutor.pack import SAT_PACK  # noqa: E402

_SHOWN = ("stem_latex", "passage_latex", "choices", "question_image", "figure_image", "equation_images", "rationale_text")


def _needs_update(q, current) -> bool:
    """The re-read question differs from the stored one, and is not a whole-page picture replacing working text."""
    if all(getattr(q, f) == getattr(current, f) for f in _SHOWN):
        return False
    # a text question saved with a blank answer box, or with the answers or words swallowed into its "graph"
    broken = current.figure_image and not current.question_image
    return not (q.question_image and not current.question_image and not broken)


def _in_use(conn) -> str:
    """Every question id the student's own work points at, as one string to search."""
    parts = []
    for sql in ("SELECT question_ref FROM attempts", "SELECT question_id FROM flagged", "SELECT question_id FROM still_learning",
                "SELECT question_id FROM resume", "SELECT question_id FROM review_done", "SELECT ids_json FROM problem_sets"):
        try:
            parts += [str(r[0]) for r in conn.execute(sql)]
        except Exception:  # noqa: BLE001 - an older database without that table has nothing in it
            continue
    return "\n".join(parts)


def repair(db: Path, pdfs: list[Path]) -> dict[str, int]:
    fixed = figures = equations = removed = 0
    kept_in_use: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        scratch = BankStore(Path(tmp) / "scratch.db", SAT_PACK)   # one for all exports, so a copy in a later export is caught
        for pdf in pdfs:
            result = import_cb_export(pdf, scratch)
            with connect(db) as conn, connect(scratch._path) as sconn:
                for q in result.questions:
                    row = conn.execute("SELECT payload_json FROM bank_questions WHERE id=?", (q.id,)).fetchone()
                    if row is None:
                        continue
                    current = type(q).model_validate_json(row[0])
                    if not _needs_update(q, current):
                        continue
                    for f in _SHOWN:
                        setattr(current, f, getattr(q, f))
                    conn.execute("UPDATE bank_questions SET payload_json=? WHERE id=?", (current.model_dump_json(), q.id))
                    # the pictures that go with the new text: the graph, each equation, and the whole question for the tutor
                    conn.execute("DELETE FROM bank_images WHERE question_id=? AND (kind IN ('figure','question') OR kind LIKE 'eq%')", (q.id,))
                    for kind, png in sconn.execute("SELECT kind, png FROM bank_images WHERE question_id=? AND (kind IN ('figure','question') OR kind LIKE 'eq%')", (q.id,)).fetchall():
                        conn.execute("INSERT OR REPLACE INTO bank_images VALUES (?,?,?)", (q.id, kind, png))
                    figures += 1 if q.figure_image else 0
                    equations += q.equation_images
                    fixed += 1
                in_use = _in_use(conn)
                for qid, why in result.skipped.items():
                    if conn.execute("SELECT 1 FROM bank_questions WHERE id=?", (qid,)).fetchone() is None:
                        continue
                    twin = result.copies.get(qid)
                    if twin and conn.execute("SELECT 1 FROM bank_questions WHERE id=?", (twin,)).fetchone() is None:
                        continue   # the copy is the only one this bank has
                    if qid in in_use or qid.removeprefix("cb-") in in_use:
                        kept_in_use.append(f"{qid} ({why})")
                        continue
                    conn.execute("DELETE FROM bank_questions WHERE id=?", (qid,))
                    conn.execute("DELETE FROM bank_images WHERE question_id=?", (qid,))
                    print(f"  removed {qid}: {why}")
                    removed += 1
            print(f"{pdf.name}: {len(result.questions)} questions read, {fixed} updated so far ({figures} graphs, {equations} equations kept as small pictures beside real text), {removed} removed")
    for line in kept_in_use:
        print(f"  kept because you have used it: {line}")
    print(f"Done: {fixed} questions updated, {removed} removed.")
    return {"updated": fixed, "removed": removed}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("pdfs", nargs="+", type=Path)
    args = ap.parse_args()
    repair(args.db, args.pdfs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
