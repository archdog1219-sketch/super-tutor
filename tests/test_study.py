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


def answer(store, right, level="medium", skill="circles"):
    return store.record_practice(skill, right, level)


def test_a_new_plan_starts_on_a_problem_not_a_lesson(store):
    cur = store.current()
    assert cur.skill_id == "circles" and cur.stage == "practice" and cur.position == 0 and cur.lessons == 0
    assert cur.level == "medium"                       # a weak skill starts in the middle
    assert store.progress() == (0, len(ALL))


def test_a_strong_skill_starts_on_hard_questions(tmp_path):
    s = StudyStore(tmp_path / "s.db")
    s.save_plan(order_skills(SAT_PACK, skill_map(percentages=(0.95, 20)), BANK, ai={"order": [{"skill_id": "percentages"}]}), summary="p", ai=True)
    assert s.current().skill_id == "percentages" and s.current().level == "hard"


def test_only_the_current_unit_can_be_worked(store):
    with pytest.raises(study.NotAllowed):
        store.record_practice("percentages", True, "medium")


def test_the_difficulty_steps_up_after_two_right_and_down_after_a_miss(store):
    assert answer(store, True, "medium").level == "medium"      # one right: hold
    assert answer(store, True, "medium").level == "hard"        # two in a row: up
    assert answer(store, False, "hard").level == "medium"       # a miss: down
    assert answer(store, False, "medium").stage == "learn"      # a second miss in a row: struggling


def test_two_misses_in_a_row_bring_a_lesson_and_the_lesson_is_followed_by_an_easier_problem(store):
    answer(store, True)
    assert answer(store, False).stage == "practice"
    unit = answer(store, False)
    assert unit.stage == "learn"
    with pytest.raises(study.NotAllowed):
        answer(store, True)                                    # no more problems until the lesson is read
    after = store.finish_lesson("circles")
    assert after.stage == "practice" and after.lessons == 1 and after.recent == () and after.level == "easy"


def test_three_misses_in_the_last_five_also_bring_a_lesson(store):
    for right in (False, True, False, True):
        assert answer(store, right).stage == "practice"
    assert answer(store, False).stage == "learn"


def test_a_student_who_is_doing_well_never_gets_a_lesson(store):
    for right in (True, True, False, True, True):
        assert answer(store, right).stage != "learn"


def test_four_of_the_last_five_right_with_enough_non_easy_questions_finishes_the_unit(store):
    for lvl in ("medium", "medium", "hard", "hard"):
        assert answer(store, True, lvl).stage == "practice"     # fewer than five answers: not yet
    unit = answer(store, True, "hard")
    assert unit.stage == "done" and store.current().skill_id != "circles" and store.progress()[0] == 1


def test_easy_questions_alone_do_not_finish_a_unit(store):
    for _ in range(5):
        unit = answer(store, True, "easy")
    assert unit.stage == "practice"


def test_a_second_lesson_needs_four_answers_after_the_first_and_there_are_at_most_two(store):
    for _ in range(2):
        answer(store, False)
    store.finish_lesson("circles")
    answer(store, False); assert answer(store, False).stage == "practice"     # too soon after the lesson
    for _ in range(2):
        unit = answer(store, False)
    assert unit.stage == "learn"
    store.finish_lesson("circles")
    for _ in range(5):
        unit = answer(store, False)
    assert unit.stage == "practice" and unit.lessons == 2 and unit.stuck      # out of lessons: stuck


def test_stuck_units_may_be_set_aside_but_nothing_else_may(store):
    with pytest.raises(study.NotAllowed):
        store.defer("circles")
    for _ in range(16):
        if store.current().stage == "learn":
            store.finish_lesson("circles")
        answer(store, False)
    assert store.current().stuck
    moved = store.defer("circles")
    assert moved.position == len(ALL) - 1 and moved.defers == 1 and moved.stage == "practice" and moved.practice_n == 0 and not moved.stuck
    assert store.current().skill_id != "circles" and [u.skill_id for u in store.units()][-1] == "circles"


def test_a_rebuilt_plan_keeps_finished_units_finished(store):
    for lvl in ("medium", "medium", "hard", "hard", "hard"):
        answer(store, True, lvl)
    store.save_plan(order_skills(SAT_PACK, skill_map(), BANK, ai=None), summary="new", ai=False)
    assert next(u for u in store.units() if u.skill_id == "circles").stage == "done"
    assert store.summary() == "new"


def test_no_plan_means_no_current_unit(tmp_path):
    empty = StudyStore(tmp_path / "e.db")
    assert empty.has_plan() is False and empty.current() is None and empty.progress() == (0, 0)


def test_plans_from_the_lesson_first_version_open_on_problems(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE study_units (skill_id TEXT PRIMARY KEY, position INTEGER NOT NULL, reason TEXT NOT NULL,
        stage TEXT NOT NULL, fast_track INTEGER NOT NULL DEFAULT 0, practice_n INTEGER NOT NULL DEFAULT 0,
        practice_right INTEGER NOT NULL DEFAULT 0, recent TEXT NOT NULL DEFAULT '', check_fails INTEGER NOT NULL DEFAULT 0,
        best_check INTEGER, defers INTEGER NOT NULL DEFAULT 0)""")
    conn.execute("INSERT INTO study_units VALUES ('circles',0,'r','learn',0,0,0,'',0,NULL,0)")
    conn.execute("INSERT INTO study_units VALUES ('percentages',1,'r','check',0,6,6,'111111',0,NULL,0)")
    conn.commit(); conn.close()
    s = StudyStore(path)
    assert [u.stage for u in s.units()] == ["practice", "practice"]


# ---- what the student tells the tutor ------------------------------------------------

def test_the_words_alone_are_enough_to_pick_difficulty_section_and_a_short_plan():
    got = study.merge_prefs(study.Prefs(), study.keyword_tips("I have a test soon, so only give me Hard rated problems"))
    assert got.levels == ("hard",) and got.max_units == 6 and got.section is None
    assert study.merge_prefs(study.Prefs(), study.keyword_tips("just math please")).section == "math"
    assert study.merge_prefs(study.Prefs(), study.keyword_tips("reading and writing only")).section == "rw"
    assert study.merge_prefs(got, study.keyword_tips("start over")).empty


def test_new_tips_add_to_earlier_ones_instead_of_replacing_them():
    first = study.merge_prefs(study.Prefs(), study.keyword_tips("only hard questions"))
    both = study.merge_prefs(first, study.keyword_tips("and just math"))
    assert both.levels == ("hard",) and both.section == "math"


def test_read_tips_uses_the_model_when_it_answers_and_the_words_when_it_does_not():
    reply = json.dumps({"reply": "Hard only, six skills.", "difficulty": ["hard"], "section": None, "areas": [], "max_units": 6, "reset": False})
    prefs, said = asyncio.run(study.read_tips("test soon, hard only", SAT_PACK, study.Prefs(), llm=FakeLLM(reply)))
    assert prefs.levels == ("hard",) and prefs.max_units == 6 and said == "Hard only, six skills."
    prefs, said = asyncio.run(study.read_tips("test soon, hard only", SAT_PACK, study.Prefs(), llm=FakeLLM(exc=LlmUnavailable("network", "offline"))))
    assert prefs.levels == ("hard",) and "hard questions only" in said
    prefs, _ = asyncio.run(study.read_tips("hello", SAT_PACK, study.Prefs(), llm=FakeLLM("not json")))
    assert prefs.empty


def test_apply_prefs_filters_by_section_and_cuts_the_plan_short():
    units = order_skills(SAT_PACK, skill_map(), BANK, ai=None)
    math = study.apply_prefs(units, SAT_PACK, study.Prefs(section="math"))
    assert math and all(SAT_PACK.skill(u.skill_id) and u.skill_id in {s.id for d in SAT_PACK.domains if d.section == "math" for s in d.skills} for u in math)
    assert len(study.apply_prefs(units, SAT_PACK, study.Prefs(max_units=4))) == 4


def test_with_hard_only_every_chosen_difficulty_is_hard_and_hard_alone_can_finish_a_unit(store):
    store.set_prefs(study.Prefs(levels=("hard",)))
    assert answer(store, True, "hard").level == "hard"
    assert answer(store, False, "hard").level == "hard"          # a miss cannot step down to a level they excluded
    for _ in range(3):
        unit = answer(store, True, "hard")
    assert unit.stage == "done"


def test_easy_only_students_can_still_finish_units(store):
    store.set_prefs(study.Prefs(levels=("easy",)))
    for _ in range(5):
        unit = answer(store, True, "easy")
    assert unit.stage == "done"


def test_score_log_only_adds_a_row_when_the_evidence_changed(store):
    store.log_score(1200, 600, 600, n_used=50)
    store.log_score(1200, 600, 600, n_used=50)
    store.log_score(1250, 620, 630, n_used=60)
    assert [row["total"] for row in store.score_history()] == [1200, 1250]


def test_asking_for_math_after_a_reading_area_replaces_it_instead_of_matching_nothing():
    reading_area = study.merge_prefs(study.Prefs(), {"areas": ["craft-and-structure"], "difficulty": ["hard"]})
    assert reading_area.areas == ("craft-and-structure",) and reading_area.levels == ("hard",)
    math = study.merge_prefs(reading_area, {"section": "math"})
    assert math.section == "math" and math.areas == () and math.levels == ("hard",)   # difficulty is kept: they did not change it
    both = study.merge_prefs(study.Prefs(section="math", areas=("algebra",)), {"section": "math"})
    assert both.areas == ("algebra",)   # an earlier area that fits the new section stays
    swapped = study.merge_prefs(study.Prefs(section="math"), {"areas": ["standard-english-conventions"]})
    assert swapped.section is None and swapped.areas == ("standard-english-conventions",)


def test_area_names_the_tutor_made_up_are_ignored_and_a_difficulty_only_change_keeps_the_rest():
    assert study.merge_prefs(study.Prefs(), {"areas": ["math", "everything"]}).areas == ()
    keep = study.merge_prefs(study.Prefs(section="rw", areas=("transitions",)), {"difficulty": ["easy"]})
    assert keep.section == "rw" and keep.levels == ("easy",) and keep.areas == ()   # "transitions" is a skill, not an area, so it never applied


# ---- "a math plan, hard geometry, the questions that take me longest" ----------------------------------------------

def _units(pack):
    return [study.PlanUnit(sk.id, "r", False) for d in pack.domains for sk in d.skills]


def test_a_request_can_combine_a_section_an_area_hard_questions_and_the_ones_that_take_longest():
    from supertutor.pack import SAT_PACK

    prefs = study.merge_prefs(study.Prefs(areas=("craft-and-structure",)), {"section": "math", "areas": ["geometry-and-trigonometry"], "difficulty": ["hard"], "slow_first": True})
    assert prefs.section == "math" and prefs.areas == ("geometry-and-trigonometry",) and prefs.levels == ("hard",) and prefs.slow_first
    seconds = {"area-and-volume": 137.0, "right-triangles-and-trigonometry": 209.0, "circles": 80.0}
    plan = study.apply_prefs(_units(SAT_PACK), SAT_PACK, prefs, seconds)
    assert [u.skill_id for u in plan] == ["right-triangles-and-trigonometry", "area-and-volume", "circles", "lines-angles-and-triangles"]
    assert "longest first" in prefs.describe() and "hard" in prefs.describe()


def test_only_the_time_consuming_kinds_means_those_slower_than_the_test_allows():
    from supertutor.pack import SAT_PACK

    prefs = study.Prefs(section="math", slow_only=True)
    seconds = {"area-and-volume": 137.0, "circles": 80.0, "percentages": 200.0}   # the test allows about 95 s in math
    assert [u.skill_id for u in study.apply_prefs(_units(SAT_PACK), SAT_PACK, prefs, seconds)] == ["percentages", "area-and-volume"]
    # with no timing data yet nothing is called slow, so the plan is not emptied
    assert len(study.apply_prefs(_units(SAT_PACK), SAT_PACK, prefs, {})) == 19


def test_named_kinds_of_question_narrow_the_plan_and_made_up_ids_are_ignored():
    from supertutor.pack import SAT_PACK

    prefs = study.merge_prefs(study.Prefs(), {"skills": ["circles", "not-a-skill", "area-and-volume"]})
    assert prefs.skills == ("circles", "area-and-volume") and prefs.section == "math" and prefs.areas == ("geometry-and-trigonometry",)
    assert {u.skill_id for u in study.apply_prefs(_units(SAT_PACK), SAT_PACK, prefs)} == {"circles", "area-and-volume"}
    assert study.merge_prefs(study.Prefs(), {"skills": ["nope"]}).skills == ()


def test_the_fallback_reads_geometry_and_time_consuming_from_the_words():
    got = study.keyword_tips("make a study plan for math with focus on hard geometry and questions that are time consuming")
    assert got["section"] == "math" and got["areas"] == ["geometry-and-trigonometry"] and got["difficulty"] == ["hard"] and got["slow_first"] is True
