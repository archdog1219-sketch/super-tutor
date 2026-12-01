"""Desmos: what the tutor knows about the calculator, the moves it can make on it, and question sets made for it."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from supertutor.bank import BankQuestion, Choice
from supertutor.jsonutil import outer_json_object
from supertutor.llm.types import Task
from supertutor.pack import SAT_PACK

#: What the tutor is told about Desmos. Added only to math questions, to keep what is sent short.
DESMOS_GUIDE = (
    "The student has the Desmos graphing calculator next to the question, as on the real digital SAT. You know it well and can teach it. "
    "Useful moves: type y=2x+1 to graph a line; click where two graphs cross to read the intersection; click a graph's top, bottom or "
    "x-axis crossing to read its vertex, maximum or zeros; make a table (the + button, then table) and type points to see a pattern, and "
    "type y1~mx1+b into a new line to fit a line to the table (regression; r^2 shows the fit); make a slider by typing a letter such as "
    "a and choosing 'add slider', then use it as in y=ax^2; limit a graph with {x>0} after it; use |x| for absolute value, sqrt(x), "
    "x^2, and a/b for fractions; graph an inequality like y>2x-3 to shade it; wrench icon or the zoom buttons change the view. "
    "When showing the student how to do something, say it in short numbered steps using the exact thing to type. "
    "You can also put expressions on THEIR calculator: add at most one block like\n"
    "```desmos\n{\"expressions\": [\"y=2x+1\", \"y=-x+4\"], \"note\": \"Click where the lines cross\"}\n```\n"
    "(expressions are Desmos/LaTeX text, at most 8; add \"clear\": true to start from an empty graph first). The app turns it into a button "
    "the student presses. Plot only what the question gives or what you are teaching, never the final answer to a question still being worked on."
)


def calculator_note(expressions: list[str]) -> str:
    """One line telling the tutor what is on the student's calculator right now."""
    items = clean_expressions(expressions)
    return f"The student's Desmos calculator currently holds: {'; '.join(items)}." if items else ""


def clean_expressions(items: Any, *, limit: int = 20, longest: int = 200) -> list[str]:
    """Keep only short, plain strings: what is read off the calculator and sent to the tutor is bounded."""
    if not isinstance(items, list):
        return []
    out = []
    for item in items:
        if isinstance(item, str) and (text := item.strip()) and len(text) <= longest:
            out.append(text)
        if len(out) >= limit:
            break
    return out


# ---- question sets --------------------------------------------------------------------------------------------------

SET_SYSTEM = (
    "You write SAT Math practice questions that are best solved with the Desmos graphing calculator, in the style of the digital SAT. "
    "Good ones: where two graphs cross, systems, finding a vertex, maximum or zeros, fitting a line or curve to data, using a slider to "
    "test a value, solving an equation or inequality by graphing, reading a regression. Work every calculation out fully before you write "
    "so the answer is exactly right and exactly one choice is correct. Write math in LaTeX inside $...$. "
    "Reply with ONLY a JSON object: {\"questions\": [{\"skill_id\": <one of the allowed ids>, \"difficulty\": \"easy\"|\"medium\"|\"hard\", "
    "\"stem\": <text>, \"choices\": [four texts] or null for a typed answer, \"answer\": <\"A\"-\"D\" for choices, or the number as text>, "
    "\"method\": <2 to 5 short numbered steps saying exactly what to type or click in Desmos>}]}. "
    "Never include the answer in the stem. Vary the topics."
)
MATH_SKILLS = [s.id for s in SAT_PACK.skills() if next(d.section for d in SAT_PACK.domains if any(k.id == s.id for k in d.skills)) == "math"]


def set_prompt(count: int, topic: str | None, difficulty: str | None) -> str:
    wanted = f" about {topic.strip()[:200]}" if topic and topic.strip() else ""
    level = f" at {difficulty} difficulty" if difficulty in ("easy", "medium", "hard") else " at a mix of difficulties"
    return f"Write {count} questions{wanted}{level}.\nAllowed skill_id values: {', '.join(MATH_SKILLS)}"


def parse_set(text: str, *, limit: int) -> list[BankQuestion]:
    """Turn the model's reply into questions, quietly dropping any that are malformed."""
    raw = outer_json_object(text)
    if not raw:
        return []
    try:
        items = json.loads(raw).get("questions", [])
    except (ValueError, AttributeError):
        return []
    made: list[BankQuestion] = []
    for item in items if isinstance(items, list) else []:
        q = _one(item)
        if q is not None:
            made.append(q)
        if len(made) >= limit:
            break
    return made


def _one(item: Any) -> BankQuestion | None:
    if not isinstance(item, dict):
        return None
    stem, answer, skill = str(item.get("stem") or "").strip(), str(item.get("answer") or "").strip(), item.get("skill_id")
    if not stem or not answer or skill not in MATH_SKILLS:
        return None
    level = item.get("difficulty") if item.get("difficulty") in ("easy", "medium", "hard") else None
    choices = item.get("choices")
    method = str(item.get("method") or "").strip() or None
    qid = "dz-" + hashlib.sha1(stem.encode()).hexdigest()[:8]
    common = dict(id=qid, skill_id=skill, difficulty=level, stem_latex=stem, source="desmos-ai", generated=True, tool="desmos", desmos_method=method)
    if isinstance(choices, list) and len(choices) == 4 and all(isinstance(c, str) and c.strip() for c in choices):
        if answer.upper()[:1] not in "ABCD":
            return None
        return BankQuestion(kind="mcq", choices=[Choice(label=l, text_latex=c.strip()) for l, c in zip("ABCD", choices)], key=answer.upper()[:1], **common)
    if choices is None and re.fullmatch(r"-?[0-9./]+", answer):
        return BankQuestion(kind="grid_in", key=answer, **common)
    return None


async def generate_set(llm, *, count: int, topic: str | None, difficulty: str | None) -> list[BankQuestion]:
    done = await llm(Task.DESMOS_SET, SET_SYSTEM, [{"role": "user", "content": set_prompt(count, topic, difficulty)}])
    return parse_set(done.text, limit=count)
