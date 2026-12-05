"""The study plan: a tutor-made path through the areas you need to work on, one skill at a time.

Each unit starts with a problem, not a lesson. The tutor picks the questions and their difficulty from the question bank
and steers by how you are doing: a right answer steps up, a wrong one steps down, and every answer shows the right
answer (a wrong one is walked through). A short lesson appears only when you struggle (two misses in a row, or three of
the last five). Four of your last five right, with most of them at medium or hard, finishes the unit and opens the next.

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
MASTER_WINDOW = 5            # the answers that count toward finishing a unit
MASTER_RIGHT = 4             # right out of the window
MASTER_MIN_N = 5             # answers before a unit can finish
MASTER_HARD_MIN = 3          # of the right answers in the window, at least this many at medium or hard
STRUGGLE_WRONG = 3           # wrong out of the last five, or two wrong in a row, means a lesson
MAX_LESSONS = 2              # lessons per unit; a third time round the tutor offers to set the unit aside
LESSON_GAP = 4               # answers needed after a lesson before another can be triggered
STUCK_AFTER = 16             # answers on one unit without finishing it
STRONG_ACCURACY = 0.85       # already good at it...
STRONG_MIN_ANSWERS = 6       # ...on enough evidence to trust: such a skill starts on harder questions
LEVELS = ("easy", "medium", "hard")

Stage = str  # "practice" | "learn" (a lesson, because you struggled) | "done"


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
    levels: tuple[str, ...]
    level: str            # the difficulty of the next question
    lessons: int
    since_lesson: int
    defers: int

    @property
    def stuck(self) -> bool:
        if self.stage == "done":
            return False
        return self.practice_n >= STUCK_AFTER or (self.lessons >= MAX_LESSONS and is_struggling(self.recent))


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
        return f"You already get {pct}% of these right. We start on harder questions to confirm it."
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
        if isinstance(sid, str) and sid in usable and sid not in seen:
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
    "student's accuracy and number of answers so far, how many questions are available, and sometimes avg_seconds (how long "
    "they take per question; the real test allows about 60 s in math and 71 s in reading and writing). Skills they are slow on "
    "deserve earlier attention for time management. Decide the order to study "
    "ALL the skills: usually the skills that will raise their score most come first, strong skills last, and related "
    "skills close together. Reply with ONLY JSON: "
    '{"summary": "2-3 sentences to the student about the shape of their plan and why", '
    '"order": [{"skill_id": "...", "reason": "one plain sentence to the student, at most 20 words"}]}. '
    "Use only the given skill ids, each at most once."
)


class _AiPlan(BaseModel):
    summary: str = ""
    order: list[dict[str, Any]] = []


def _compact(pack: ExamPack, skill_map: dict[str, SkillState], bank_counts: dict[str, int], seconds: dict[str, float] | None = None) -> str:
    names = {s.id: s.name for s in pack.skills()}
    rows = [
        {"skill_id": sid, "name": names[sid], "accuracy": round(skill_map[sid].accuracy, 2), "answers": skill_map[sid].n,
         **({"avg_seconds": seconds[sid]} if seconds and sid in seconds else {})}
        for sid in names if bank_counts.get(sid, 0) > 0
    ]
    return json.dumps({"skills": rows}, separators=(",", ":"))


def _code_summary(units: list[PlanUnit]) -> str:
    weak = sum(1 for u in units if not u.fast_track)
    quick = len(units) - weak
    tail = f" {quick} skill{'s' if quick != 1 else ''} you already do well on get a single quick check." if quick else ""
    return f"Your plan has {len(units)} units, one skill each, weakest first.{tail}"


async def build_plan(
    pack: ExamPack, skill_map: dict[str, SkillState], bank_counts: dict[str, int], *, llm: Callable, confirmed: bool,
    seconds: dict[str, float] | None = None,
) -> BuiltPlan:
    ai: dict | None = None
    summary = ""
    try:
        done = await llm(Task.PLAN, SYSTEM, [{"role": "user", "content": _compact(pack, skill_map, bank_counts, seconds)}], confirmed=confirmed)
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


# ---- tips from the student ----------------------------------------------------------

@dataclass(frozen=True)
class Prefs:
    """What the student told the tutor about how to study: only some difficulties, one section, a shorter plan."""
    levels: tuple[str, ...] = ()
    section: str | None = None
    areas: tuple[str, ...] = ()
    max_units: int | None = None
    #: Specific kinds of question (skill ids), narrower than an area.
    skills: tuple[str, ...] = ()
    #: Study the kinds of question that take the student longest first.
    slow_first: bool = False
    #: Only the kinds of question that take longer than the test allows.
    slow_only: bool = False

    def to_dict(self) -> dict:
        return {"levels": list(self.levels), "section": self.section, "areas": list(self.areas), "max_units": self.max_units,
                "skills": list(self.skills), "slow_first": self.slow_first, "slow_only": self.slow_only}

    @staticmethod
    def from_dict(d: dict | None) -> "Prefs":
        d = d if isinstance(d, dict) else {}

        def listed(key: str) -> list:  # the model may send a number or true where a list belongs: that means nothing
            value = d.get(key)
            return [value] if isinstance(value, str) else value if isinstance(value, list) else []

        levels = tuple(x for x in LEVELS if x in listed("levels"))
        section = d.get("section") if d.get("section") in ("math", "rw") else None
        mu = d.get("max_units")
        return Prefs(levels, section, tuple(a for a in listed("areas") if isinstance(a, str)),
                     mu if isinstance(mu, int) and 1 <= mu <= 60 else None,
                     tuple(a for a in listed("skills") if isinstance(a, str)), bool(d.get("slow_first")), bool(d.get("slow_only")))

    @property
    def empty(self) -> bool:
        return not (self.levels or self.section or self.areas or self.max_units or self.skills or self.slow_first or self.slow_only)

    def describe(self) -> str:
        bits = []
        if self.levels:
            bits.append(" and ".join(self.levels) + " questions only")
        if self.section:
            bits.append("math only" if self.section == "math" else "reading and writing only")
        if self.areas:
            bits.append(f"{len(self.areas)} chosen area{'s' if len(self.areas) != 1 else ''}")
        if self.skills:
            bits.append(f"{len(self.skills)} chosen kind{'s' if len(self.skills) != 1 else ''} of question")
        if self.slow_only:
            bits.append("only the kinds that take you longer than the test allows")
        elif self.slow_first:
            bits.append("the kinds that take you longest first")
        if self.max_units:
            bits.append(f"at most {self.max_units} units")
        return ", ".join(bits) or "no special instructions"


def apply_prefs(units: list[PlanUnit], pack: ExamPack, prefs: Prefs, avg_seconds: dict[str, float] | None = None) -> list[PlanUnit]:
    """Narrow and reorder a plan to what the student asked for. ``avg_seconds`` is how long they take on each kind of question
    (only kinds with enough timed answers appear), used for "the ones that take me longest"."""
    from supertutor.timing import PACE

    domain_of = {s.id: d for d in pack.domains for s in d.skills}
    kept = [
        u for u in units
        if (not prefs.section or domain_of[u.skill_id].section == prefs.section)
        and (not prefs.areas or domain_of[u.skill_id].id in prefs.areas)
        and (not prefs.skills or u.skill_id in prefs.skills)
    ]
    wanted = bool(prefs.section or prefs.areas or prefs.skills)
    seconds = avg_seconds or {}
    if prefs.slow_only and kept:
        slow = [u for u in kept if seconds.get(u.skill_id, 0) >= PACE[domain_of[u.skill_id].section]]
        kept = slow or kept   # nothing is timed as slow yet: keep them all, longest first
    if (prefs.slow_first or prefs.slow_only) and kept:
        kept = sorted(kept, key=lambda u: -seconds.get(u.skill_id, 0))   # stable: untimed kinds keep their order, after the timed ones
    kept = kept or ([] if wanted else units)
    return kept[: prefs.max_units] if prefs.max_units else kept


TIPS_SYSTEM = (
    "You are an SAT tutor. The student is telling you how they want to study. Turn it into settings and answer them "
    "in one or two friendly sentences. Reply with ONLY JSON: "
    '{"reply": "what you will do, to the student", "difficulty": [], "section": null, "areas": [], "skills": [], "slow_first": false, '
    '"slow_only": false, "max_units": null, "reset": false}. '
    '"difficulty" is a list from easy, medium, hard (empty means all). "section" is "math", "rw" or null. '
    '"areas" is a list of area ids from the given list (empty means all). "skills" is a list of skill ids from the given list, for when '
    'they name specific kinds of question. "slow_first" is true when they want the kinds of question that take them longest (the time-consuming '
    'ones) first; "slow_only" is true when they want only those. "max_units" is the most skills to cover (a short plan when they are short on '
    "time, for example 6) or null. Only include what they asked for; a request can combine several of these. "
    '"reset": true if they want to go back to the normal full plan.'
)

_WORDS = {"easy": ("easy",), "medium": ("medium", "moderate"), "hard": ("hard", "difficult", "challenging")}


def keyword_tips(message: str) -> dict:
    """The same settings read straight from the words, for when the tutor model cannot be reached."""
    t = message.lower()
    out: dict[str, Any] = {"reset": any(w in t for w in ("reset", "start over", "normal plan", "full plan", "everything again"))}
    out["difficulty"] = [lv for lv, words in _WORDS.items() if any(w in t for w in words)]
    out["section"] = "math" if "math" in t and not any(w in t for w in ("reading", "writing", "english", "grammar")) else (
        "rw" if any(w in t for w in ("reading", "writing", "english", "grammar", "verbal")) and "math" not in t else None)
    areas = []
    for words, area in (
        (("geometry", "trig", "triangle", "circle"), "geometry-and-trigonometry"), (("algebra", "linear"), "algebra"),
        (("advanced math", "quadratic", "nonlinear", "exponential"), "advanced-math"), (("data analysis", "statistics", "probability", "percent", "problem solving"), "problem-solving-and-data-analysis"),
        (("craft and structure", "vocabulary", "words in context"), "craft-and-structure"), (("information and ideas", "inference", "evidence"), "information-and-ideas"),
        (("conventions", "grammar", "punctuation"), "standard-english-conventions"), (("expression of ideas", "transition", "synthesis"), "expression-of-ideas"),
    ):
        if any(w in t for w in words):
            areas.append(area)
    out["areas"] = areas
    out["slow_first"] = any(w in t for w in ("time consuming", "time-consuming", "take me the longest", "takes me the longest", "take the longest", "slowest", "take too long", "takes too long", "longest to"))
    out["max_units"] = 6 if any(w in t for w in ("quick", "fast", "soon", "tomorrow", "tonight", "this week", "coming up", "short on time", "little time", "cram", "rush")) else None
    return out


def merge_prefs(old: Prefs, parsed: dict) -> Prefs:
    """Fold the student's newest instruction into what they asked before.

    A new choice of section, areas or kinds of question replaces the old one instead of piling on top of it: asking for math after having asked for
    one reading area used to leave "math" and "that reading area" together, which matches nothing, and the tutor said it found no questions.
    """
    from supertutor.pack import SAT_PACK

    if parsed.get("reset"):
        return Prefs()
    section_of = {d.id: d.section for d in SAT_PACK.domains}
    skill_section = {sk.id: d.section for d in SAT_PACK.domains for sk in d.skills}
    skill_area = {sk.id: d.id for d in SAT_PACK.domains for sk in d.skills}
    new = Prefs.from_dict({"levels": parsed.get("difficulty"), "section": parsed.get("section"), "areas": parsed.get("areas"), "max_units": parsed.get("max_units"),
                           "skills": parsed.get("skills"), "slow_first": parsed.get("slow_first"), "slow_only": parsed.get("slow_only")})
    new_areas = tuple(a for a in new.areas if a in section_of)      # ignore names the tutor made up
    new_skills = tuple(k for k in new.skills if k in skill_section)
    if new_skills:
        sections = {skill_section[k] for k in new_skills}
        section = next(iter(sections)) if len(sections) == 1 else None
        areas = tuple(sorted({skill_area[k] for k in new_skills}))
        skills = new_skills
    elif new.section or new_areas:
        section = new.section
        areas = new_areas or tuple(a for a in old.areas if section_of.get(a) == section)   # keep earlier areas only if they fit the new section
        skills = ()
    else:
        section, areas, skills = old.section, tuple(a for a in old.areas if a in section_of), tuple(k for k in old.skills if k in skill_section)
    slow_only = new.slow_only or old.slow_only      # a "do not" is a reset or a fresh instruction: only a "yes" turns these on
    slow_first = new.slow_first or new.slow_only or old.slow_first
    return Prefs(new.levels or old.levels, section, areas, new.max_units or old.max_units, skills, slow_first, slow_only)


async def read_tips(message: str, pack: ExamPack, old: Prefs, *, llm: Callable) -> tuple[Prefs, str]:
    """Understand what the student asked. Returns the new settings and the tutor's reply."""
    areas = [{"id": d.id, "name": d.name, "section": d.section, "skills": [{"id": sk.id, "name": sk.name} for sk in d.skills]} for d in pack.domains]
    prompt = json.dumps({"areas": areas, "current": old.to_dict(), "student": message[:600]}, separators=(",", ":"))
    parsed: dict | None = None
    try:
        done = await llm(Task.TIPS, TIPS_SYSTEM, [{"role": "user", "content": prompt}], confirmed=False)
        blob = outer_json_object(done.text)
        data = json.loads(blob) if blob else None
        if isinstance(data, dict) and any(k in data for k in ("difficulty", "section", "areas", "max_units", "reset")):
            parsed = data
    except (LlmUnavailable, ValueError):
        parsed = None
    reply = ""
    if parsed is None:
        parsed = keyword_tips(message)
    elif isinstance(parsed.get("reply"), str):
        reply = parsed["reply"].strip()
    prefs = merge_prefs(old, parsed)
    if not reply:
        reply = "Back to your normal, full plan." if prefs.empty else f"Got it: {prefs.describe()}. I've rebuilt your plan to match."
    return prefs, reply


# ---- the store -------------------------------------------------------------------

_COLUMNS = "skill_id, position, reason, stage, fast_track, practice_n, practice_right, recent, levels, level, lessons, since_lesson, defers"


def _unit(row) -> Unit:
    return Unit(
        row["skill_id"], row["position"], row["reason"], row["stage"], bool(row["fast_track"]), row["practice_n"],
        row["practice_right"], tuple(c == "1" for c in row["recent"]), tuple(x for x in row["levels"].split(",") if x),
        row["level"], row["lessons"], row["since_lesson"], row["defers"],
    )


MAX_WINDOW = 10   # how many recent answers are kept for each unit


@dataclass(frozen=True)
class Rules:
    """What it takes to finish a unit. The student (or the tutor on their behalf) can loosen this to speed a plan up."""
    right: int = MASTER_RIGHT        # right answers needed...
    window: int = MASTER_WINDOW      # ...out of the last this many
    min_n: int = MASTER_MIN_N        # answers before a unit can finish at all
    hard_min: int = MASTER_HARD_MIN  # of the right ones in the window, at least this many at medium or hard

    def clamped(self) -> "Rules":
        window = max(3, min(MAX_WINDOW, int(self.window)))
        right = max(1, min(window, int(self.right)))
        return Rules(right, window, max(1, min(15, int(self.min_n))), max(0, min(right, int(self.hard_min))))

    def to_dict(self) -> dict:
        return {"right": self.right, "window": self.window, "min_n": self.min_n, "hard_min": self.hard_min}

    @staticmethod
    def from_dict(d: dict | None) -> "Rules":
        d = d or {}
        base = Rules()
        try:
            return Rules(int(d.get("right", base.right)), int(d.get("window", base.window)), int(d.get("min_n", base.min_n)), int(d.get("hard_min", base.hard_min))).clamped()
        except (TypeError, ValueError):
            return base

    def describe(self) -> str:
        return f"{self.right} of your last {self.window} right (at least {self.min_n} answers, {self.hard_min} of them on medium or hard)"


DEFAULT_RULES = Rules()


def is_struggling(recent: tuple[bool, ...], window: int = MASTER_WINDOW) -> bool:
    """Two misses in a row, or about three in five of the last answers."""
    if len(recent) >= 2 and not any(recent[-2:]):
        return True
    wrong = max(2, round(window * STRUGGLE_WRONG / MASTER_WINDOW))
    return len(recent) >= 4 and recent[-window:].count(False) >= wrong


def mastered(n: int, recent: tuple[bool, ...], levels: tuple[str, ...], allowed: tuple[str, ...] = (), rules: Rules = DEFAULT_RULES) -> bool:
    """Enough of the last few right (4 of 5 unless the rules say otherwise), and most of those right ones were not easy."""
    if n < rules.min_n or len(recent) < min(rules.window, rules.min_n):
        return False
    window, lv = recent[-rules.window:], levels[-rules.window:]
    if sum(window) < rules.right:
        return False
    if allowed and all(level == "easy" for level in allowed):   # the student asked for easy questions only
        return True
    return sum(1 for ok, level in zip(window, lv) if ok and level != "easy") >= rules.hard_min


def clamp_level(level: str, allowed: tuple[str, ...]) -> str:
    """The nearest difficulty the student allows (the harder one on a tie)."""
    if not allowed or level in allowed:
        return level
    i = LEVELS.index(level)
    return min(allowed, key=lambda a: (abs(LEVELS.index(a) - i), -LEVELS.index(a)))


def next_level(*, fast_track: bool, recent: tuple[bool, ...], levels: tuple[str, ...], after_lesson: str | None = None, allowed: tuple[str, ...] = ()) -> str:
    """The tutor's choice of difficulty: up after two right in a row, down after a miss, otherwise the same."""
    if after_lesson:   # just taught: come back one step easier
        return clamp_level(LEVELS[max(0, LEVELS.index(after_lesson) - 1)], allowed)
    if not recent:
        return clamp_level("hard" if fast_track else "medium", allowed)
    here = levels[-1] if levels and levels[-1] in LEVELS else "medium"
    i = LEVELS.index(here)
    if not recent[-1]:
        i -= 1
    elif len(recent) >= 2 and recent[-2]:
        i += 1
    return clamp_level(LEVELS[max(0, min(len(LEVELS) - 1, i))], allowed)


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
            have = {r["name"] for r in conn.execute("PRAGMA table_info(study_units)")}
            for col, ddl in (("levels", "TEXT NOT NULL DEFAULT ''"), ("level", "TEXT NOT NULL DEFAULT 'medium'"),
                             ("lessons", "INTEGER NOT NULL DEFAULT 0"), ("since_lesson", "INTEGER NOT NULL DEFAULT 0")):
                if col not in have:
                    conn.execute(f"ALTER TABLE study_units ADD COLUMN {col} {ddl}")
            conn.execute("CREATE TABLE IF NOT EXISTS review_done (question_id TEXT PRIMARY KEY)")
            conn.execute("CREATE TABLE IF NOT EXISTS study_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            conn.execute(
                """CREATE TABLE IF NOT EXISTS score_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, total INTEGER NOT NULL,
                    rw INTEGER NOT NULL, math INTEGER NOT NULL, n_used INTEGER NOT NULL)"""
            )
            if not conn.execute("SELECT 1 FROM study_meta WHERE key='v2'").fetchone():
                # Plans from the lesson-first version: those units now start on a problem.
                conn.execute("UPDATE study_units SET stage='practice' WHERE stage IN ('learn','check')")
                conn.execute("INSERT INTO study_meta VALUES ('v2','1')")

    # plan
    def has_plan(self) -> bool:
        with connect(self._path) as conn:
            return conn.execute("SELECT COUNT(*) FROM study_units").fetchone()[0] > 0

    def save_plan(self, units: list[PlanUnit], *, summary: str, ai: bool) -> None:
        """Store a plan. Units already finished stay finished when a plan is rebuilt."""
        allowed = self.prefs().levels
        with connect(self._path) as conn:
            finished = {r["skill_id"]: r["defers"] for r in conn.execute("SELECT skill_id, defers FROM study_units WHERE stage='done'")}
            conn.execute("DELETE FROM study_units")
            for position, u in enumerate(units):
                if u.skill_id in finished:
                    defers = finished[u.skill_id]
                    conn.execute(
                        f"INSERT INTO study_units ({_COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (u.skill_id, position, u.reason, "done", int(u.fast_track), 0, 0, "", "", "medium", 0, 0, defers),
                    )
                else:
                    conn.execute(
                        f"INSERT INTO study_units ({_COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (u.skill_id, position, u.reason, "practice", int(u.fast_track), 0, 0, "", "",
                         next_level(fast_track=u.fast_track, recent=(), levels=(), allowed=allowed), 0, 0, 0),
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
        if "levels" in fields:
            fields["levels"] = ",".join(fields["levels"])
        sets = ", ".join(f"{k}=?" for k in fields)
        with connect(self._path) as conn:
            conn.execute(f"UPDATE study_units SET {sets} WHERE skill_id=?", (*fields.values(), skill_id))
        unit = self.get(skill_id)
        assert unit is not None
        return unit

    # questions from the diagnostic the student has walked through
    def reviewed(self) -> set[str]:
        with connect(self._path) as conn:
            return {r["question_id"] for r in conn.execute("SELECT question_id FROM review_done")}

    def mark_reviewed(self, question_id: str) -> None:
        with connect(self._path) as conn:
            conn.execute("INSERT OR IGNORE INTO review_done VALUES (?)", (question_id,))

    # how much it takes to finish a unit
    def rules(self) -> Rules:
        raw = self._meta("rules")
        try:
            return Rules.from_dict(json.loads(raw)) if raw else DEFAULT_RULES
        except ValueError:
            return DEFAULT_RULES

    def set_rules(self, rules: Rules) -> Rules:
        rules = rules.clamped()
        with connect(self._path) as conn:
            conn.execute("INSERT OR REPLACE INTO study_meta VALUES ('rules', ?)", (json.dumps(rules.to_dict()),))
        return rules

    # what the student asked for
    def prefs(self) -> Prefs:
        raw = self._meta("prefs")
        try:
            return Prefs.from_dict(json.loads(raw)) if raw else Prefs()
        except ValueError:
            return Prefs()

    def set_prefs(self, prefs: Prefs) -> None:
        with connect(self._path) as conn:
            conn.execute("INSERT OR REPLACE INTO study_meta VALUES ('prefs', ?)", (json.dumps(prefs.to_dict()),))

    def tips_log(self) -> list[dict]:
        try:
            return json.loads(self._meta("tips_log") or "[]")
        except ValueError:
            return []

    def add_tip_exchange(self, said: str, reply: str) -> None:
        log = (self.tips_log() + [{"role": "student", "text": said}, {"role": "tutor", "text": reply}])[-20:]
        with connect(self._path) as conn:
            conn.execute("INSERT OR REPLACE INTO study_meta VALUES ('tips_log', ?)", (json.dumps(log),))

    # working a unit
    def record_practice(self, skill_id: str, correct: bool, level: str | None = None) -> Unit:
        """Count one answer. This is also where the tutor decides: finished, needs a lesson, or the next difficulty."""
        cur = self.require_current(skill_id)
        if cur.stage != "practice":
            raise NotAllowed("Practice isn't open for this unit right now. Finish the lesson first.")
        rules = self.rules()
        recent = (*cur.recent, correct)[-MAX_WINDOW:]
        levels = (*cur.levels, level if level in LEVELS else "medium")[-MAX_WINDOW:]
        n, since = cur.practice_n + 1, cur.since_lesson + 1
        fields: dict[str, Any] = dict(practice_n=n, practice_right=cur.practice_right + int(correct), recent=recent, levels=levels, since_lesson=since)
        allowed = self.prefs().levels
        if mastered(n, recent, levels, allowed, rules):
            return self._update(skill_id, stage="done", **fields)
        if is_struggling(recent, rules.window) and cur.lessons < MAX_LESSONS and (cur.lessons == 0 or since >= LESSON_GAP):
            return self._update(skill_id, stage="learn", **fields)
        return self._update(skill_id, level=next_level(fast_track=cur.fast_track, recent=recent, levels=levels, allowed=allowed), **fields)

    def finish_lesson(self, skill_id: str) -> Unit:
        """The lesson is read: back to problems, one step easier, with a clean slate for the struggle rule."""
        cur = self.require_current(skill_id)
        if cur.stage != "learn":
            raise NotAllowed("There's no lesson to finish right now.")
        here = cur.levels[-1] if cur.levels else "medium"
        return self._update(
            skill_id, stage="practice", lessons=cur.lessons + 1, since_lesson=0, recent=(), levels=(),
            level=next_level(fast_track=False, recent=(), levels=(), after_lesson=here, allowed=self.prefs().levels),
        )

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
            skill_id, stage="practice", practice_n=0, practice_right=0, recent=(), levels=(), level=clamp_level("easy", self.prefs().levels), lessons=0,
            since_lesson=0, defers=cur.defers + 1,
        )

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
