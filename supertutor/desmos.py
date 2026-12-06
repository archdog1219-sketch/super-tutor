"""Desmos: what the tutor knows about the calculator, the moves it can make on it, and question sets made for it."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

#: This pipeline only ever produces text -- it has no way to draw a diagram. A stem
#: that promises one anyway (a phrasing real SAT figure questions use) is unusable.
_FIGURE_REFERENCE = re.compile(r"\b(?:the\s+)?figure\s+(?:shown|above|below|described)\b", re.IGNORECASE)

from supertutor.bank import BankQuestion, Choice
from supertutor.jsonutil import outer_json_object
from supertutor.llm.types import Task
from supertutor.mathlint import unwrap_money
from supertutor.pack import SAT_PACK

#: What the tutor is told about Desmos. Added only to math questions, to keep what is sent short.
DESMOS_GUIDE = (
    "The student has the Desmos graphing calculator next to the question, as on the real digital SAT. You know it well and can teach it. "
    "Useful moves: type y=2x+1 to graph a line; click where two graphs cross to read the intersection; click a graph's top, bottom or "
    "x-axis crossing to read its vertex, maximum or zeros; make a table (the + button, then table) and type points to see a pattern, and "
    "type y1~mx1+b into a new line to fit a line to the table (regression; r^2 shows the fit); make a slider by typing a letter such as "
    "a and choosing 'add slider', then use it as in y=ax^2; limit a graph with {x>0} after it; use |x| for absolute value, sqrt(x), "
    "x^2, and a/b for fractions; graph an inequality like y>2x-3 to shade it; wrench icon or the zoom buttons change the view. "
    "~ (tilde) is correct whenever a letter other than x/y is unknown and should be solved so both sides match -- including a question's own "
    "two expressions, not only a data table; = with a free letter does not do this (it asks for a slider, or draws a curve). Never tell a "
    "student to swap a working ~ for =. Treat Desmos as a method, not a check on algebra done first: read the answer straight off the graph "
    "or table (slope, intercept, crossing, vertex, zero, regression coefficient), and bring in algebra only if they ask for it. "
    "When showing a move, say it in a numbered list, one move per line, with the exact text to type in a backtick code span. "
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

ALL_SKILLS = [s.id for s in SAT_PACK.skills()]
MATH_SKILLS = [s.id for s in SAT_PACK.skills() if next(d.section for d in SAT_PACK.domains if any(k.id == s.id for k in d.skills)) == "math"]

SET_SYSTEM = (
    "You write digital-SAT practice questions in the style of the real test, exactly to the conditions you are given. "
    "Work every calculation out fully before you write so the answer is exactly right and exactly one choice is correct. "
    "Write math in LaTeX inside $...$. Reading and writing questions need a short original passage (about 40 to 90 words) in \"passage\". "
    "Reply with ONLY a JSON object: {\"questions\": [{\"skill_id\": <one of the allowed ids>, \"difficulty\": \"easy\"|\"medium\"|\"hard\", "
    "\"passage\": <text or null>, \"stem\": <text>, \"choices\": [four texts] or null for a typed answer (math only), "
    "\"answer\": <\"A\"-\"D\" for choices, or the number as text>, \"method\": <for Desmos questions: 2 to 5 short numbered steps saying exactly what to type or click; otherwise null>}]}. "
    "Never include the answer in the stem. Vary the topics. "
    "No diagram or figure can be attached to a question, so never write 'the figure shown/above/below/described' or rely on "
    "a picture -- give every number and relationship a geometry question needs in words."
)
DESMOS_ADDENDUM = (
    " These are Desmos questions: each must be best solved with the Desmos graphing calculator (where graphs cross, systems, vertex, zeros, "
    "regression on data, a slider to test a value, solving by graphing), and each needs a method."
)


def set_prompt(count: int, topic: str | None, difficulty: str | list[str] | None, *, skills: list[str] | None = None,
               instructions: str | None = None, desmos: bool = False) -> str:
    allowed = [s for s in (skills or []) if s in ALL_SKILLS] or (MATH_SKILLS if desmos else ALL_SKILLS)
    parts = [f"Write {count} questions."]
    if topic and topic.strip():
        parts.append(f"About: {topic.strip()[:200]}.")
    levels = [difficulty] if isinstance(difficulty, str) else list(difficulty or [])
    levels = [l for l in levels if l in ("easy", "medium", "hard")]
    parts.append(f"Difficulty: {', '.join(levels)}." if levels else "Use a mix of difficulties.")
    if instructions and instructions.strip():
        parts.append(f"Conditions from the student: {instructions.strip()[:400]}")
    parts.append(f"Allowed skill_id values: {', '.join(allowed)}")
    return "\n".join(parts)


def parse_set(text: str, *, limit: int, tool: str | None = "desmos", source: str = "desmos-ai") -> list[BankQuestion]:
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
        q = _one(item, tool, source)
        if q is not None:
            made.append(q)
        if len(made) >= limit:
            break
    return made


_CHOICE_LABEL = re.compile(r"^\(?[A-Da-d][.):]\s+")


def strip_choice_labels(texts: list[str]) -> list[str]:
    """The card draws its own A-D circles: if the model lettered all four choices itself, drop its letters."""
    found = [_CHOICE_LABEL.match(t) for t in texts]
    ok = len(texts) == 4 and all(found) and [m.group(0)[:-1].strip("().:").upper() for m in found] == list("ABCD")
    return [t[m.end():] for t, m in zip(texts, found)] if ok else texts


def _one(item: Any, tool: str | None, source: str) -> BankQuestion | None:
    if not isinstance(item, dict):
        return None
    stem, answer, skill = str(item.get("stem") or "").strip(), str(item.get("answer") or "").strip(), item.get("skill_id")
    if not stem or not answer or skill not in ALL_SKILLS:
        return None
    if _FIGURE_REFERENCE.search(stem):
        return None
    level = item.get("difficulty") if item.get("difficulty") in ("easy", "medium", "hard") else None
    choices = item.get("choices")
    method = (str(item.get("method") or "").strip() or None) if tool == "desmos" else None
    passage = str(item.get("passage") or "").strip() or None
    stem, passage = unwrap_money(stem), passage and unwrap_money(passage)
    qid = ("dz-" if tool == "desmos" else "tz-") + hashlib.sha1((stem + (passage or "")).encode()).hexdigest()[:8]
    common = dict(id=qid, skill_id=skill, difficulty=level, stem_latex=stem, passage_latex=passage, source=source, generated=True, tool=tool, desmos_method=method)
    if isinstance(choices, list) and len(choices) == 4 and all(isinstance(c, str) and c.strip() for c in choices):
        if answer.upper()[:1] not in "ABCD":
            return None
        # the card draws its own A-D circles: a model's own "A. " or "(B) " in front would show twice
        return BankQuestion(kind="mcq", choices=[Choice(label=l, text_latex=unwrap_money(c)) for l, c in zip("ABCD", strip_choice_labels([c.strip() for c in choices]))], key=answer.upper()[:1], **common)
    if choices is None and re.fullmatch(r"-?[0-9./]+", answer):
        return BankQuestion(kind="grid_in", key=answer, **common)
    return None


async def generate_set(llm, *, count: int, topic: str | None = None, difficulty: str | list[str] | None = None, skills: list[str] | None = None,
                       instructions: str | None = None, desmos: bool = True) -> list[BankQuestion]:
    """Questions written to the given conditions. ``desmos`` makes them calculator questions with a method."""
    system = SET_SYSTEM + (DESMOS_ADDENDUM if desmos else "")
    task = Task.DESMOS_SET if desmos else Task.QUESTION_SET
    done = await llm(task, system, [{"role": "user", "content": set_prompt(count, topic, difficulty, skills=skills, instructions=instructions, desmos=desmos)}])
    return parse_set(done.text, limit=count, tool="desmos" if desmos else None, source="desmos-ai" if desmos else "tutor-ai")
