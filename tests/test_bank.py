import pytest

from supertutor.bank import BankQuestion, BankStore, Choice
from supertutor.pack import SAT_PACK


def q(qid="q1", skill="linear-functions", kind="mcq", key="A", choices=True):
    return BankQuestion(
        id=qid, skill_id=skill, kind=kind, stem_latex="Solve $x+1=2$.", key=key, source="test",
        choices=[Choice(label=c, text_latex=c) for c in "ABCD"] if choices else None,
    )


@pytest.fixture
def store(tmp_path):
    return BankStore(tmp_path / "sat.db", SAT_PACK)


def test_add_many_inserts_and_is_idempotent(store):
    assert store.add_many([q("a"), q("b")]) == 2
    assert store.add_many([q("a")]) == 0
    assert store.get("a").stem_latex == "Solve $x+1=2$."


@pytest.mark.parametrize(
    "bad",
    [q(key=""), q(skill="not-a-skill"), q(choices=False)],
    ids=["no-key", "unknown-skill", "mcq-without-choices"],
)
def test_add_many_rejects_unusable_questions(store, bad):
    with pytest.raises(ValueError):
        store.add_many([bad])
    assert store.counts_by_skill() == {}


def test_pick_respects_exclude_and_n(store):
    store.add_many([q("a"), q("b"), q("c")])
    picked = store.pick(["linear-functions"], exclude={"a"}, n=1)
    assert len(picked) == 1 and picked[0].id in {"b", "c"}


def test_counts_by_skill(store):
    store.add_many([q("a"), q("b", skill="circles")])
    assert store.counts_by_skill() == {"linear-functions": 1, "circles": 1}


def test_the_database_lives_in_the_data_folder(tmp_path):
    from supertutor import paths
    from supertutor.db import sat_db_path

    assert sat_db_path().name == "super-tutor.db" and sat_db_path().parent == paths.data_dir()
    assert str(sat_db_path()).startswith(str(tmp_path))
