"""Whiteboard collaboration: Claude drafts a diagram spec; Claude looks at the student's drawing."""

from __future__ import annotations

import json
import logging

from supertutor import llm as sat_llm
from supertutor.bank import BankQuestion
from supertutor.history import outer_json_object
from supertutor.llm import Task
from supertutor.mathlint import lint_math

logger = logging.getLogger(__name__)

DIAGRAM_SYSTEM = """You draw clear, uncluttered diagrams for SAT problems. Reply with ONE JSON object and nothing else:
{"elements": [...], "axes": bool, "caption": str?}
Coordinates are math units (x right, y up, about -10..10). Element types:
{"t":"point","label":"A","x":0,"y":0}              point labels must be unique
{"t":"segment","from":"A","to":"B","label":"5"?}   from/to are point labels
{"t":"polygon","points":["A","B","C"],"label":str?}
{"t":"circle","center":"O","r":3,"label":str?}      center is a point label
{"t":"plot","expr":"2x+1","domain":[-5,5]}          expr uses x, + - * / ^, sin cos tan sqrt abs ln exp, log (base 10)
{"t":"numberline","min":0,"max":10,"marks":[{"at":3,"label":"3","open":true}]}
{"t":"text","x":0,"y":0,"text":"..."}
Draw only what the problem states. Do NOT reveal or hint at the final answer."""

REVIEW_SYSTEM = (
    "You are a warm, concise SAT tutor looking at a photo of the student's whiteboard next to the problem. "
    "Say what they have right, point to the first place their work goes wrong (if it does), and give one hint "
    "for the next step. Do not state the final answer. Write ALL math in LaTeX inside $...$; never plain text "
    "like x^2 or a*b. Keep it under 120 words."
)
REWRITE_SYSTEM = (
    "Rewrite the text with identical meaning, but write every mathematical expression in LaTeX inside $...$. "
    "Return only the rewritten text."
)


def _problem_text(q: BankQuestion) -> str:
    choices = "\n".join(f"{c.label}. {c.text_latex}" for c in q.choices or [])
    passage = f"Passage:\n{q.passage_latex}\n" if q.passage_latex else ""
    return f"{passage}Problem:\n{q.stem_latex}\n{choices}".strip()


def _parse_spec(text: str) -> dict | None:
    blob = outer_json_object(text)
    if not blob:
        return None
    try:
        data = json.loads(blob)
    except ValueError:
        return None
    return data if isinstance(data, dict) and isinstance(data.get("elements"), list) else None


async def draw_diagram(q: BankQuestion, instruction: str | None, llm=sat_llm.complete) -> dict:
    """Ask for a diagram spec (one retry). The answer key is never sent."""
    ask = _problem_text(q) + (f"\nStudent request: {instruction}" if instruction else "")
    for _ in range(2):
        done = await llm(Task.DIAGRAM, DIAGRAM_SYSTEM, [{"role": "user", "content": ask}])
        spec = _parse_spec(done.text)
        if spec is not None:
            return spec
        ask += "\n\nYour last reply was not a valid JSON object with an \"elements\" list. Reply with only that JSON."
    raise ValueError("Claude did not return a usable diagram. Try again.")


async def review_board(q: BankQuestion, png: bytes, summary: str, note: str | None, llm=sat_llm.complete) -> str:
    body = f"{_problem_text(q)}\n(The correct choice is {q.key}; do not reveal it.)\nBoard summary: {summary}"
    if note:
        body += f"\nStudent says: {note}"
    done = await llm(Task.TUTOR_CHAT, REVIEW_SYSTEM, [{"role": "user", "content": body}], images=[png])
    linted = lint_math(done.text)
    if linted.needs_rewrite:
        redo = await llm(Task.MATH_REWRITE, REWRITE_SYSTEM, [{"role": "user", "content": linted.text}])
        linted = lint_math(redo.text)
        if linted.needs_rewrite:
            logger.warning("math lint still failing after rewrite in board review for %s", q.id)
    return linted.text
