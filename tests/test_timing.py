"""Time management: how long each kind of question takes, against the real test's pace."""

from __future__ import annotations

import time

from supertutor.attempts import Attempt
from supertutor.pack import SAT_PACK
from supertutor.timing import MIN_N, OUTLIER_CAP, PACE, timing_report
from tests.test_api import env, q  # noqa: F401  (env is a fixture)

NOW = time.time()


def att(skill, seconds, correct=True, ref=None, i=[0]):
    i[0] += 1
    return Attempt(skill_id=skill, correct=correct, occurred_at=NOW - i[0], source="practice", question_ref=ref or f"{skill}-{i[0]}",
                   student_answer="B", correct_answer="B", time_seconds=seconds, dedupe_seed=f"t{i[0]}")


def levels(_ref):
    return "medium"


def test_the_pace_matches_the_real_test():
    assert 95 <= PACE["math"] <= 96 and 70 <= PACE["rw"] <= 72       # 44 questions in 70 minutes; 54 in 64


def test_no_times_means_an_empty_report_with_a_hint():
    r = timing_report([att("circles", None)], SAT_PACK, levels)
    assert r["n"] == 0 and r["avg"] is None and r["skills"] == [] and r["insights"]


def test_averages_by_section_domain_and_skill_skip_untimed_answers():
    rows = [att("circles", 100), att("circles", 80), att("circles", 120), att("circles", None), att("percentages", 40), att("percentages", 50), att("percentages", 30)]
    r = timing_report(rows, SAT_PACK, levels)
    assert r["n"] == 6
    sk = {s["id"]: s for s in r["skills"]}
    assert sk["circles"]["avg"] == 100 and sk["circles"]["n"] == 3 and round(sk["circles"]["ratio"], 2) == round(100 / PACE["math"], 2)
    assert sk["percentages"]["avg"] == 40
    dom = {d["id"]: d for d in r["domains"]}
    assert dom["geometry-and-trigonometry"]["avg"] == 100 and dom["problem-solving-and-data-analysis"]["avg"] == 40
    assert next(s for s in r["sections"] if s["section"] == "math")["avg"] == 70


def test_a_forgotten_tab_does_not_wreck_the_average():
    rows = [att("circles", 60), att("circles", 60), att("circles", 6000)]
    r = timing_report(rows, SAT_PACK, levels)
    assert r["skills"][0]["avg"] == (60 + 60 + OUTLIER_CAP) / 3


def test_the_slowest_kinds_are_ranked_against_their_own_sections_pace_and_need_enough_answers():
    rows = [att("circles", 100)] * 0
    rows += [att("circles", 150) for _ in range(MIN_N)]                   # about 1.57x the math pace
    rows += [att("words-in-context", 90) for _ in range(MIN_N)]           # only about 1.27x the reading pace
    rows += [att("percentages", 300)]                                      # very slow but only one answer: not enough to judge
    r = timing_report(rows, SAT_PACK, levels)
    assert [s["id"] for s in r["slowest"]][:2] == ["circles", "words-in-context"]
    assert "percentages" not in [s["id"] for s in r["slowest"]]


def test_rushing_is_noticed_when_wrong_answers_are_faster_than_right_ones():
    rows = [att("circles", 70, True) for _ in range(4)] + [att("circles", 20, False) for _ in range(4)]
    r = timing_report(rows, SAT_PACK, levels)
    assert r["right_wrong"]["right"] == 70 and r["right_wrong"]["wrong"] == 20
    assert any("rush" in line.lower() for line in r["insights"])


def test_insights_name_the_slowest_area_in_plain_words():
    rows = [att("circles", 120) for _ in range(MIN_N)] + [att("percentages", 40) for _ in range(MIN_N)]
    r = timing_report(rows, SAT_PACK, levels)
    assert any("Circles" in line and "2:00" in line for line in r["insights"])


def test_difficulty_buckets_use_the_banks_ratings():
    rows = [att("circles", 30, ref="a"), att("circles", 90, ref="b")]
    r = timing_report(rows, SAT_PACK, lambda ref: "easy" if ref == "a" else "hard")
    by = {d["level"]: d for d in r["difficulty"]}
    assert by["easy"]["avg"] == 30 and by["hard"]["avg"] == 90


def test_the_api_reports_timing_from_saved_attempts(env):
    client, services, _ = env
    services.bank.add_many([q("circles-0", "circles", "easy")])
    now = time.time()
    services.attempts.add_many([Attempt(skill_id="circles", correct=True, occurred_at=now - i, source="practice", question_ref="circles-0",
                                        student_answer="B", correct_answer="B", time_seconds=75, dedupe_seed=f"api{i}") for i in range(4)])
    got = client.get("/api/timing").json()
    assert got["n"] == 4 and got["avg"] == 75 and got["skills"][0]["id"] == "circles" and got["slowest"][0]["id"] == "circles"


def test_the_study_planner_is_told_how_long_each_skill_takes():
    import json

    from supertutor.skillmap import SkillState
    from supertutor.study import _compact

    sm = {s.id: SkillState(skill_id=s.id, accuracy=0.5, confidence=0.5, n=5) for s in SAT_PACK.skills()}
    bank = {s.id: 10 for s in SAT_PACK.skills()}
    out = json.loads(_compact(SAT_PACK, sm, bank, {"circles": 95.0}))
    circles = next(r for r in out["skills"] if r["skill_id"] == "circles")
    assert circles["avg_seconds"] == 95 and "avg_seconds" not in next(r for r in out["skills"] if r["skill_id"] == "percentages")
