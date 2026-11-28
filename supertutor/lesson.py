"""The tutor's own writing for the study plan: a short lesson per skill, shown when a student struggles."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path

from supertutor import llm as sat_llm
from supertutor.db import connect
from supertutor.explain_base import BASE_SYSTEM
from supertutor.llm import Task
from supertutor.mathlint import lint_math
from supertutor.style import DEFAULT_STYLE, STYLES, style_system

logger = logging.getLogger(__name__)

LESSON_SYSTEM = (
    "You are teaching one SAT skill to a student who is about to practice it. Write a short lesson, at most 300 "
    "words, in Markdown with these four headings: **What this tests**, **The key idea**, **Worked example**, "
    "**Traps to avoid**. The worked example is one original SAT-style problem solved step by step. Be concrete and "
    "specific to this skill, not general study advice. Write every mathematical expression in LaTeX inside $...$."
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
