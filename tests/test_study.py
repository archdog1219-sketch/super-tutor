"""The study plan engine: how a plan is ordered, and the rigid learn -> practice -> check -> done rules."""

from __future__ import annotations

import asyncio
import json

import pytest

from supertutor.llm import Completion, LlmUnavailable
from supertutor.pack import SAT_PACK
from supertutor.skillmap import SkillState
from supertutor import study
from supertutor.study import StudyStore, build_plan, order_skills

ALL = [s.id for s in SAT_PACK.skills()]


def state(skill, accuracy, n, confidence=0.8):
    return SkillState(skill_id=skill, accuracy=accuracy, confidence=confidence, n=n)


def skill_map(**overrides):
    base = {sid: state(sid, 0.5, 0, 0.0) for sid in ALL}
    for sid, (acc, n) in overrides.items():
        base[sid.replace("_", "-")] = state(sid.replace("_", "-"), acc, n)
    return base


BANK = {sid: 10 for sid in ALL}


# ---- ordering ---------------------------------------------------------------

def test_without_a_model_the_weakest_skills_come_first_and_every_skill_is_planned():
    sm = skill_map(circles=(0.2, 12), percentages=(0.95, 20), linear_functions=(0.5, 12))
    units = order_skills(SAT_PACK, sm, BANK, ai=None)
    ids = [u.skill_id for u in units]
    assert sorted(ids) == sorted(ALL)                       # nothing dropped, nothing doubled
    assert ids.index("circles") < ids.index("linear-functions") < ids.index("percentages")
    assert all(u.reason for u in units)


def test_a_skill_with_no_questions_in_the_bank_is_left_out():
    bank = {**BANK, "circles": 0}
    ids = [u.skill_id for u in order_skills(SAT_PACK, skill_map(), bank, ai=None)]
    assert "circles" not in ids and len(ids) == len(ALL) - 1


def test_strong_skills_are_fast_tracked_straight_to_a_check():
    sm = skill_map(percentages=(0.95, 20), circles=(0.3, 20), inferences=(0.9, 4))
    by_id = {u.skill_id: u for u in order_skills(SAT_PACK, sm, BANK, ai=None)}
    assert by_id["percentages"].fast_track is True          # strong and well evidenced
    assert by_id["circles"].fast_track is False
    assert by_id["inferences"].fast_track is False          # strong, but only four answers: not enough to trust


def test_model_order_and_reasons_are_used_when_valid_and_gaps_are_filled_in():
    ai = {"summary": "Start with geometry.", "order": [
        {"skill_id": "circles", "reason": "Your weakest area."},
        {"skill_id": "percentages", "reason": "Quick win."},
        {"skill_id": "made-up", "reason": "ignore me"},
        {"skill_id": "circles", "reason": "duplicate"},
    ]}
    units = order_skills(SAT_PACK, skill_map(), BANK, ai=ai)
    ids = [u.skill_id for u in units]
    assert ids[:2] == ["circles", "percentages"]
    assert sorted(ids) == sorted(ALL)
    assert units[0].reason == "Your weakest area."


# ---- building through the model ----------------------------------------------

class FakeLLM:
    def __init__(self, reply=None, exc=None):
        self.reply, self.exc, self.calls = reply, exc, []

    async def __call__(self, task, system, messages, **kw):
        self.calls.append((task, kw))
        if self.exc:
            raise self.exc
        return Completion(text=self.reply, model="opus", input_tokens=1, output_tokens=1)


def build(llm, sm=None):
    return asyncio.run(build_plan(SAT_PACK, sm or skill_map(circles=(0.2, 12)), BANK, llm=llm, confirmed=True))


def test_build_plan_uses_the_models_json():
    reply = json.dumps({"summary": "Here is your plan.", "order": [{"skill_id": "circles", "reason": "Start here."}]})
    plan = build(FakeLLM(reply))
    assert plan.ai is True and plan.summary == "Here is your plan." and plan.units[0].skill_id == "circles"


def test_build_plan_falls_back_to_a_code_made_plan_when_the_model_is_down_or_rambles():
    plan = build(FakeLLM(exc=LlmUnavailable("network", "offline")))
    assert plan.ai is False and plan.units and plan.summary
    plan = build(FakeLLM("sorry, I cannot do JSON"))
    assert plan.ai is False and len(plan.units) == len(ALL)


def test_a_deep_confirmation_error_is_not_swallowed():
    from supertutor.llm import DeepNotConfirmed

    with pytest.raises(DeepNotConfirmed):
        build(FakeLLM(exc=DeepNotConfirmed("plan")))


# ---- the store and its rules ---------------------------------------------------

@pytest.fixture
def store(tmp_path):
    s = StudyStore(tmp_path / "s.db")
    units = order_skills(SAT_PACK, skill_map(circles=(0.2, 12), percentages=(0.95, 20)), BANK, ai=None)
    s.save_plan(units, summary="plan", ai=False)
    return s


def current(store):
    return store.current()


def test_a_new_plan_starts_on_its_first_unit_at_the_lesson(store):
    cur = current(store)
    assert cur.skill_id == "circles" and cur.stage == "learn" and cur.position == 0
    assert store.progress() == (0, len(ALL))


def test_only_the_current_unit_can_be_worked_and_the_lesson_comes_first(store):
    with pytest.raises(study.NotAllowed):
        store.record_practice("percentages", True)          # not the current unit
    with pytest.raises(study.NotAllowed):
        store.record_practice("circles", True)               # still at the lesson
    store.finish_lesson("circles")
    assert current(store).stage == "practice"
    with pytest.raises(study.NotAllowed):
        store.finish_lesson("circles")                       # already past the lesson


def ready(store, right=6):
    store.finish_lesson("circles")
    for _ in range(right):
        unit = store.record_practice("circles", True)
    return unit


def test_six_questions_with_three_of_the_last_five_right_unlocks_the_check(store):
    store.finish_lesson("circles")
    for _ in range(5):
        assert store.record_practice("circles", True).stage == "practice"
    assert store.record_practice("circles", True).stage == "check"


def test_struggling_in_practice_does_not_unlock_the_check_early_but_the_cap_does(store):
    store.finish_lesson("circles")
    for i in range(11):
        assert store.record_practice("circles", False).stage == "practice"
    unit = store.record_practice("circles", False)
    assert unit.practice_n == 12 and unit.stage == "check"   # never trapped in practice forever


def test_passing_the_check_finishes_the_unit_and_moves_to_the_next(store):
    ready(store)
    unit = store.record_check("circles", correct=4, n=5, passed=True)
    assert unit.stage == "done" and unit.best_check == 4
    assert current(store).skill_id != "circles"
    assert store.progress()[0] == 1


def test_failing_the_check_sends_the_student_back_to_practice_with_a_clean_count(store):
    ready(store)
    unit = store.record_check("circles", correct=2, n=5, passed=False)
    assert (unit.stage, unit.check_fails, unit.practice_n) == ("practice", 1, 0)
    assert unit.stuck is False


def test_failing_a_fast_track_check_means_the_lesson_after_all(store):
    first = {"order": [{"skill_id": "percentages", "reason": "Quick check."}]}
    store.save_plan(order_skills(SAT_PACK, skill_map(percentages=(0.95, 20)), BANK, ai=first), summary="p", ai=True)
    unit = store.current()
    assert unit.skill_id == "percentages" and unit.fast_track and unit.stage == "check"
    failed = store.record_check("percentages", correct=2, n=5, passed=False)
    assert failed.stage == "learn" and failed.fast_track is False


def test_two_failed_checks_mean_stuck_and_only_then_may_the_unit_be_set_aside(store):
    ready(store)
    with pytest.raises(study.NotAllowed):
        store.defer("circles")                               # not stuck: no skipping
    store.record_check("circles", correct=2, n=5, passed=False)
    for _ in range(6):
        store.record_practice("circles", True)
    unit = store.record_check("circles", correct=1, n=5, passed=False)
    assert unit.stuck is True
    moved = store.defer("circles")
    assert moved.position == len(ALL) - 1 and moved.defers == 1
    assert moved.stage == "practice" and moved.check_fails == 0 and moved.stuck is False
    assert current(store).skill_id != "circles"
    assert [u.skill_id for u in store.units()][-1] == "circles"


def test_a_rebuilt_plan_keeps_finished_units_finished(store):
    ready(store)
    store.record_check("circles", correct=5, n=5, passed=True)
    units = order_skills(SAT_PACK, skill_map(), BANK, ai=None)
    store.save_plan(units, summary="new", ai=False)
    assert next(u for u in store.units() if u.skill_id == "circles").stage == "done"
    assert store.summary() == "new"


def test_no_plan_means_no_current_unit(tmp_path):
    empty = StudyStore(tmp_path / "e.db")
    assert empty.has_plan() is False and empty.current() is None and empty.progress() == (0, 0)


def test_checks_are_remembered(store):
    ready(store)
    store.record_check("circles", correct=3, n=5, passed=False)
    assert [(c["correct"], c["n"], c["passed"]) for c in store.checks("circles")] == [(3, 5, False)]


def test_score_log_only_adds_a_row_when_the_evidence_changed(store):
    store.log_score(1200, 600, 600, n_used=50)
    store.log_score(1200, 600, 600, n_used=50)
    store.log_score(1250, 620, 630, n_used=60)
    assert [row["total"] for row in store.score_history()] == [1200, 1250]
