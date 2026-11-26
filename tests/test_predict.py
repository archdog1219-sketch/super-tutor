"""Score prediction: a plain-language estimate from every answer the student has given."""

from __future__ import annotations

import time

from supertutor.attempts import Attempt
from supertutor.pack import SAT_PACK
from supertutor.predict import predict

NOW = time.time()
MATH = "linear-functions"          # Algebra
RW = "words-in-context"            # Craft and Structure


def attempt(skill, correct, *, ref=None, days_ago=0.0, source="practice"):
    return Attempt(skill_id=skill, correct=correct, occurred_at=NOW - days_ago * 86400, source=source, question_ref=ref)


def run(attempts, levels=None):
    levels = levels or {}
    return predict(attempts, SAT_PACK, lambda ref: levels.get(ref), NOW)


def many(skill, right, wrong, level_ref=None, **kw):
    return [attempt(skill, True, ref=level_ref, **kw) for _ in range(right)] + [attempt(skill, False, ref=level_ref, **kw) for _ in range(wrong)]


def test_no_answers_means_no_prediction_and_says_why():
    got = run([])
    assert got.total is None and got.rw is None and got.math is None
    assert got.confidence == "none"
    assert "answer" in got.note.lower()


def test_one_section_alone_gives_that_section_but_no_total():
    got = run(many(MATH, 20, 5))
    assert got.math is not None and got.rw is None and got.total is None
    assert "reading" in got.note.lower()


def test_scores_are_on_the_real_scale_and_round_to_tens():
    got = run(many(MATH, 30, 10) + many(RW, 30, 10))
    for est in (got.rw, got.math):
        assert 200 <= est.low <= est.mid <= est.high <= 800
        assert est.low % 10 == est.mid % 10 == est.high % 10 == 0
    assert 400 <= got.total.low <= got.total.mid <= got.total.high <= 1600
    assert got.total.mid == got.rw.mid + got.math.mid


def test_better_accuracy_predicts_a_higher_score():
    weak = run(many(MATH, 8, 22) + many(RW, 8, 22))
    mid = run(many(MATH, 18, 12) + many(RW, 18, 12))
    strong = run(many(MATH, 28, 2) + many(RW, 28, 2))
    assert weak.total.mid < mid.total.mid < strong.total.mid
    assert weak.total.mid < 1000 < strong.total.mid


def test_hard_questions_right_count_for_more_than_easy_ones():
    levels = {"e": "easy", "h": "hard"}
    on_easy = run(many(MATH, 24, 6, "e") + many(RW, 24, 6, "e"), levels)
    on_hard = run(many(MATH, 24, 6, "h") + many(RW, 24, 6, "h"), levels)
    assert on_hard.total.mid > on_easy.total.mid


def test_more_answers_narrow_the_range():
    few = run(many(MATH, 6, 2) + many(RW, 6, 2))
    lots = run(many(MATH, 60, 20) + many(RW, 60, 20))
    assert (lots.total.high - lots.total.low) < (few.total.high - few.total.low)
    assert few.confidence == "low" and lots.confidence in ("medium", "high")


def test_recent_answers_matter_more_than_old_ones():
    improving = many(MATH, 0, 20, days_ago=120) + many(MATH, 20, 0, days_ago=1) + many(RW, 15, 5)
    declining = many(MATH, 20, 0, days_ago=120) + many(MATH, 0, 20, days_ago=1) + many(RW, 15, 5)
    assert run(improving).math.mid > run(declining).math.mid


def test_an_untested_area_borrows_from_the_rest_of_its_section_not_zero():
    got = run(many("linear-functions", 25, 5) + many(RW, 20, 10))
    algebra = next(d for d in got.domains if d.id == "algebra")
    geometry = next(d for d in got.domains if d.id == "geometry-and-trigonometry")
    assert algebra.n == 30 and geometry.n == 0
    assert 0.3 < geometry.expected < 0.95


def test_levers_name_the_areas_with_the_most_points_to_gain():
    attempts = many("linear-functions", 28, 2) + many("circles", 3, 12) + many(RW, 20, 10)
    got = run(attempts)
    assert got.levers, "expected improvement areas"
    assert got.levers[0].id == "geometry-and-trigonometry" or got.levers[0].points >= got.levers[-1].points
    assert all(l.points > 0 for l in got.levers)
    assert [l.points for l in got.levers] == sorted((l.points for l in got.levers), reverse=True)


def test_unanswered_or_unknown_skills_are_ignored():
    stray = [attempt("not-a-skill", True)]
    assert run(stray).total is None
