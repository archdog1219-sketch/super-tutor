"""The tutor's own writing for the study plan: a short lesson per skill, and a read of what went wrong in a check."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path

from supertutor import llm as sat_llm
from supertutor.bank import BankQuestion
from supertutor.db import connect
from supertutor.explain_base import BASE_SYSTEM
from supertutor.llm import Task
from supertutor.mathlint import lint_math
from supertutor.style import DEFAULT_STYLE, STYLES, style_system

logger = logging.getLogger(__name__)

CHECK_MAX_IMAGES = 5   # a check has five questions, so every missed one can be shown

LESSON_SYSTEM = (
    "You are teaching one SAT skill to a student who is about to practice it. Write a short lesson, at most 300 "
    "words, in Markdown with these four headings: **What this tests**, **The key idea**, **Worked example**, "
    "**Traps to avoid**. The worked example is one original SAT-style problem solved step by step. Be concrete and "
    "specific to this skill, not general study advice. Write every mathematical expression in LaTeX inside $...$."
)
REVIEW_SYSTEM = (
    "A student just failed a short mastery check on one SAT skill. You get the questions they missed, what they "
    "answered and the correct answer. Say in 3 to 5 sentences what went wrong: the pattern across their misses, the "
    "one idea or habit to fix, and what to focus on in the practice that follows. Talk to the student directly. If "
    "images are attached they are the questions, in order; never mention images or attachments. Write every mathematical expression in LaTeX inside $...$."
)
REWRITE_SYSTEM = (
    "Rewrite the text with identical meaning, but write every mathematical expression in LaTeX inside $...$. "
    "No plain-text math (no *, no bare ^). Return only the rewritten text."
)


@dataclass
class Written:
    text: str
    model: str
    cached: bool


@dataclass
class Missed:
    question: BankQuestion
    answer: str
    image: bytes | None = None


def _asked(m: Missed, n: int) -> str:
    q = m.question
    if q.question_image:
        body = f"(question {n} is in an attached image)"
    else:
        choices = "\n".join(f"{c.label}. {c.text_latex}" for c in q.choices or [])
        body = f"{q.passage_latex + chr(10) if q.passage_latex else ''}{q.stem_latex}\n{choices}"
    given = "did not know" if m.answer.upper() == "IDK" else m.answer
    return f"Question {n}:\n{body}\nStudent answered: {given}. Correct answer: {q.key}."


class LessonService:
    def __init__(self, db_path: Path, llm=sat_llm.complete):
        self._path = db_path
        self._llm = llm
        with connect(db_path) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS lessons (key TEXT PRIMARY KEY, text TEXT NOT NULL, model TEXT NOT NULL)")

    async def _clean(self, text: str) -> str:
        linted = lint_math(text)
        if linted.needs_rewrite:
            redo = await self._llm(Task.MATH_REWRITE, REWRITE_SYSTEM, [{"role": "user", "content": linted.text}])
            linted = lint_math(redo.text)
            if linted.needs_rewrite:
                logger.warning("math lint still failing after one rewrite")
        return linted.text

    async def lesson(self, skill_id: str, skill_name: str, domain_name: str, *, style: str = DEFAULT_STYLE) -> Written:
        style = style if style in STYLES else DEFAULT_STYLE
        key = f"{skill_id}|{style}"
        with connect(self._path) as conn:
            row = conn.execute("SELECT text, model FROM lessons WHERE key=?", (key,)).fetchone()
        if row:
            return Written(row["text"], row["model"], True)
        system = f"{style_system(style)}\n{LESSON_SYSTEM}"
        done = await self._llm(Task.LESSON, system, [{"role": "user", "content": f"Skill: {skill_name}\nArea: {domain_name}"}])
        text = await self._clean(done.text)
        with connect(self._path) as conn:
            conn.execute("INSERT OR REPLACE INTO lessons VALUES (?,?,?)", (key, text, done.model))
        return Written(text, done.model, False)

    async def review_check(self, skill_name: str, missed: list[Missed], *, style: str = DEFAULT_STYLE) -> Written:
        style = style if style in STYLES else DEFAULT_STYLE
        prompt = f"Skill: {skill_name}\n\n" + "\n\n".join(_asked(m, i + 1) for i, m in enumerate(missed))
        images = [m.image for m in missed if m.image][:CHECK_MAX_IMAGES]
        done = await self._llm(Task.REVIEW, f"{style_system(style)}\n{REVIEW_SYSTEM}", [{"role": "user", "content": prompt}], images=images or None)
        return Written(await self._clean(done.text), done.model, False)
