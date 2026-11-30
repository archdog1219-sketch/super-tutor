from supertutor.flags import FlagStore


def test_flagging_is_idempotent_and_listed_newest_first(tmp_path):
    f = FlagStore(tmp_path / "t.db")
    f.set("a", True)
    f.set("a", True)
    f.set("b", True)
    assert f.ids() == ["b", "a"] and f.is_flagged("a")
    f.set("a", False)
    f.set("zzz", False)
    assert f.ids() == ["b"] and not f.is_flagged("a")
