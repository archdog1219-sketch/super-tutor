"""The SAT question bank: schema plus a small SQLite store."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from supertutor.db import connect
from supertutor.pack import ExamPack


class Choice(BaseModel):
    label: str
    text_latex: str


class BankQuestion(BaseModel):
    id: str
    skill_id: str
    kind: Literal["mcq", "grid_in"]
    difficulty: Literal["easy", "medium", "hard"] | None = None
    stem_latex: str
    #: Reading passage / table / figure text shown beside the question, when the question has one.
    passage_latex: str | None = None
    choices: list[Choice] | None = None
    key: str
    source: str
    generated: bool = False
    #: Official explanation: text, or an image kept in the bank's image table (math and figure questions).
    rationale_text: str | None = None
    #: When true the question itself is an image (equations and figures are not text); see ``BankStore.get_image``.
    question_image: bool = False
    #: A graph or table kept as a picture beside text that is real, highlightable words (``bank_images`` kind ``figure``).
    figure_image: bool = False
    #: How many small equation pictures sit inside the text (``bank_images`` kinds ``eq0``, ``eq1`` ...). The whole question is kept as ``question`` for the tutor.
    equation_images: int = 0
    rationale_image: bool = False
    #: ``"desmos"`` for a question made to be solved with the Desmos calculator.
    tool: Literal["desmos"] | None = None
    #: For such a question, the steps to take on Desmos. Shown only after it is answered.
    desmos_method: str | None = None


def validate_question(q: BankQuestion, pack: ExamPack) -> None:
    """Raise ValueError when a question cannot be graded or filed."""
    if not q.key.strip():
        raise ValueError(f"{q.id}: question has no answer key")
    try:
        pack.skill(q.skill_id)
    except KeyError:
        raise ValueError(f"{q.id}: unknown skill {q.skill_id!r}") from None
    if q.kind == "mcq" and not q.choices:
        raise ValueError(f"{q.id}: multiple-choice question has no choices")


class BankStore:
    def validate(self, q: BankQuestion) -> None:
        """Raise ValueError if this question cannot be filed in this bank."""
        validate_question(q, self._pack)

    def __init__(self, db_path: Path, pack: ExamPack):
        self._path = db_path
        self._pack = pack
        with connect(db_path) as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS bank_questions (
                    id TEXT PRIMARY KEY, skill_id TEXT NOT NULL, kind TEXT NOT NULL,
                    difficulty TEXT, payload_json TEXT NOT NULL,
                    generated INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL)"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS bank_images (
                    question_id TEXT NOT NULL, kind TEXT NOT NULL, png BLOB NOT NULL,
                    PRIMARY KEY (question_id, kind))"""
            )

    def add_many(self, qs: list[BankQuestion]) -> int:
        for q in qs:
            validate_question(q, self._pack)
        inserted = 0
        with connect(self._path) as conn:
            for q in qs:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO bank_questions VALUES (?,?,?,?,?,?,?)",
                    (q.id, q.skill_id, q.kind, q.difficulty, q.model_dump_json(), int(q.generated), q.source),
                )
                inserted += cur.rowcount
        return inserted

    def add_with_images(self, items: list[tuple[BankQuestion, dict[str, bytes]]]) -> int:
        """Add questions together with their images (kind -> PNG bytes). Existing questions are left as they are."""
        for q, _ in items:
            validate_question(q, self._pack)
        inserted = 0
        with connect(self._path) as conn:
            for q, images in items:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO bank_questions VALUES (?,?,?,?,?,?,?)",
                    (q.id, q.skill_id, q.kind, q.difficulty, q.model_dump_json(), int(q.generated), q.source),
                )
                inserted += cur.rowcount
                for kind, png in images.items():
                    conn.execute("INSERT OR REPLACE INTO bank_images VALUES (?,?,?)", (q.id, kind, png))
        return inserted

    def get_image(self, qid: str, kind: str) -> bytes | None:
        with connect(self._path) as conn:
            row = conn.execute("SELECT png FROM bank_images WHERE question_id=? AND kind=?", (qid, kind)).fetchone()
        return bytes(row[0]) if row else None

    def get(self, qid: str) -> BankQuestion | None:
        with connect(self._path) as conn:
            row = conn.execute("SELECT payload_json FROM bank_questions WHERE id=?", (qid,)).fetchone()
        return BankQuestion.model_validate_json(row[0]) if row else None

    def pick_tool(self, tool: str, *, exclude: set[str], n: int = 1) -> list[BankQuestion]:
        """Random questions made for a tool (Desmos), skipping the excluded ones."""
        with connect(self._path) as conn:
            rows = conn.execute("SELECT payload_json FROM bank_questions WHERE source=? ORDER BY RANDOM()", (f"{tool}-ai",)).fetchall()
        found = [BankQuestion.model_validate_json(r[0]) for r in rows]
        return [q for q in found if q.id not in exclude][:n]

    def pick(
        self, skill_ids: list[str], *, exclude: set[str], n: int, difficulty: str | None = None
    ) -> list[BankQuestion]:
        if not skill_ids or n <= 0:
            return []
        marks = ",".join("?" * len(skill_ids))
        extra, args = ("AND difficulty=?", [*skill_ids, difficulty]) if difficulty else ("", list(skill_ids))
        with connect(self._path) as conn:
            ids = [
                r[0]
                for r in conn.execute(
                    f"SELECT id FROM bank_questions WHERE skill_id IN ({marks}) {extra} ORDER BY RANDOM()", args
                ).fetchall()
                if r[0] not in exclude
            ][:n]
            rows = [conn.execute("SELECT payload_json FROM bank_questions WHERE id=?", (i,)).fetchone() for i in ids]
        return [BankQuestion.model_validate_json(r[0]) for r in rows]

    def counts_by_skill(self) -> dict[str, int]:
        with connect(self._path) as conn:
            rows = conn.execute("SELECT skill_id, COUNT(*) FROM bank_questions GROUP BY skill_id").fetchall()
        return {r[0]: r[1] for r in rows}

    def difficulties(self) -> dict[str, str | None]:
        with connect(self._path) as conn:
            return {r[0]: r[1] for r in conn.execute("SELECT id, difficulty FROM bank_questions")}
