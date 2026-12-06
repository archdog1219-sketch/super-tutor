"""Re-read questions imported by an older importer and bring them up to date with the current one.

Usage:  python scripts/repair-underlines.py --db <super-tutor.db> <College Board export.pdf> [more.pdf ...]

It re-reads every export (in the order given) into one scratch database, and for every question whose re-read differs from
the stored one it updates the same question (matched by its College Board id) in your database: its words, underlines,
answer choices, the graph kept apart from real text, and the small equation pictures. A question the importer now leaves
out (a later copy of another question, or one whose PDF printed a math error) is removed, unless you have already
answered, flagged or saved it. Questions the tutor wrote with a dollar amount written as math ("$\\$35$", which garbles on
the page) get it as plain text. Nothing about your own work changes: not your answers, mistakes or flags.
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


_PICTURES = "(kind IN ('figure','question') OR kind LIKE 'eq%')"


def _pictures(conn, qid: str) -> dict[str, bytes]:
    """The graph, each equation, and the whole question for the tutor."""
    return {kind: bytes(png) for kind, png in conn.execute(f"SELECT kind, png FROM bank_images WHERE question_id=? AND {_PICTURES}", (qid,))}


def _needs_update(q, current, pictures_differ: bool = False) -> bool:
    """The re-read question (or one of its pictures) differs from the stored one, and is not a whole-page picture replacing working text."""
    if all(getattr(q, f) == getattr(current, f) for f in _SHOWN) and not pictures_differ:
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
                    pictures = _pictures(sconn, q.id)
                    if not _needs_update(q, current, pictures != _pictures(conn, q.id)):
                        continue
                    for f in _SHOWN:
                        setattr(current, f, getattr(q, f))
                    conn.execute("UPDATE bank_questions SET payload_json=? WHERE id=?", (current.model_dump_json(), q.id))
                    # the pictures that go with the new text: the graph, each equation, and the whole question for the tutor
                    conn.execute(f"DELETE FROM bank_images WHERE question_id=? AND {_PICTURES}", (q.id,))
                    for kind, png in pictures.items():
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
    money = _unwrap_money_in_generated(db)
    for line in kept_in_use:
        print(f"  kept because you have used it: {line}")
    print(f"Done: {fixed} questions updated, {removed} removed, {money} written questions with a dollar amount written as math fixed.")
    return {"updated": fixed, "removed": removed, "money": money}


def _unwrap_money_in_generated(db: Path) -> int:
    """Questions the tutor wrote before it was caught: "$\\$35$" garbles on the page, "\\$35" reads as $35."""
    from supertutor.bank import BankQuestion
    from supertutor.desmos import strip_choice_labels
    from supertutor.mathlint import unwrap_money

    count = 0
    with connect(db) as conn:
        for qid, payload in conn.execute("SELECT id, payload_json FROM bank_questions WHERE generated=1").fetchall():
            q = BankQuestion.model_validate_json(payload)
            q.stem_latex = unwrap_money(q.stem_latex)
            q.passage_latex = q.passage_latex and unwrap_money(q.passage_latex)
            q.rationale_text = q.rationale_text and unwrap_money(q.rationale_text)
            q.desmos_method = q.desmos_method and unwrap_money(q.desmos_method)
            for c in q.choices or []:
                c.text_latex = unwrap_money(c.text_latex)
            if q.choices:
                for c, text in zip(q.choices, strip_choice_labels([c.text_latex for c in q.choices])):
                    c.text_latex = text
            if q.model_dump_json() != BankQuestion.model_validate_json(payload).model_dump_json():
                conn.execute("UPDATE bank_questions SET payload_json=? WHERE id=?", (q.model_dump_json(), qid))
                print(f"  {qid}: written question tidied (dollar amounts, choice letters)")
                count += 1
    return count


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("pdfs", nargs="+", type=Path)
    args = ap.parse_args()
    repair(args.db, args.pdfs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
