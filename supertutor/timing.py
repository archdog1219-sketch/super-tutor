"""Time management: how long each kind of question takes, against the pace the real test allows.

The times come from the answers themselves (every saved attempt keeps the seconds it took), so nothing new is stored
and the tutor "remembers" simply because the attempts do. Nothing here calls a model.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Callable

from supertutor.attempts import Attempt
from supertutor.pack import ExamPack

#: Seconds per question the digital SAT allows: math is 44 questions in 70 minutes (two 35-minute modules of 22), reading and writing 54 in 64 (two 32-minute modules of 27).
PACE = {"math": 70 * 60 / 44, "rw": 64 * 60 / 54}
OUTLIER_CAP = 300     # a tab left open must not count as a ten minute question
MIN_N = 3             # answers before a kind of question is judged
SLOW_RATIO = 1.15     # this far over the pace is worth working on

_SECTION_NAME = {"math": "Math", "rw": "Reading and writing"}


def clock(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def _avg(values: list[float]) -> float:
    return sum(values) / len(values)


def timing_report(attempts: list[Attempt], pack: ExamPack, difficulty_of: Callable[[str], str | None]) -> dict:
    skill_info = {s.id: (s, next(d for d in pack.domains if d.id == s.domain_id)) for s in pack.skills()}
    timed = [(a, min(float(a.time_seconds), OUTLIER_CAP)) for a in attempts if a.time_seconds and a.time_seconds > 0 and a.skill_id in skill_info]
    if not timed:
        return {
            "n": 0, "avg": None, "pace": PACE, "sections": [], "domains": [], "skills": [], "slowest": [], "difficulty": [],
            "right_wrong": {"right": None, "wrong": None},
            "insights": ["Answer some questions and your tutor will start tracking how long each kind takes you."],
        }

    by_skill: dict[str, list[float]] = defaultdict(list)
    by_domain: dict[str, list[float]] = defaultdict(list)
    by_section: dict[str, list[float]] = defaultdict(list)
    by_level: dict[str, list[float]] = defaultdict(list)
    right: list[float] = []
    wrong: list[float] = []
    for a, secs in timed:
        skill, domain = skill_info[a.skill_id]
        by_skill[skill.id].append(secs)
        by_domain[domain.id].append(secs)
        by_section[domain.section].append(secs)
        level = difficulty_of(a.question_ref) if a.question_ref else None
        if level:
            by_level[level].append(secs)
        (right if a.correct else wrong).append(secs)

    def row(kind_id: str, name: str, section: str, values: list[float]) -> dict:
        avg = _avg(values)
        return {"id": kind_id, "name": name, "section": section, "n": len(values), "avg": round(avg, 1), "pace": round(PACE[section], 1), "ratio": avg / PACE[section]}

    skills = sorted((row(sid, skill_info[sid][0].name, skill_info[sid][1].section, v) for sid, v in by_skill.items()), key=lambda r: -r["ratio"])
    domains = sorted((row(d.id, d.name, d.section, by_domain[d.id]) for d in pack.domains if d.id in by_domain), key=lambda r: -r["ratio"])
    sections = [
        {"section": sec, "name": _SECTION_NAME[sec], "n": len(v), "avg": round(_avg(v), 1), "pace": round(PACE[sec], 1), "ratio": _avg(v) / PACE[sec]}
        for sec, v in sorted(by_section.items())
    ]
    slowest = [r for r in skills if r["n"] >= MIN_N][:3]
    difficulty = [{"level": lv, "n": len(by_level[lv]), "avg": round(_avg(by_level[lv]), 1)} for lv in ("easy", "medium", "hard") if by_level[lv]]
    rw = {"right": round(_avg(right), 1) if right else None, "wrong": round(_avg(wrong), 1) if wrong else None}
    overall = _avg([s for _, s in timed])

    insights: list[str] = []
    if slowest and slowest[0]["ratio"] >= SLOW_RATIO:
        top = slowest[0]
        insights.append(
            f"{top['name']} is your slowest kind: {clock(top['avg'])} on average against about {clock(top['pace'])} the test allows. "
            "Practice it under the clock and learn the shortcut for it."
        )
    over = [r for r in slowest[1:] if r["ratio"] >= SLOW_RATIO]
    if over:
        insights.append("Also slow: " + ", ".join(f"{r['name']} ({clock(r['avg'])})" for r in over) + ".")
    for s in sections:
        if s["n"] >= MIN_N and s["ratio"] >= SLOW_RATIO:
            insights.append(f"Across {s['name']} you average {clock(s['avg'])} a question, over the {clock(s['pace'])} the test gives you.")
    if len(right) >= MIN_N and len(wrong) >= MIN_N and wrong and right and _avg(wrong) < 0.7 * _avg(right):
        insights.append(
            f"You get the wrong ones in {clock(_avg(wrong))} but the right ones take {clock(_avg(right))}: you may be rushing "
            "the questions you miss. Slow down on the first read."
        )
    if not insights:
        insights.append(f"Your pace looks fine: {clock(overall)} a question on average. Keep timing yourself.")

    return {
        "n": len(timed), "avg": round(overall, 1), "pace": PACE, "sections": sections, "domains": domains, "skills": skills,
        "slowest": slowest, "difficulty": difficulty, "right_wrong": rw, "insights": insights,
    }


def average_seconds_by_skill(attempts: list[Attempt]) -> dict[str, float]:
    """Mean seconds per skill (outliers capped), for skills with enough timed answers, to inform the study planner."""
    by: dict[str, list[float]] = defaultdict(list)
    for a in attempts:
        if a.time_seconds and a.time_seconds > 0:
            by[a.skill_id].append(min(float(a.time_seconds), OUTLIER_CAP))
    return {sid: round(_avg(v), 1) for sid, v in by.items() if len(v) >= MIN_N}
