"""A test day game plan built from the student's own practice: what to do first, what to leave for last, and where each kind of question sits.

Everything here is arithmetic on saved attempts (accuracy and seconds per kind of question). No model is called, so the plan is instant and the numbers
are exact. A tutor can then turn it into friendly advice.

Where questions sit on the real digital SAT: in each Reading and Writing module the content areas always come in the same order (Craft and
Structure, Information and Ideas, Standard English Conventions, Expression of Ideas), so a kind of question can be found by its question number. The
numbers are approximate, because modules differ by a question or two. Math modules mix topics and run roughly from easier to harder, so there the plan
works by difficulty, not by topic position.
"""

from __future__ import annotations

from collections import defaultdict

from supertutor.attempts import Attempt
from supertutor.pack import ExamPack
from supertutor.timing import OUTLIER_CAP, PACE, clock

MIN_N = 3  # answers on a kind of question before it is judged

#: The four Reading and Writing content areas in the order they appear in every module (27 questions), with where they fall.
RW_ORDER = [
    ("craft-and-structure", 1, 8),
    ("information-and-ideas", 9, 15),
    ("standard-english-conventions", 16, 22),
    ("expression-of-ideas", 23, 27),
]
MODULE_MINUTES = {"rw": 32, "math": 35}
MODULE_QUESTIONS = {"rw": 27, "math": 22}


def _stats(attempts: list[Attempt], skill_to_group) -> dict[str, dict]:
    raw: dict[str, list[tuple[bool, float | None]]] = defaultdict(list)
    for a in attempts:
        group = skill_to_group(a.skill_id)
        if group is None:
            continue
        secs = min(float(a.time_seconds), OUTLIER_CAP) if a.time_seconds and a.time_seconds > 0 else None
        raw[group].append((bool(a.correct), secs))
    out: dict[str, dict] = {}
    for group, rows in raw.items():
        times = [s for _, s in rows if s is not None]
        out[group] = {
            "n": len(rows),
            "accuracy": sum(1 for ok, _ in rows if ok) / len(rows),
            "avg": sum(times) / len(times) if times else None,
            "timed": len(times),
        }
    return out


def _value(st: dict) -> float:
    """Points won per minute spent: accuracy divided by how long a question takes. Higher means do it first."""
    return st["accuracy"] / max(st["avg"], 20.0) * 60.0


def _line(st: dict, par: float) -> str:
    return f"{round(st['accuracy'] * 100)}% right, {clock(st['avg'])} on average (the test allows about {clock(par)})"


def _rank(items: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    judged = [i for i in items if i["judged"]]
    judged.sort(key=lambda i: -i["value"])
    unknown = [i for i in items if not i["judged"]]
    return judged, unknown, list(reversed(judged))


def build_gameplan(attempts: list[Attempt], pack: ExamPack) -> dict:
    skill = {s.id: s for s in pack.skills()}
    domain_of = {s.id: next(d for d in pack.domains if d.id == s.domain_id) for s in pack.skills()}
    rw_range = {d: (lo, hi) for d, lo, hi in RW_ORDER}

    rw_stats = _stats(attempts, lambda sid: domain_of[sid].id if sid in domain_of and domain_of[sid].section == "rw" else None)
    math_stats = _stats(attempts, lambda sid: sid if sid in domain_of and domain_of[sid].section == "math" else None)
    total_n = sum(s["n"] for s in rw_stats.values()) + sum(s["n"] for s in math_stats.values())

    # ---- Reading and Writing: by content area, in the order they appear
    rw_par = PACE["rw"]
    areas = []
    for d, lo, hi in RW_ORDER:
        dom = next((x for x in pack.domains if x.id == d), None)
        if dom is None:
            continue
        st = rw_stats.get(d)
        judged = bool(st and st["timed"] >= MIN_N and st["avg"])
        areas.append({
            "id": d, "name": dom.name, "questions": f"about {lo} to {hi}", "first": lo, "last": hi,
            "n": st["n"] if st else 0, "judged": judged,
            "accuracy": round(st["accuracy"], 2) if st else None, "avg": round(st["avg"], 1) if judged else None,
            "value": _value(st) if judged else 0.0, "summary": _line(st, rw_par) if judged else "Not enough timed answers yet.",
        })
    best, unknown, worst = _rank(areas)
    rw_order = [{"step": i + 1, "name": a["name"], "questions": a["questions"], "why": a["summary"]} for i, a in enumerate(best)]
    rw_order += [{"step": len(rw_order) + i + 1, "name": a["name"], "questions": a["questions"], "why": a["summary"]} for i, a in enumerate(unknown)]
    rw_last = [a for a in worst[:1] if len(best) >= 3 and a["value"] < best[0]["value"] * 0.75]

    rw_notes = []
    if best:
        top = best[0]
        rw_notes.append(f"Start with {top['name']} (questions {top['questions']}): {top['summary']}. It is where each minute earns you the most.")
    if rw_last:
        bad = rw_last[0]
        rw_notes.append(
            f"Leave {bad['name']} (questions {bad['questions']}) for the end of the module: {bad['summary']}. "
            "Use the question list to jump straight to it after the others, and give it whatever time is left."
        )
    slow_cut = max(round(rw_par * 1.5), 75)
    rw_notes.append(f"Move on at about {clock(slow_cut)} on any one Reading and Writing question: take your best guess, flag it, and come back if time remains.")

    # ---- Math: by kind of question, because topics are mixed through the module
    math_par = PACE["math"]
    kinds = []
    for sid, st in sorted(math_stats.items()):
        judged = bool(st["timed"] >= MIN_N and st["avg"])
        kinds.append({
            "id": sid, "name": skill[sid].name, "n": st["n"], "judged": judged,
            "accuracy": round(st["accuracy"], 2), "avg": round(st["avg"], 1) if judged else None,
            "value": _value(st) if judged else 0.0, "summary": _line(st, math_par) if judged else "Not enough timed answers yet.",
        })
    m_best, m_unknown, m_worst = _rank(kinds)
    grab = [k for k in m_best if k["accuracy"] >= 0.75 and k["avg"] <= math_par][:5]
    park = [k for k in m_worst if k["accuracy"] < 0.5 or k["avg"] > math_par * 1.3][:5]
    math_notes = [
        "Math questions run from easier to harder through each module, with the topics mixed. So go in order, answer what you can quickly, and flag the rest.",
    ]
    if grab:
        math_notes.append("Grab these on sight, because you are quick and usually right: " + "; ".join(f"{k['name']} ({_line(k, math_par)})" for k in grab) + ".")
    if park:
        math_notes.append("Flag these and come back after the rest, because they cost you the most time or points: " + "; ".join(f"{k['name']} ({_line(k, math_par)})" for k in park) + ".")
    math_cut = max(round(math_par * 1.4), 120)
    math_notes.append(f"Move on at about {clock(math_cut)} on any one Math question: guess, flag it, and return if time remains. The last few questions are the hardest, so leave them for the final pass.")

    # ---- the budget the test gives
    budget = {
        sec: {"minutes": MODULE_MINUTES[sec], "questions": MODULE_QUESTIONS[sec], "per_question": round(MODULE_MINUTES[sec] * 60 / MODULE_QUESTIONS[sec])}
        for sec in ("rw", "math")
    }
    ready = any(a["judged"] for a in areas) or any(k["judged"] for k in kinds)
    return {
        "ready": bool(ready), "answers_used": total_n,
        "message": None if ready else "Answer a few more questions with the timer on (at least three in each kind of question) and your plan fills in.",
        "budget": budget,
        "rw": {"order": rw_order, "areas": areas, "leave_for_last": [a["name"] for a in rw_last], "notes": rw_notes, "move_on_at": slow_cut},
        "math": {"kinds": kinds, "grab": [k["name"] for k in grab], "park": [k["name"] for k in park], "notes": math_notes, "move_on_at": math_cut},
    }
