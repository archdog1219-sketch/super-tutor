"""The tutor: one assistant for the whole app, beside the question-level hint.

It can talk about SAT ideas and strategy, teach and use Desmos, see the question on the student's screen, change the study plan,
and build problem sets to any conditions. While a question is still open it never gives away that question's answer (the Hint
button is for that); once the question is answered it may discuss it freely.

Tokens are spent carefully: the study data, the catalogue of skills and the Desmos guide are only sent when the message needs them,
the history is short and trimmed, ordinary questions use the fast model, and the JSON action format is only asked for when the
message is about changing the plan or making a set.
"""

from __future__ import annotations

import json
import re
from typing import Any

from supertutor import desmos as desmosmod
from supertutor import knowledge
from supertutor.bank import BankQuestion
from supertutor.coach import apply_actions as apply_plan_actions, parse_reply, snapshot
from supertutor.explain import hint_fallback, reveals_answer
from supertutor.jsonutil import outer_json_object
from supertutor.llm import LlmUnavailable, Task
from supertutor.pack import SAT_PACK
from supertutor.timing import clock

MAX_HISTORY = 4
TRIM = 600
HISTORY_TRIM = 350
MAX_SET = 12

TUTOR_SYSTEM = (
    "You are the student's tutor in Super Tutor, a study app for the digital SAT (math, and reading and writing). You can: explain SAT ideas and "
    "strategy; teach and use the Desmos graphing calculator; see the question on the student's screen; change their study plan; and build "
    "problem sets to any conditions they give. Be concise, warm and plain-spoken; use LaTeX inside $...$ for maths; never invent study numbers. "
    "Use numbered lists for steps, **bold** for key terms, and backtick code for anything typed exactly. Once the student names a tool or method, "
    "or says an approach confused them, keep to it for the rest of this question -- do not switch back or repeat what did not help. "
)
OPEN_RULE = (
    "A question is on screen and the student has NOT answered it yet. Never reveal, confirm, rule out or hint at its answer or which choice is right, "
    "and do not solve it; if they ask for that, say they can open Hint on the question for a nudge (it won't give the answer either), or answer it first and then ask. You may still teach the general idea. "
)
DONE_RULE = "The student has finished the question on screen, so you may discuss its answer, the official explanation and their timing freely. "
PLAIN_TAIL = "Reply with conversational text (not JSON), formatted as above."
ACTION_TAIL = (
    "You may change the plan or build sets ONLY by returning actions, and never claim a change you did not return. Reply with ONLY JSON: "
    '{"reply": "...", "actions": [...]}. Actions: '
    '{"type":"set_rules","right":int,"window":int,"min_n":int,"hard_min":int} (finish a unit when `right` of the last `window` answers are right after at least `min_n`, '
    '`hard_min` of them medium or hard; normal 4,5,5,3; faster 3,4,3,2); '
    '{"type":"set_prefs","difficulty":["easy"|"medium"|"hard"],"section":"math"|"rw"|null,"areas":[area ids],"skills":[skill ids],"slow_first":bool,"slow_only":bool,"max_units":int}; '
    '{"type":"reset_plan"}; '
    '{"type":"make_set","title":str,"from":"bank"|"new","count":1-12,"skills":[skill ids],"difficulty":["easy"|"medium"|"hard"],"topic":str,"instructions":str,"desmos":bool} '
    "(use \"bank\" for questions the student already has, free; use \"new\" when they ask for new, invented or very specific questions, or Desmos ones; put their exact conditions in "
    "\"instructions\"; make_set is for ONE set per message). If they ask for a single practice/similar/another question rather than a set, still use make_set with count:1 "
    "(never write the question text yourself in the reply — it is shown to them in its own question screen once made); for \"a similar question\" to the one on their screen, use "
    "the same skill id as that question unless they say otherwise. Use the exact ids listed below. Say plainly in the reply what you did. "
    "For a set, name only the skills you put in its \"skills\" list, and say they can start it with the Practice button on the set card below (it does not open by itself)."
)

_PLAN_WORDS = re.compile(r"\b(plan|study plan|schedule|focus|prioriti[sz]e|rules?|faster|slow(?:er)?|speed|reset|areas?|section|skip|only|rebuild|change how)\b", re.I)
_SET_WORDS = re.compile(r"\b(set|problem set|quiz|worksheet|make (?:me )?(?:some|a|\d+)|create|generate|give me \d+|practice (?:set|problems|questions)|write (?:me )?(?:some|\d+))\b", re.I)
_PRACTICE_Q_WORDS = re.compile(
    r"\bquiz me\b|\btest me\b|"
    r"\b(give|pull up|pull|show|bring|make|write|find)\b[\w\s]{0,24}\b(a|another|one|some|similar|more)\b[\w\s]{0,10}\bquestions?\b|"
    r"\bask me (?:a|another|one)\s*questions?\b|"
    r"\b(another|similar|more)\s+(?:practice\s+)?questions?\b|"
    r"\ba (?:practice|new)\s+questions?\b",
    re.I,
)
_DATA_WORDS = re.compile(r"\b(weak|weakest|strong|accuracy|score|progress|pace|timing|how am i|my (?:mistakes|misses|results|data|numbers)|slowest|improv|predict|percent)\b", re.I)
_DESMOS_WORDS = re.compile(r"\b(desmos|graph|plot|calculator|regression|slider|table|intersect|vertex|zeros?)\b", re.I)
_ABOUT_QUESTION = re.compile(r"\b(this|question|problem|graph|figure|table|picture|diagram|why|how|explain|solve|help|stuck|mean|wrong|right|correct)\b", re.I)


def wants_actions(message: str) -> bool:
    return bool(_PLAN_WORDS.search(message) or _SET_WORDS.search(message) or _PRACTICE_Q_WORDS.search(message))


def _short(text: str, n: int = TRIM) -> str:
    text = (text or "").strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def _question_text(q: BankQuestion) -> str:
    """The question as the student sees it, without its answer."""
    parts = []
    if q.passage_latex:
        parts.append(f"Passage: {_short(q.passage_latex, 900)}")
    parts.append(f"Question: {_short(q.stem_latex, 700)}")
    if q.choices:
        parts.append("\n".join(f"{c.label}. {_short(c.text_latex, 200)}" for c in q.choices))
    elif q.kind == "grid_in":
        parts.append("(The student types a number.)")
    if q.question_image or q.equation_images or q.figure_image:
        parts.append("(Some of it is a picture or graph; it is attached when needed.)")
    return "\n".join(parts)


def _slim(snap: dict) -> dict:
    return {
        "answers": snap["answers"], "accuracy": snap["accuracy"], "weakest": snap["weakest"][:3],
        "plan": {"now": snap["plan"]["now"], "instructions": snap["plan"]["instructions"]},
    }


class Tutor:
    def __init__(self, services):
        self.services = services

    # ---- what the tutor is shown ---------------------------------------------------------------------------------
    def _screen(self, question_id: str | None, explanation: str | None, answered: bool = False) -> tuple[BankQuestion | None, bool, str]:
        """The on-screen question, whether it has been answered, and the lines about it for the prompt."""
        if not question_id:
            return None, False, ""
        q = self.services.bank.get(question_id)
        if q is None:
            return None, False, ""
        tries = [a for a in self.services.attempts.all() if a.question_ref == q.id]
        note = knowledge.note_for(q.skill_id)
        lines = [f"On the student's screen (skill id {q.skill_id}, {SAT_PACK.skill(q.skill_id).name}, {q.difficulty or 'unrated'}):", _question_text(q)]
        if note:
            lines.append(f"About this kind of question: {note}")
        course = knowledge.vault_note(q.skill_id)
        if course:
            lines.append(
                f"Course notes for this kind of question (teach from these, but they are one way to solve it, not the only correct way; if the student "
                f"uses a different approach, judge it on whether it is logically valid and reaches the right answer, not on whether it matches these notes):\n{course}"
            )
        mine = self.services.brain.notes_for(q.skill_id)
        if mine:
            lines.append(mine)
        if not tries or not answered:  # open on screen now, even if they have tried it before
            return q, False, "\n".join(lines)
        last = tries[-1]
        lines.append(f"The student answered {last.student_answer}; the correct answer is {q.key} ({'right' if last.correct else 'wrong'}).")
        if last.time_seconds:
            pace = 71 if SAT_PACK.skill(q.skill_id).domain_id in {"craft-and-structure", "information-and-ideas", "standard-english-conventions", "expression-of-ideas"} else 95
            lines.append(f"They took {clock(last.time_seconds)}; the test allows about {clock(pace)} per question.")
        if q.rationale_text:
            lines.append(f"Official explanation: {_short(q.rationale_text, 1400)}")
        if q.desmos_method:
            lines.append(f"Desmos method: {_short(q.desmos_method, 500)}")
        if explanation:
            lines.append(f"The explanation already given: {_short(explanation, 1200)}")
        return q, True, "\n".join(lines)

    def _history(self) -> list[dict[str, str]]:
        log = self.services.coach.log(MAX_HISTORY * 2)[-MAX_HISTORY:]
        return [{"role": "user" if m["role"] == "student" else "assistant", "content": _short(m["text"], HISTORY_TRIM)} for m in log]

    # ---- the conversation ----------------------------------------------------------------------------------------
    async def chat(self, message: str, *, question_id: str | None = None, answered: bool = False, explanation: str | None = None, calculator: list[str] | None = None,
                   picture=None) -> dict:
        services = self.services
        q, answered, screen = self._screen(question_id, explanation, answered)
        actions_mode = wants_actions(message)
        math = (q is not None and SAT_PACK.skill(q.skill_id).domain_id in {"algebra", "advanced-math", "problem-solving-and-data-analysis", "geometry-and-trigonometry"}) or bool(_DESMOS_WORDS.search(message))

        system = TUTOR_SYSTEM
        if q is not None:
            system += knowledge.METHOD + " "
            system += DONE_RULE if answered else OPEN_RULE
        if math:
            system += "\n" + desmosmod.DESMOS_GUIDE
        if actions_mode:
            system += "\n" + ACTION_TAIL + "\nIds:\n" + knowledge.catalog()
        else:
            system += "\n" + PLAIN_TAIL
        if _DATA_WORDS.search(message) or actions_mode:
            snap = snapshot(services)
            data = snap if (_DATA_WORDS.search(message) or _PLAN_WORDS.search(message)) else _slim(snap)
        else:
            snap, data = None, None

        body = []
        if screen:
            body.append(screen)
        note = desmosmod.calculator_note(calculator or [])
        if note:
            body.append(note)
        if data is not None:
            body.append("Study data:\n" + json.dumps(data, separators=(",", ":")))
        body.append(f"Student: {message}")
        messages = self._history() + [{"role": "user", "content": "\n\n".join(body)}]

        services.coach.record_ask("tutor", q.id if q else None, q.skill_id if q else None, message)
        want_picture = picture if (picture is not None and (answered or _ABOUT_QUESTION.search(message))) else None
        task = Task.COACH if actions_mode else Task.TUTOR
        actions: list[Any] = []
        # If the AI can't be reached this raises, and the unanswered message is not kept in the conversation.
        done = await services.llm(task, system, messages, images=[want_picture] if want_picture else None, confirmed=False)
        reply, actions = parse_reply(done.text) if actions_mode else (done.text.strip(), [])
        if q is not None and not answered and _leaks(reply, q):
            reply = hint_fallback(q).replace("look again at", "open Hint on the question for a nudge, and look again at")
        changes = apply_plan_actions(services, [a for a in actions if isinstance(a, dict) and a.get("type") != "make_set"])
        sets: list[dict] = []
        problems: list[str] = []
        for action in actions:
            if isinstance(action, dict) and action.get("type") == "make_set" and not sets:
                made, said = await self._make_set(action)
                if made:
                    sets.append(made)
                    changes.append(said)
                elif said:
                    problems.append(said)  # a set that was not built is not a change: shown as a notice, not a tick
        if not reply:
            reply = "Done." if (changes or sets) else " ".join(problems) if problems else "I'm not sure what you mean. Ask me about a question, your plan, or ask me to make a set."
            if not (changes or sets):
                problems = []   # now the reply itself, so the saved chat keeps it
        services.coach.add("student", message)
        if sets:
            for s in sets:
                services.coach.add("tutor", "", kind="set", payload=s)
        else:
            services.coach.add("tutor", reply)
        return {"reply": reply, "changes": changes, "sets": sets, "problems": problems}

    # ---- problem sets --------------------------------------------------------------------------------------------
    async def _make_set(self, action: dict) -> tuple[dict | None, str]:
        services = self.services
        try:
            count = max(1, min(MAX_SET, int(action.get("count") or 5)))
        except (TypeError, ValueError, OverflowError):
            count = 5
        raw = action.get("skills")
        asked = [raw] if isinstance(raw, str) else raw if isinstance(raw, list) else []
        skills = [s for s in asked if isinstance(s, str) and s in desmosmod.ALL_SKILLS]
        if asked and not skills:  # it named skills, none real: don't quietly build a set of random ones
            return None, "I couldn't match that to any SAT skill, so I didn't build a set. Tell me the topic in other words?"
        levels = action.get("difficulty")
        levels = [levels] if isinstance(levels, str) else [l for l in levels if l in ("easy", "medium", "hard")] if isinstance(levels, list) else []
        desmos = action.get("desmos") is True
        title = str(action.get("title") or "").strip()[:80] or "Practice set"
        topic = str(action.get("topic") or "")[:200] or None
        instructions = str(action.get("instructions") or "")[:400] or None
        chosen: list[BankQuestion] = []
        if action.get("from") == "bank" and not desmos:
            chosen = self._from_bank(skills, levels, count)
            if not chosen:
                return None, "There weren't enough matching questions in your bank, so I didn't build that set. I can write new ones if you'd like."
        else:
            try:
                chosen = await desmosmod.generate_set(services.llm, count=count, topic=topic, difficulty=levels or None, skills=skills, instructions=instructions, desmos=desmos)
            except LlmUnavailable:
                return None, "I couldn't reach the AI to write that set. Try again in a moment."
            if not chosen:
                return None, "The AI didn't send back usable questions for that set. Try again, or loosen the conditions."
            services.bank.add_many(chosen)
        set_id = services.sets.create(title, [q.id for q in chosen])
        kind = "Desmos set" if desmos else "Set"
        return {"id": set_id, "title": title, "count": len(chosen), "desmos": desmos}, f"{kind} “{title}” made with {len(chosen)} question{'s' if len(chosen) != 1 else ''}."

    def _from_bank(self, skills: list[str], levels: list[str], count: int) -> list[BankQuestion]:
        bank = self.services.bank
        answered = {a.question_ref for a in self.services.attempts.all() if a.question_ref}
        pool = skills or [s.id for s in SAT_PACK.skills()]
        picked: list[BankQuestion] = []
        seen: set[str] = set()
        for skip in (answered, set()):
            for level in (levels or [None]):
                for q in bank.pick(pool, exclude=seen | skip, n=count - len(picked), difficulty=level):
                    if q.id not in seen:
                        seen.add(q.id)
                        picked.append(q)
                if len(picked) >= count:
                    return picked[:count]
        return picked


def _leaks(reply: str, q: BankQuestion) -> bool:
    return reveals_answer(reply, q)
