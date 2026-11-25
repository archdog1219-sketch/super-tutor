import pytest

from supertutor.attempts import Attempt, AttemptStore
from supertutor.mistakes import REASONS, MistakeStore
from supertutor.pack import SAT_PACK


@pytest.fixture
def stores(tmp_path):
    db = tmp_path / "sat.db"
    return AttemptStore(db), MistakeStore(db, SAT_PACK)


def miss(store, skill, ref):
    a = Attempt(skill_id=skill, correct=False, occurred_at=1.0, source="practice", question_ref=ref)
    store.add_many([a])
    return a.dedupe_key


def test_reasons_are_a_closed_set():
    assert set(REASONS) == {"misread", "careless", "concept", "time", "guess"}


def test_tag_then_retag_keeps_one_reason_per_attempt(stores):
    attempts, mistakes = stores
    key = miss(attempts, "linear-functions", "q1")
    mistakes.tag(key, "misread")
    mistakes.tag(key, "concept")
    assert mistakes.summary()["by_reason"] == {"concept": 1}


def test_unknown_reason_and_unknown_attempt_are_rejected(stores):
    attempts, mistakes = stores
    key = miss(attempts, "linear-functions", "q1")
    with pytest.raises(ValueError):
        mistakes.tag(key, "bored")
    with pytest.raises(KeyError):
        mistakes.tag("nope", "misread")


def test_summary_groups_by_reason_and_by_domain_and_counts_untagged_misses(stores):
    attempts, mistakes = stores
    a = miss(attempts, "linear-functions", "q1")          # Algebra
    b = miss(attempts, "nonlinear-functions", "q2")       # Advanced Math
    miss(attempts, "circles", "q3")                       # Geometry, never tagged
    mistakes.tag(a, "careless")
    mistakes.tag(b, "careless")
    s = mistakes.summary()
    assert s["by_reason"] == {"careless": 2}
    assert s["by_domain"] == {"Algebra": {"careless": 1}, "Advanced Math": {"careless": 1}}
    assert s["untagged"] == 1
