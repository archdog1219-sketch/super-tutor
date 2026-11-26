"""The study plan: a fixed, tutor-made path through every skill, one unit at a time.

Each unit is one skill and always goes in the same order: a short lesson, guided practice with the tutor, then a
mastery check. Passing the check finishes the unit and unlocks the next. The student does not pick units and cannot
skip one. The only way out is the tutor noticing they are stuck (two failed checks), which sets the unit aside to the
end of the plan so they can come back to it fresh.

The order comes from a model that reads the student's results (see ``build_plan``); if it is unreachable the order is
made in code from the same numbers, so the plan always exists. Everything after that is plain rules, no model.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import json
import time
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, ValidationError

from supertutor.db import connect
from supertutor.jsonutil import outer_json_object
from supertutor.llm import DeepNotConfirmed, LlmUnavailable, Task
from supertutor.pack import ExamPack
from supertutor.skillmap import SkillState

MIN_ATTEMPTS_FOR_PLAN = 20   # a plan built on fewer answers would be a guess
PRACTICE_MIN = 6             # guided questions before the check can open
PRACTICE_RECENT = 5
PRACTICE_RECENT_RIGHT = 3    # of the last five
PRACTICE_CAP = 12            # the check opens regardless, so nobody is stuck in practice forever
CHECK_N = 5
CHECK_PASS = 4
STUCK_AFTER_FAILS = 2
STRONG_ACCURACY = 0.85       # already good at it...
STRONG_MIN_ANSWERS = 6       # ...on enough evidence to trust: such a skill goes straight to a check

Stage = str  # "learn" | "practice" | "check" | "done"


class NotAllowed(Exception):
    """The plan's rules do not allow that right now. The message is safe to show the student."""


@dataclass(frozen=True)
class PlanUnit:
    skill_id: str
    reason: str
    fast_track: bool = False


@dataclass(frozen=True)
class Unit:
    skill_id: str
    position: int
    reason: str
    stage: Stage
    fast_track: bool
    practice_n: int
    practice_right: int
    recent: tuple[bool, ...]
    check_fails: int
    best_check: int | None
    defers: int

    @property
    def stuck(self) -> bool:
        return self.stage != "done" and self.check_fails >= STUCK_AFTER_FAILS


@dataclass(frozen=True)
class BuiltPlan:
    summary: str
    units: list[PlanUnit]
    ai: bool


# ---- ordering -------------------------------------------------------------------

def _reason(state: SkillState, fast: bool) -> str:
    if state.n == 0:
        return "No answers yet, so we start by finding where you are."
    pct = round(state.accuracy * 100)
    if fast:
        return f"You already get {pct}% of these right. One check to confirm it."
    if state.accuracy < 0.5:
        return f"You got {pct}% right so far. This is where you can gain the most."
    return f"You got {pct}% right so far. Worth tightening up."


def _is_fast(state: SkillState) -> bool:
    return state.n >= STRONG_MIN_ANSWERS and state.accuracy >= STRONG_ACCURACY


def order_skills(pack: ExamPack, skill_map: dict[str, SkillState], bank_counts: dict[str, int], ai: dict | None) -> list[PlanUnit]:
    """Every skill that has questions, in the order to study them. A model's order wins where it is valid."""
    usable = {s.id: s for s in pack.skills() if bank_counts.get(s.id, 0) > 0}
    fallback = sorted(
        usable,
        key=lambda sid: (_is_fast(skill_map[sid]), skill_map[sid].accuracy if skill_map[sid].n else 0.45, skill_map[sid].confidence, sid),
    )
    chosen: list[tuple[str, str | None]] = []
    seen: set[str] = set()
    for row in (ai or {}).get("order", []) if isinstance(ai, dict) else []:
        sid = row.get("skill_id") if isinstance(row, dict) else None
        if sid in usable and sid not in seen:
            seen.add(sid)
            reason = row.get("reason")
            chosen.append((sid, reason.strip() if isinstance(reason, str) and reason.strip() else None))
    chosen += [(sid, None) for sid in fallback if sid not in seen]
    units = []
    for sid, reason in chosen:
        state = skill_map[sid]
        fast = _is_fast(state)
        units.append(PlanUnit(sid, reason or _reason(state, fast), fast))
    return units


# ---- building through the model -------------------------------------------------

SYSTEM = (
    "You are an SAT study planner building a one-skill-at-a-time course for a student. You get each skill's id, the "
    "student's accuracy and number of answers so far, and how many questions are available. Decide the order to study "
    "ALL the skills: usually the skills that will raise their score most come first, strong skills last, and related "
    "skills close together. Reply with ONLY JSON: "
    '{"summary": "2-3 sentences to the student about the shape of their plan and why", '
    '"order": [{"skill_id": "...", "reason": "one plain sentence to the student, at most 20 words"}]}. '
    "Use only the given skill ids, each at most once."
)


class _AiPlan(BaseModel):
    summary: str = ""
    order: list[dict[str, Any]] = []


def _compact(pack: ExamPack, skill_map: dict[str, SkillState], bank_counts: dict[str, int]) -> str:
    names = {s.id: s.name for s in pack.skills()}
    rows = [
        {"skill_id": sid, "name": names[sid], "accuracy": round(skill_map[sid].accuracy, 2), "answers": skill_map[sid].n}
        for sid in names if bank_counts.get(sid, 0) > 0
    ]
    return json.dumps({"skills": rows}, separators=(",", ":"))


def _code_summary(units: list[PlanUnit]) -> str:
    weak = sum(1 for u in units if not u.fast_track)
    quick = len(units) - weak
    tail = f" {quick} skill{'s' if quick != 1 else ''} you already do well on get a single quick check." if quick else ""
    return f"Your plan has {len(units)} units, one skill each, weakest first.{tail}"


async def build_plan(
    pack: ExamPack, skill_map: dict[str, SkillState], bank_counts: dict[str, int], *, llm: Callable, confirmed: bool
) -> BuiltPlan:
    ai: dict | None = None
    summary = ""
    try:
        done = await llm(Task.PLAN, SYSTEM, [{"role": "user", "content": _compact(pack, skill_map, bank_counts)}], confirmed=confirmed)
        blob = outer_json_object(done.text)
        parsed = _AiPlan.model_validate(json.loads(blob)) if blob else None
        if parsed and parsed.order:
            ai, summary = parsed.model_dump(), parsed.summary.strip()
    except DeepNotConfirmed:
        raise
    except (LlmUnavailable, ValueError, ValidationError):
        ai = None
    units = order_skills(pack, skill_map, bank_counts, ai)
    return BuiltPlan(summary or _code_summary(units), units, ai is not None)


# ---- the store -------------------------------------------------------------------

_COLUMNS = "skill_id, position, reason, stage, fast_track, practice_n, practice_right, recent, check_fails, best_check, defers"


def _unit(row) -> Unit:
    return Unit(
        row["skill_id"], row["position"], row["reason"], row["stage"], bool(row["fast_track"]), row["practice_n"],
        row["practice_right"], tuple(c == "1" for c in row["recent"]), row["check_fails"], row["best_check"], row["defers"],
    )


def practice_ready(practice_n: int, recent: tuple[bool, ...]) -> bool:
    if practice_n >= PRACTICE_CAP:
        return True
    return practice_n >= PRACTICE_MIN and sum(recent[-PRACTICE_RECENT:]) >= PRACTICE_RECENT_RIGHT


class StudyStore:
    def __init__(self, db_path: Path):
        self._path = db_path
        with connect(db_path) as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS study_units (
                    skill_id TEXT PRIMARY KEY, position INTEGER NOT NULL, reason TEXT NOT NULL,
                    stage TEXT NOT NULL, fast_track INTEGER NOT NULL DEFAULT 0, practice_n INTEGER NOT NULL DEFAULT 0,
                    practice_right INTEGER NOT NULL DEFAULT 0, recent TEXT NOT NULL DEFAULT '',
                    check_fails INTEGER NOT NULL DEFAULT 0, best_check INTEGER, defers INTEGER NOT NULL DEFAULT 0)"""
            )
            conn.execute("CREATE TABLE IF NOT EXISTS study_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            conn.execute(
                """CREATE TABLE IF NOT EXISTS study_checks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, skill_id TEXT NOT NULL, at REAL NOT NULL,
                    correct INTEGER NOT NULL, n INTEGER NOT NULL, passed INTEGER NOT NULL, review TEXT)"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS score_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, total INTEGER NOT NULL,
                    rw INTEGER NOT NULL, math INTEGER NOT NULL, n_used INTEGER NOT NULL)"""
            )

    # plan
    def has_plan(self) -> bool:
        with connect(self._path) as conn:
            return conn.execute("SELECT COUNT(*) FROM study_units").fetchone()[0] > 0

    def save_plan(self, units: list[PlanUnit], *, summary: str, ai: bool) -> None:
        """Store a plan. Units already finished stay finished when a plan is rebuilt."""
        with connect(self._path) as conn:
            finished = {
                r["skill_id"]: (r["best_check"], r["defers"])
                for r in conn.execute("SELECT skill_id, best_check, defers FROM study_units WHERE stage='done'")
            }
            conn.execute("DELETE FROM study_units")
            for position, u in enumerate(units):
                if u.skill_id in finished:
                    best, defers = finished[u.skill_id]
                    conn.execute(
                        f"INSERT INTO study_units ({_COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (u.skill_id, position, u.reason, "done", int(u.fast_track), 0, 0, "", 0, best, defers),
                    )
                else:
                    conn.execute(
                        f"INSERT INTO study_units ({_COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (u.skill_id, position, u.reason, "check" if u.fast_track else "learn", int(u.fast_track), 0, 0, "", 0, None, 0),
                    )
            conn.execute("INSERT OR REPLACE INTO study_meta VALUES ('summary', ?)", (summary,))
            conn.execute("INSERT OR REPLACE INTO study_meta VALUES ('ai', ?)", ("1" if ai else "0",))
            conn.execute("INSERT OR REPLACE INTO study_meta VALUES ('created_at', ?)", (str(time.time()),))

    def _meta(self, key: str, default: str = "") -> str:
        with connect(self._path) as conn:
            row = conn.execute("SELECT value FROM study_meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def summary(self) -> str:
        return self._meta("summary")

    def built_with_ai(self) -> bool:
        return self._meta("ai") == "1"

    def units(self) -> list[Unit]:
        with connect(self._path) as conn:
            return [_unit(r) for r in conn.execute(f"SELECT {_COLUMNS} FROM study_units ORDER BY position")]

    def get(self, skill_id: str) -> Unit | None:
        with connect(self._path) as conn:
            row = conn.execute(f"SELECT {_COLUMNS} FROM study_units WHERE skill_id=?", (skill_id,)).fetchone()
        return _unit(row) if row else None

    def current(self) -> Unit | None:
        return next((u for u in self.units() if u.stage != "done"), None)

    def progress(self) -> tuple[int, int]:
        units = self.units()
        return sum(1 for u in units if u.stage == "done"), len(units)

    def require_current(self, skill_id: str) -> Unit:
        cur = self.current()
        if cur is None or cur.skill_id != skill_id:
            raise NotAllowed("That unit isn't open yet. Your tutor opens them in order.")
        return cur

    def _update(self, skill_id: str, **fields: Any) -> Unit:
        if "recent" in fields:
            fields["recent"] = "".join("1" if c else "0" for c in fields["recent"])
        sets = ", ".join(f"{k}=?" for k in fields)
        with connect(self._path) as conn:
            conn.execute(f"UPDATE study_units SET {sets} WHERE skill_id=?", (*fields.values(), skill_id))
        unit = self.get(skill_id)
        assert unit is not None
        return unit

    # the three steps
    def finish_lesson(self, skill_id: str) -> Unit:
        cur = self.require_current(skill_id)
        if cur.stage != "learn":
            raise NotAllowed("You're already past the lesson.")
        return self._update(skill_id, stage="practice")

    def record_practice(self, skill_id: str, correct: bool) -> Unit:
        cur = self.require_current(skill_id)
        if cur.stage != "practice":
            raise NotAllowed("Guided practice isn't open for this unit right now.")
        recent = (*cur.recent, correct)[-PRACTICE_RECENT:]
        n = cur.practice_n + 1
        return self._update(
            skill_id, practice_n=n, practice_right=cur.practice_right + int(correct), recent=recent,
            stage="check" if practice_ready(n, recent) else "practice",
        )

    def record_check(self, skill_id: str, *, correct: int, n: int, passed: bool, review: str | None = None) -> Unit:
        cur = self.require_current(skill_id)
        if cur.stage != "check":
            raise NotAllowed("The mastery check isn't open for this unit yet.")
        with connect(self._path) as conn:
            conn.execute("INSERT INTO study_checks (skill_id, at, correct, n, passed, review) VALUES (?,?,?,?,?,?)",
                         (skill_id, time.time(), correct, n, int(passed), review))
        if passed:
            return self._update(skill_id, stage="done", best_check=max(correct, cur.best_check or 0))
        if cur.fast_track:   # they were not as strong as their numbers said: teach it properly
            return self._update(skill_id, stage="learn", fast_track=0, check_fails=cur.check_fails + 1)
        return self._update(skill_id, stage="practice", check_fails=cur.check_fails + 1, practice_n=0, practice_right=0, recent=())

    def defer(self, skill_id: str) -> Unit:
        """Set a stuck unit aside to the end of the plan. Anything else is refused: no skipping."""
        cur = self.require_current(skill_id)
        if not cur.stuck:
            raise NotAllowed("Your tutor only lets you move on when you're stuck. Keep going: you can do this one.")
        rest = [u.skill_id for u in self.units() if u.skill_id != skill_id] + [skill_id]
        with connect(self._path) as conn:
            for position, sid in enumerate(rest):
                conn.execute("UPDATE study_units SET position=? WHERE skill_id=?", (position, sid))
        return self._update(
            skill_id, stage="practice", check_fails=0, practice_n=0, practice_right=0, recent=(), defers=cur.defers + 1,
        )

    def checks(self, skill_id: str) -> list[dict]:
        with connect(self._path) as conn:
            rows = conn.execute("SELECT at, correct, n, passed, review FROM study_checks WHERE skill_id=? ORDER BY id", (skill_id,))
            return [{"at": r["at"], "correct": r["correct"], "n": r["n"], "passed": bool(r["passed"]), "review": r["review"]} for r in rows]

    # predicted score over time
    def log_score(self, total: int, rw: int, math: int, *, n_used: int) -> None:
        with connect(self._path) as conn:
            last = conn.execute("SELECT n_used FROM score_log ORDER BY id DESC LIMIT 1").fetchone()
            if last is None or last["n_used"] != n_used:
                conn.execute("INSERT INTO score_log (at, total, rw, math, n_used) VALUES (?,?,?,?,?)",
                             (time.time(), total, rw, math, n_used))

    def score_history(self, limit: int = 40) -> list[dict]:
        with connect(self._path) as conn:
            rows = conn.execute("SELECT at, total, rw, math FROM score_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"at": r["at"], "total": r["total"], "rw": r["rw"], "math": r["math"]} for r in reversed(rows)]
