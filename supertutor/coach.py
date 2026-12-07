"""The tutor chat: ask about your progress and mistakes, and change how the study plan works.

Every message goes to the model together with a compact snapshot of the student's real numbers (answers, accuracy, pace,
recent misses, what they have asked about, the plan and its rules), so it answers from data and never from guesswork. The
model can change the plan only by returning actions from a short list; each action is checked and clamped here, so a
confused or manipulated model cannot do anything else.
"""

from __future__ import annotations

from collections import Counter
import json
import re
import time
from pathlib import Path
from typing import Any

from supertutor.attempts import Attempt
from supertutor.db import connect
from supertutor.jsonutil import outer_json_object
from supertutor.llm import LlmUnavailable, Task
from supertutor.pack import SAT_PACK
from supertutor.predict import predict
from supertutor.skillmap import compute_skill_map
from supertutor.study import DEFAULT_RULES, Prefs, Rules, apply_prefs, merge_prefs, order_skills
from supertutor.timing import average_seconds_by_skill, clock, timing_report

MAX_HISTORY = 6


class CoachStore:
    """The conversation, and what the student has asked the tutor to explain (so it can tell what they find hard)."""

    def __init__(self, db_path: Path):
        self._path = db_path
        with connect(db_path) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS coach_log (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, role TEXT NOT NULL, kind TEXT NOT NULL, payload_json TEXT NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS ask_log (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, question_id TEXT, skill_id TEXT, text TEXT)")

    def add(self, role: str, text: str, kind: str = "text", payload: dict | None = None) -> None:
        with connect(self._path) as conn:
            conn.execute("INSERT INTO coach_log (at, role, kind, payload_json) VALUES (?,?,?,?)", (time.time(), role, kind, json.dumps(payload or {"text": text})))

    def log(self, limit: int = 60) -> list[dict]:
        with connect(self._path) as conn:
            rows = conn.execute("SELECT role, kind, payload_json FROM coach_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in reversed(rows):
            payload = json.loads(r["payload_json"])
            if r["role"] == "student":
                out.append({"role": "student", "text": payload.get("text", "")})
            else:
                kind = r["kind"]
                if kind == "text":
                    out.append({"role": "tutor", "text": payload.get("text", "")})
                else:
                    out.append({"role": "tutor", "kind": kind, **payload})
        return out

    def clear_log(self) -> None:
        with connect(self._path) as conn:
            conn.execute("DELETE FROM coach_log")

    def record_ask(self, kind: str, question_id: str | None, skill_id: str | None, text: str | None = None) -> None:
        with connect(self._path) as conn:
            conn.execute("INSERT INTO ask_log (at, kind, question_id, skill_id, text) VALUES (?,?,?,?,?)", (time.time(), kind, question_id, skill_id, (text or "")[:300]))

    def asked_about(self) -> list[tuple[str, int]]:
        with connect(self._path) as conn:
            rows = conn.execute("SELECT skill_id, COUNT(*) AS n FROM ask_log WHERE skill_id IS NOT NULL GROUP BY skill_id ORDER BY n DESC LIMIT 6").fetchall()
        return [(r["skill_id"], r["n"]) for r in rows]


def _skill_name(skill_id: str) -> str:
    try:
        return SAT_PACK.skill(skill_id).name
    except KeyError:
        return skill_id


def snapshot(services) -> dict[str, Any]:
    """The student's real numbers, kept small because it goes with every message."""
    attempts = services.attempts.all()
    levels = services.bank.difficulties()
    now = time.time()
    skill_map = compute_skill_map(attempts, SAT_PACK, now)
    seconds = average_seconds_by_skill(attempts)
    total = len(attempts)
    right = sum(1 for a in attempts if a.correct)

    def row(sid: str, st) -> dict:
        return {"skill": _skill_name(sid), "answers": st.n, "accuracy": round(st.accuracy, 2), **({"avg_seconds": seconds[sid]} if sid in seconds else {})}

    judged = [(sid, st) for sid, st in skill_map.items() if st.n >= 3]
    weakest = [row(sid, st) for sid, st in sorted(judged, key=lambda t: t[1].accuracy)[:5]]
    strongest = [row(sid, st) for sid, st in sorted(judged, key=lambda t: -t[1].accuracy)[:3]]

    tagged = services.mistakes.summary()
    misses = []
    for a in reversed(attempts):
        if a.correct or not a.question_ref:
            continue
        qn = services.bank.get(a.question_ref)
        misses.append({
            "skill": _skill_name(a.skill_id), "difficulty": levels.get(a.question_ref), "you_answered": a.student_answer, "correct": a.correct_answer or (qn.key if qn else None),
            **({"seconds": round(a.time_seconds)} if a.time_seconds else {}),
        })
        if len(misses) >= 12:
            break

    timing = timing_report(attempts, SAT_PACK, lambda ref: levels.get(ref))
    unit = services.study.current()
    done, count = services.study.progress()
    prefs = services.study.prefs()
    pred = predict(attempts, SAT_PACK, lambda ref: levels.get(ref), now)
    asks = [{"skill": _skill_name(sid), "times": n} for sid, n in services.coach.asked_about()]
    mine = [m["text"] for m in services.coach.log(40) if m["role"] == "student"][-6:]
    return {
        "areas": [{"id": d.id, "name": d.name, "section": d.section, "skills": [{"id": sk.id, "name": sk.name} for sk in d.skills]} for d in SAT_PACK.domains],
        "answers": total, "accuracy": round(right / total, 2) if total else None,
        "weakest": weakest, "strongest": strongest, "recent_misses": misses, "why_you_miss": tagged.get("by_reason", {}),
        "pace": {"avg_seconds": timing["avg"], "test_allows": {k: round(v) for k, v in timing["pace"].items()}, "slowest": [{"skill": r["name"], "avg_seconds": r["avg"]} for r in timing["slowest"]]},
        "you_asked_about": asks, "your_recent_questions_to_me": mine,
        "plan": {
            "areas_done": done, "areas_total": count, "rules": services.study.rules().to_dict(),
            "now": ({"skill": _skill_name(unit.skill_id), "stage": unit.stage, "answers": unit.practice_n, "recent": ["right" if x else "wrong" for x in unit.recent]} if unit else None),
            "instructions": prefs.describe() if not prefs.empty else None,
        },
        "prediction": ({"total": f"{pred.total.low}-{pred.total.high}", "confidence": pred.confidence} if pred.total else None),
    }


# ---- what the tutor may change ------------------------------------------------------------------------------

def _int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        return int(float(value))
    except (ValueError, OverflowError):  # "inf", 1e999
        return None


def _rebuild(services, prefs: Prefs) -> int:
    units = apply_prefs(order_skills(SAT_PACK, _skill_map(services), services.bank.counts_by_skill(), None), SAT_PACK, prefs,
                        average_seconds_by_skill(services.attempts.all()))
    if units:
        services.study.save_plan(units, summary=f"Built for you: {prefs.describe()}." if not prefs.empty else "", ai=False)
    return len(units)


def _skill_map(services):
    return compute_skill_map(services.attempts.all(), SAT_PACK, time.time())


def apply_actions(services, actions: list[Any]) -> list[str]:
    """Carry out the actions the tutor returned. Anything unknown or malformed is ignored. Returns what changed, in words."""
    changes: list[str] = []
    for action in actions if isinstance(actions, list) else []:
        if not isinstance(action, dict):
            continue
        kind = action.get("type")
        if kind == "set_rules":
            old = services.study.rules()
            fields = {k: _int(action.get(k)) for k in ("right", "window", "min_n", "hard_min") if k in action}
            if not fields or any(v is None for v in fields.values()):
                continue
            new = services.study.set_rules(Rules(**{**old.to_dict(), **fields}))
            if new != old:
                changes.append(f"Study plan rule: finish an area with {new.describe()} (was {old.describe()}).")
        elif kind == "set_prefs":
            old = services.study.prefs()
            prefs = merge_prefs(old, {
                "difficulty": action.get("difficulty"), "section": action.get("section"), "areas": action.get("areas"), "skills": action.get("skills"),
                "slow_first": action.get("slow_first") is True, "slow_only": action.get("slow_only") is True, "max_units": _int(action.get("max_units")),
            })
            if prefs == old:
                continue
            if _rebuild(services, prefs):
                services.study.set_prefs(prefs)
                changes.append(f"Study plan rebuilt: {prefs.describe()}.")
        elif kind == "reset_plan":
            services.study.set_prefs(Prefs())
            services.study.set_rules(DEFAULT_RULES)
            _rebuild(services, Prefs())
            changes.append("Study plan back to the normal full plan and the standard rules.")
    return changes


def parse_reply(text: str) -> tuple[str, list[Any]]:
    blob = outer_json_object(text or "")
    if blob:
        try:
            data = json.loads(blob)
            if isinstance(data, dict) and isinstance(data.get("reply"), str):
                actions = data.get("actions")
                return data["reply"].strip(), actions if isinstance(actions, list) else []
        except ValueError:
            pass
    raw = (text or "").strip()
    if raw.startswith(("{", "```")) or re.search(r'\{\s*"(?:reply|actions)"', raw):
        # A reply meant as JSON that came back broken or cut off: keep its words if they can be read, never act on it,
        # and never show raw JSON (it could claim a set or change that never happened).
        found = re.search(r'"reply"\s*:\s*"((?:\\.|[^"\\])*)"', raw)
        if found and '"actions"' not in raw:  # with actions lost, its words might promise a change that never happened
            try:
                return json.loads(f'"{found.group(1)}"').strip(), []
            except ValueError:
                pass
        return "Sorry, my answer got cut off, so nothing was changed. Could you ask that again?", []
    return raw, []


_HURRY = ("short on time", "speed up", "speed it up", "faster", "expedite", "hurry", "cram", "quick", "fewer questions", "less questions", "test is soon", "test soon", "tomorrow")


def keyword_actions(message: str) -> list[dict]:
    low = message.lower()
    if any(w in low for w in ("reset my plan", "back to normal", "normal plan", "default rules", "start over")):
        return [{"type": "reset_plan"}]
    if any(w in low for w in _HURRY) and not low.strip().startswith(("what", "why", "how", "which", "where", "when", "who")):
        return [{"type": "set_rules", "right": 3, "window": 4, "min_n": 3, "hard_min": 2}]
    return []


def summary_reply(snap: dict) -> str:
    """The numbers in words, for when the tutor model cannot be reached."""
    if not snap["answers"]:
        return "I don't have any answers from you yet. Do some practice or add your results and I'll be able to tell you where you are slipping."
    lines = [f"You've answered {snap['answers']} questions with {round((snap['accuracy'] or 0) * 100)}% right."]
    if snap["weakest"]:
        lines.append("Weakest areas: " + "; ".join(f"{w['skill']} ({round(w['accuracy'] * 100)}% over {w['answers']}" + (f", {clock(w['avg_seconds'])} each" if w.get("avg_seconds") else "") + ")" for w in snap["weakest"][:3]) + ".")
    if snap["why_you_miss"]:
        lines.append("You tag your misses as: " + ", ".join(f"{k} ({v})" for k, v in snap["why_you_miss"].items()) + ".")
    if snap["pace"]["slowest"]:
        s = snap["pace"]["slowest"][0]
        lines.append(f"Slowest kind: {s['skill']} at {clock(s['avg_seconds'])} a question.")
    return " ".join(lines)


COACH_SYSTEM = (
    "You are the student's SAT tutor inside Super Tutor. Each message includes their real study data as JSON. Answer questions "
    "about their progress, mistakes, pace and what they have asked you about using ONLY that data. Never invent numbers; if the "
    "data does not show something, say so. Be brief and specific: name skills and give numbers. You may change how their study "
    "plan works ONLY by returning actions; never say you changed something you did not return as an action, and never change "
    "anything the student did not ask for. Actions: "
    '{"type":"set_rules","right":int,"window":int,"min_n":int,"hard_min":int} (finish a unit when `right` of the last `window` '
    "answers are right after at least `min_n` answers, `hard_min` of them medium or hard; normal is 4 of 5, 5 answers, 3; for a "
    'student short on time suggest 3 of 4, 3 answers, 2); {"type":"set_prefs","difficulty":["easy"|"medium"|"hard"],"section":"math"|"rw"|null,'
    '"areas":[area ids],"skills":[skill ids],"slow_first":bool,"slow_only":bool,"max_units":int}; {"type":"reset_plan"}. '
    'The data lists every area and skill with its id under "areas": use those exact ids ("geometry-and-trigonometry" is an area; "circles" is a skill). '
    '"slow_first" puts the kinds of question that take the student longest first and "slow_only" keeps only the kinds that take longer than the test '
    "allows; use them when they ask for time-consuming questions. A request can combine several (for example: section math, areas geometry, "
    'difficulty hard, slow_first true). Do everything the student asked in ONE set_prefs action, and say plainly in the reply what you did. '
    'Reply with ONLY JSON: {"reply": "...", "actions": [...]}.'
)


class Coach:
    def __init__(self, services):
        self.services = services

    async def chat(self, message: str) -> dict:
        services = self.services
        snap = snapshot(services)
        history = services.coach.log(MAX_HISTORY * 2)[-MAX_HISTORY:]
        messages = [{"role": "user" if m["role"] == "student" else "assistant", "content": m["text"][:400]} for m in history]
        messages.append({"role": "user", "content": f"My study data:\n{json.dumps(snap, separators=(',', ':'))}\n\nMy message: {message}"})
        services.coach.add("student", message)
        actions: list[Any] = []
        try:
            done = await services.llm(Task.COACH, COACH_SYSTEM, messages, confirmed=False)
            reply, actions = parse_reply(done.text)
        except LlmUnavailable:
            reply, actions = summary_reply(snap), keyword_actions(message)
        changes = apply_actions(services, actions)
        if not reply:
            reply = "I've made the change." if changes else "I'm not sure what you mean. Ask me about your mistakes, your pace, or how fast your plan moves."
        services.coach.add("tutor", reply, kind="changes" if changes else "text", payload={"text": reply, "changes": changes} if changes else {"text": reply})
        return {"reply": reply, "changes": changes}
