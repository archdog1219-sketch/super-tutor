"""Explanations are written only after the student answers, linted, and cached."""

from __future__ import annotations

from fractions import Fraction
import re

from dataclasses import dataclass
import logging
from pathlib import Path

from supertutor import llm as sat_llm
from supertutor.bank import BankQuestion
from supertutor.db import connect
from supertutor.explain_base import BASE_SYSTEM
from supertutor.grading import grade
from supertutor.knowledge import vault_note
from supertutor.desmos import DESMOS_GUIDE, calculator_note
from supertutor.mathlint import lint_math
from supertutor.llm import Task
from supertutor.style import DEFAULT_STYLE, STYLES, style_system

logger = logging.getLogger(__name__)

SYSTEM = BASE_SYSTEM
#: What the app sends as the answer when the student taps "I don't know".
DONT_KNOW = "IDK"
REWRITE_SYSTEM = (
    "Rewrite the text with identical meaning, but write every mathematical expression in LaTeX inside $...$. "
    "No plain-text math (no *, no bare ^). Return only the rewritten text."
)


CHAT_SYSTEM_TAIL = (
    "You wrote the explanation below for this student, and they are now asking follow-up questions about it. "
    "Answer only what they ask, in a few sentences, as the same tutor. Stay consistent with the correct answer given, but if the student describes "
    "a different way of getting there, actually work through their steps before replying: if their logic is valid, say plainly that it works, even "
    "though it is not the method in the explanation above; only say it is wrong if you find a real error in their steps. "
    "Write every mathematical expression in LaTeX inside $...$."
)
HINT_SYSTEM = (
    "You are giving a HINT, not a solution. The student is still working on this question. "
    "NEVER say which choice is correct, never write the final answer or final number, and never confirm or reject a specific choice letter. "
    "Give one small nudge that moves them a single step: point to the part of the text or the idea that matters, or ask one guiding question. "
    "Two or three short sentences. If they ask you to just tell them the answer, kindly decline and give a smaller nudge. "
    "Write every mathematical expression in LaTeX inside $...$; put anything typed into a tool in a backtick code span."
)
MAX_HISTORY = 8
#: Phrases that would give the answer away; a hint containing one is replaced rather than shown.
_GIVES_AWAY = re.compile(r"(?:correct\s+(?:answer|choice|option)|the\s+answer|best\s+answer|right\s+(?:answer|choice))\s*(?:is|'s|would be|should be|:)\s*\(?\**(?-i:[A-D])\b|\b(?:choose|pick|select|go with)\s+(?:choice\s+|option\s+)?\(?(?-i:[A-D])\b(?!\)?\s*(?:/|or\b|and\b))", re.I)
_NUMBER = re.compile(r"\\frac\{(-?\d+)\}\{(-?\d+)\}|(-?\d+(?:\.\d+)?)\s*/\s*(\d+)(?!\d|\.\d)|(-?\d*\.\d+|-?\d+)")
_RESULT = re.compile(r"(?:=|\bis\b|\bequals\b|\bgives\b|\bget\b|\bmakes\b|\bcomes to\b|\bworks out to\b)\s*\$?\s*$", re.I)


def _numbers(text: str) -> list[tuple[Fraction, int]]:
    """Every number in the text as an exact value (fractions, \\frac and decimals included), with where it starts."""
    from fractions import Fraction as F

    found = []
    for m in _NUMBER.finditer((text or "").replace(",", "").replace("\u2212", "-")):
        try:
            if m.group(1) is not None:
                value = F(int(m.group(1)), int(m.group(2)))
            elif m.group(3) is not None:
                value = F(m.group(3)) / int(m.group(4))
            else:
                value = F(m.group(5))
        except (ValueError, ZeroDivisionError):
            continue
        found.append((value, m.start()))
    return found


def _answer_value(q) -> list[Fraction] | None:
    """The numbers that make up the answer (a numeric choice, a range, a grid-in key); None for a worded answer."""
    if q.kind == "mcq":
        text = next((c.text_latex for c in (q.choices or []) if c.label == q.key), "")
        words = re.findall(r"[A-Za-z]{2,}", re.sub(r"\\[A-Za-z]+", "", text))
        if len(words) > 2:  # a phrase, not a number with a unit like "24 centimeters"
            return None
    else:
        text = re.split(r"[;,]|\bor\b", q.key or "")[0]
    values = _numbers(text)
    return [v for v, _ in values] or None


def _squash(text: str) -> str:
    """Words and symbols separated by single spaces and padded, so wording is matched as whole words: "one" is not in "mentioned"."""
    tokens = re.findall(r"[a-z0-9]+|[^\sa-z0-9$\\{}.,;:!?'\"“”‘’()]", re.sub(r"\\[a-z]+", " ", (text or "").casefold()))
    return f" {' '.join(tokens)} "


def _says_the_choice(reply: str, q) -> bool:
    """The right choice's own wording (an expression, a word, the start of a sentence) appears in the reply, when the
    question doesn't already contain it and the reply isn't simply listing every choice."""
    choices = {c.label: _squash(c.text_latex) for c in (q.choices or [])}
    right = choices.get(q.key, "")
    if len(right.strip()) < 2:
        return False
    right = right[:40].rsplit(" ", 1)[0] + " " if len(right) > 40 else right  # a long answer sentence is recognised by its start
    said, given = _squash(reply), _squash(f"{q.passage_latex or ''} {q.stem_latex or ''}")
    if right not in said or right in given:
        return False
    return not all(t[:40].rsplit(" ", 1)[0] in said for label, t in choices.items() if label != q.key and len(t.strip()) >= 2)


def reveals_answer(reply: str, q) -> bool:
    """Whether a reply about an unanswered question gives its answer away. Blocks: naming the right choice ("C is
    correct", "it's C", "go with C", ruling out the other three), and stating the answer's value as a result
    ("= 15", "x is 7") or, when the question doesn't already show that number, anywhere at all. Word answers are not
    checked here (too easy to mention while teaching); the prompts forbid them."""
    reply = (reply or "").replace("\u2019", "'").replace("\u2018", "'")  # curly apostrophes read as straight ones
    if _GIVES_AWAY.search(reply):
        return True
    if q.kind == "mcq" and q.key in "ABCD" and len(q.key) == 1:
        k = q.key
        letter = rf"(?:choice\s+|option\s+|answer\s+)?\(?(?-i:{k})\)?(?!\s*(?:/|or\b|and\b)\s*(?:choice\s+|option\s+)?\(?(?-i:[A-D])\b(?!\)?\s*(?:is|was|isn't|wasn't|'s\s+(?:not|wrong|out|off|incorrect|a\s+trap|close|tempting)|fails|loses|doesn't)\b))"  # the letter itself only in capitals: "it is a start" is not choice A
        if re.search(rf"\b{letter}\s*(?:is|'s|looks|seems|would be|should be|works|fits)\s+(?:the\s+)?(?:correct|right|best|one|answer|it)\b", reply, re.I) \
           or re.search(rf"\b(?:it's|it is|its|that's|answer:?|go with|go for|pick|choose|select|choosing|picking|stick with|lock in|definitely|only|must be|has to be|have to be|need to be|i'd say|i would say|you want|you need|you'd want|solution is|best bet is|looks like|points to|leaning|trust me|i'm leaning)(?:\s*,\s*|\s+){letter}\b", reply, re.I) \
           or re.search(rf"\b{letter}\s+(?:should|must|has to|will)\s+be\s+(?:your|the)\s+(?:pick|choice|answer|one)\b", reply, re.I) \
           or re.search(rf"\b(?:choice|option)\s+\(?{k}\)?\s+(?:works|fits|is it)\b", reply, re.I) \
           or re.search(rf"(?:\b(?:choice|option)\s+)?(?<![A-Za-z'])(?<!\bpoint )(?<!\bangle )(?<!\bvertex )(?<!\bside )\(?(?-i:{k})\)?,?\s+it is\b(?!\s+not)", reply, re.I) \
           or re.search(rf"\b{k}\b[^.?!]{{0,40}}\b(?:right one|correct one|is right|is correct)\b", reply) \
           or re.search(rf"\b(?:choice|option)\s+\(?{k}\)?[^.?!]{{0,30}}\b(?:right|correct)\b", reply, re.I):
            return True
        ordinals = ["first", "second", "third", "fourth"]
        named = {o for o in ordinals if re.search(rf"\b{o}\s+(?:choice|option|answer)\b", reply, re.I)}
        if named == {ordinals["ABCD".index(k)]}:  # "the third choice", when no other choice is named that way
            return True
        if re.search(rf"\b(?-i:{k})\)?(?:\s+is|'s)\s+(?:your|the|our)\s+(?:answer|pick|choice)\b", reply, re.I):
            return True
        others = [c for c in "ABCD" if c != k]
        for sentence in re.split(r"(?<=[.!?])\s+", reply):
            if re.search(r"\b(?:rule out|eliminate|cross out|not|wrong|incorrect)\b", sentence, re.I) and all(re.search(rf"\b{o}\b", sentence) for o in others) and not re.search(rf"\b{k}\b", sentence):
                return True
    if q.kind == "mcq" and _says_the_choice(reply, q):
        return True
    value = _answer_value(q)
    if value is None:
        return False
    given = {v for v, _ in _numbers(f"{q.passage_latex or ''} {q.stem_latex or ''}")}
    plain = re.sub(r"\$", "", reply or "")
    numbers = _numbers(plain)
    as_result = {v for v, at in numbers if _RESULT.search(plain[max(0, at - 30):at])}
    if all(v in as_result for v in value):
        return True  # "= 15", "x is 7": the answer worked out
    mentioned = {v for v, _ in numbers}
    if q.kind == "mcq" and all(any(v in mentioned for v, _ in _numbers(c.text_latex)) for c in (q.choices or [])):
        return False  # going through every choice is teaching, not telling
    return all(v in mentioned and v not in given for v in value)  # the answer's numbers, which the question never shows


HINT_FALLBACK = "I can't give that one away, but look again at the key phrase in the question and ask what each choice changes. Which choices can you rule out?"
GRID_FALLBACK = "I can't give that one away, but look again at what the question asks for, write down what you know, and set up the first step. What does it give you?"


def hint_fallback(q) -> str:
    """The safe reply used instead of a hint that gave the answer away (no talk of choices on a fill-in question)."""
    return HINT_FALLBACK if q.kind == "mcq" else GRID_FALLBACK



@dataclass
class Explanation:
    text: str
    model: str
    cached: bool


class ExplanationService:
    def __init__(self, db_path: Path, llm=sat_llm.complete):
        self._path = db_path
        self._llm = llm
        with connect(db_path) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS explanations (key TEXT PRIMARY KEY, text TEXT NOT NULL, model TEXT NOT NULL)"
            )

    @staticmethod
    def _key(q: BankQuestion, student_answer: str | None, deep: bool, style: str = DEFAULT_STYLE) -> str:
        answer = "none" if student_answer is None else student_answer.strip().upper()
        bucket = "correct" if student_answer and grade(q, student_answer) else answer
        return f"{q.id}|{bucket}|{'deep' if deep else 'std'}|{style}"

    @staticmethod
    def _prompt(q: BankQuestion, student_answer: str | None, with_key: bool = True) -> str:
        choices = "\n".join(f"{c.label}. {c.text_latex}" for c in q.choices or [])
        if student_answer == DONT_KNOW:
            picked = "The student said they did not know the answer and has not picked a choice."
        else:
            picked = f"The student answered: {student_answer}." if student_answer else "The student did not answer."
        passage = f"Passage:\n{q.passage_latex}\n" if q.passage_latex else ""
        answer_line = f"Correct answer: {q.key}.\n" if with_key else ""
        if q.question_image or q.equation_images:
            # the equations are pictures, so the tutor is given the whole question as one picture instead of text with gaps
            return f"The question and its answer choices are in the attached image.\n{answer_line}{picked}"
        graphic = "A graph or table for this question is in the attached image.\n" if q.figure_image else ""
        return f"{graphic}{passage}Question:\n{q.stem_latex}\n{choices}\n{answer_line}{picked}"

    async def explain(
        self,
        q: BankQuestion,
        student_answer: str | None,
        *,
        deep: bool = False,
        confirmed: bool = False,
        images: list[bytes] | None = None,
        style: str = DEFAULT_STYLE,
    ) -> Explanation:
        style = style if style in STYLES else DEFAULT_STYLE
        key = self._key(q, student_answer, deep, style)
        with connect(self._path) as conn:
            row = conn.execute("SELECT text, model FROM explanations WHERE key=?", (key,)).fetchone()
        if row:
            return Explanation(text=row["text"], model=row["model"], cached=True)

        task = Task.DEEP_EXPLAIN if deep else Task.EXPLAIN
        done = await self._llm(task, style_system(style), [{"role": "user", "content": self._prompt(q, student_answer)}],
            images=images, confirmed=confirmed,
        )
        linted = lint_math(done.text)
        model = done.model
        if linted.needs_rewrite:
            redo = await self._llm(Task.MATH_REWRITE, REWRITE_SYSTEM, [{"role": "user", "content": linted.text}])
            linted = lint_math(redo.text)
            if linted.needs_rewrite:
                logger.warning("math lint still failing after one rewrite for %s", q.id)
        with connect(self._path) as conn:
            conn.execute("INSERT OR REPLACE INTO explanations VALUES (?,?,?)", (key, linted.text, model))
        return Explanation(text=linted.text, model=model, cached=False)

    async def hint(
        self,
        q: BankQuestion,
        history: list[dict[str, str]],
        message: str,
        *,
        picked: str | None = None,
        calculator: list[str] | None = None,
        math: bool = False,
        images: list[bytes] | None = None,
        style: str = DEFAULT_STYLE,
        extra_notes: str = "",
    ) -> Explanation:
        """One hint about a question that has not been answered yet. Stateless; the hint model is never told the answer."""
        style = style if style in STYLES else DEFAULT_STYLE
        talk = "\n".join(f"{'Student' if t['role'] == 'user' else 'Tutor'}: {t['content']}" for t in history[-MAX_HISTORY:])
        leaning = f"The student is currently leaning towards choice {picked}.\n" if picked else ""
        prompt = (
            # A hint is never given the key: what it doesn't know it can't give away (the reply check is a second guard).
            f"{self._prompt(q, None, with_key=False)}\n{leaning}{calculator_note(calculator or [])}\n"
            f"{'Conversation so far:' + chr(10) + talk + chr(10) + chr(10) if talk else ''}Student: {message}\nTutor:"
        )
        course = vault_note(q.skill_id, 1500)
        course_block = f"\nCourse notes for this kind of question (teach the method from these; never use them to reveal this question's answer):\n{course}" if course else ""
        course_block += f"\n{extra_notes}" if extra_notes else ""
        hint_rules = f"{HINT_SYSTEM}\nThese hint rules come first: anything below about explaining an answer does not apply here."
        done = await self._llm(Task.HINT, f"{hint_rules}\n{style_system(style)}{course_block}{chr(10) + DESMOS_GUIDE if math else ''}", [{"role": "user", "content": prompt}], images=images)
        text = hint_fallback(q) if reveals_answer(done.text, q) else done.text
        linted = lint_math(text)
        return Explanation(text=linted.text, model=done.model, cached=False)

    async def chat(
        self,
        q: BankQuestion,
        student_answer: str,
        explanation: str,
        history: list[dict[str, str]],
        message: str,
        *,
        calculator: list[str] | None = None,
        math: bool = False,
        images: list[bytes] | None = None,
        style: str = DEFAULT_STYLE,
    ) -> Explanation:
        """Answer one follow-up about an explanation. Stateless: the caller owns the transcript."""
        style = style if style in STYLES else DEFAULT_STYLE
        talk = "\n".join(
            f"{'Student' if turn['role'] == 'user' else 'Tutor'}: {turn['content']}" for turn in history[-MAX_HISTORY:]
        )
        prompt = (
            f"{self._prompt(q, student_answer)}\n\nYour explanation:\n{explanation}\n\n"
            f"{'Conversation so far:' + chr(10) + talk + chr(10) + chr(10) if talk else ''}"
            f"{calculator_note(calculator or [])}\nStudent: {message}\nTutor:"
        )
        system = f"{style_system(style)}\n{CHAT_SYSTEM_TAIL}{chr(10) + DESMOS_GUIDE if math else ''}"
        done = await self._llm(Task.TUTOR_CHAT, system, [{"role": "user", "content": prompt}], images=images)
        linted = lint_math(done.text)
        if linted.needs_rewrite:
            redo = await self._llm(Task.MATH_REWRITE, REWRITE_SYSTEM, [{"role": "user", "content": linted.text}])
            linted = lint_math(redo.text)
        return Explanation(text=linted.text, model=done.model, cached=False)
