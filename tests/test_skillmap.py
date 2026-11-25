from supertutor.attempts import Attempt
from supertutor.pack import SAT_PACK
from supertutor.skillmap import compute_skill_map, weakest

NOW = 100 * 86400.0
DAY = 86400.0


def att(skill, correct, age_days=0.0, i=0):
    return Attempt(skill_id=skill, correct=correct, occurred_at=NOW - age_days * DAY, source="t", question_ref=str(i))


def test_unseen_skill_is_uncertain():
    state = compute_skill_map([], SAT_PACK, NOW)["circles"]
    assert state.n == 0 and state.accuracy == 0.5 and state.confidence == 0.0


def test_every_pack_skill_is_present():
    assert set(compute_skill_map([], SAT_PACK, NOW)) == {s.id for s in SAT_PACK.skills()}


def test_many_recent_correct_answers_give_high_accuracy_and_confidence():
    state = compute_skill_map([att("circles", True, i=i) for i in range(10)], SAT_PACK, NOW)["circles"]
    assert state.accuracy > 0.9 and state.confidence > 0.6 and state.n == 10


def test_old_miss_weighs_less_than_a_recent_miss():
    base = [att("circles", True, i=i) for i in range(4)]
    recent = compute_skill_map(base + [att("circles", False, 0, 99)], SAT_PACK, NOW)["circles"]
    old = compute_skill_map(base + [att("circles", False, 90, 99)], SAT_PACK, NOW)["circles"]
    assert old.accuracy > recent.accuracy


def test_weakest_orders_by_accuracy_then_confidence_and_skips_unseen():
    attempts = (
        [att("circles", False, i=i) for i in range(6)]
        + [att("percentages", False, i=i) for i in range(2)]
        + [att("transitions", True, i=i) for i in range(6)]
    )
    smap = compute_skill_map(attempts, SAT_PACK, NOW)
    assert weakest(smap, 3) == ["circles", "percentages", "transitions"]
    assert weakest(smap, 2) == ["circles", "percentages"]
