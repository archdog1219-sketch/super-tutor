from supertutor.pace import TIPS, par_seconds, question_timing
from supertutor.pack import SAT_PACK


def test_every_kind_of_question_has_its_own_varied_tips():
    ids = {s.id for s in SAT_PACK.skills()}
    assert ids <= set(TIPS), ids - set(TIPS)
    for sid, tips in TIPS.items():
        assert len(tips) >= 3 and len(set(tips)) == len(tips), sid
    all_tips = [t for v in TIPS.values() for t in v]
    assert len(set(all_tips)) == len(all_tips), "no tip is reused for another kind of question"


def test_par_scales_with_difficulty_and_section():
    assert par_seconds("math", "easy") < par_seconds("math", "medium") < par_seconds("math", "hard")
    assert 95 <= par_seconds("math", "medium") <= 96 and 70 <= par_seconds("rw", "medium") <= 72


def kw(**over):
    base = dict(seconds=50, section="math", difficulty="medium", skill_id="percentages", correct=True)
    return {**base, **over}


def test_on_time_gets_a_note_and_no_tip():
    t = question_timing(**kw(seconds=70))
    assert t["verdict"] == "on_time" and t["tip"] is None and "On time" in t["message"]


def test_too_long_names_the_overrun_and_gives_a_tip_for_this_kind_of_question():
    t = question_timing(**kw(seconds=125))
    assert t["verdict"] == "over" and "Too long" in t["message"] and t["tip"] in TIPS["percentages"]
    assert question_timing(**kw(seconds=160))["verdict"] == "way_over"


def test_tips_rotate_with_repeated_slowness_instead_of_repeating():
    seen = {question_timing(**kw(seconds=125, prior_slow_on_skill=i))["tip"] for i in range(3)}
    assert seen == set(TIPS["percentages"])


def test_a_fast_wrong_answer_is_called_rushing_and_no_time_means_no_note():
    t = question_timing(**kw(seconds=10, correct=False))
    assert t["verdict"] == "rushed" and t["tip"]
    assert question_timing(**kw(seconds=None)) is None and question_timing(**kw(seconds=0)) is None


def test_an_unknown_skill_still_gets_a_general_tip():
    assert question_timing(**kw(seconds=200, skill_id="nope"))["tip"]
