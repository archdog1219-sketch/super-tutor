"""Re-read questions imported by an older importer: restore their underlines, and turn reading questions that were saved as whole screenshots into real text plus a picture of just the graph.

Usage:  python scripts/repair-underlines.py --db <super-tutor.db> <College Board export.pdf> [more.pdf ...]

It re-reads each export into a scratch database, and for every reading question whose text now carries an underline it updates the same question
(matched by its College Board id) in your database. Nothing else about the question changes: not your answers, mistakes or flags.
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


def underlined(q) -> bool:
    texts = [q.stem_latex or "", q.passage_latex or "", *[c.text_latex for c in (q.choices or [])]]
    return any("<u>" in t for t in texts)


def _needs_update(q, current) -> bool:
    """The re-read question improves on the stored one: it has an underline, a graph kept apart from real text, or no longer needs a screenshot."""
    return underlined(q) or q.figure_image or (current.question_image and not q.question_image)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("pdfs", nargs="+", type=Path)
    args = ap.parse_args()
    fixed = figures = seen = 0
    for pdf in args.pdfs:
        with tempfile.TemporaryDirectory() as tmp:
            scratch = BankStore(Path(tmp) / "scratch.db", SAT_PACK)
            result = import_cb_export(pdf, scratch)
            for q in result.questions:
                seen += 1
                with connect(args.db) as conn:
                    row = conn.execute("SELECT payload_json FROM bank_questions WHERE id=?", (q.id,)).fetchone()
                    if row is None:
                        continue
                    current = type(q).model_validate_json(row[0])
                    if not _needs_update(q, current):
                        continue
                    current.stem_latex, current.passage_latex = q.stem_latex, q.passage_latex
                    if q.choices and any(c.text_latex for c in q.choices):
                        current.choices = q.choices
                    current.question_image, current.figure_image = q.question_image, q.figure_image
                    conn.execute("UPDATE bank_questions SET payload_json=? WHERE id=?", (current.model_dump_json(), q.id))
                    if q.figure_image and (png := scratch.get_image(q.id, "figure")):
                        conn.execute("INSERT OR REPLACE INTO bank_images VALUES (?,?,?)", (q.id, "figure", png))
                        figures += 1
                    fixed += 1
        print(f"{pdf.name}: {seen} questions read, {fixed} updated so far ({figures} graphs kept as pictures beside real text)")
    print(f"Done: {fixed} questions updated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
