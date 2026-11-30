import sqlite3

import pytest

from supertutor.resume import ResumeStore


def test_a_saved_question_comes_back_with_everything_done_on_it(tmp_path):
    r = ResumeStore(tmp_path / "t.db")
    assert r.get("practice") is None
    r.save("practice", "q7", {"answer": "B", "eliminated": ["A"], "elapsed": 41})
    # a fresh store on the same file stands in for the app being reopened after a crash
    again = ResumeStore(tmp_path / "t.db")
    assert again.get("practice") == ("q7", {"answer": "B", "eliminated": ["A"], "elapsed": 41})


def test_each_screen_keeps_its_own_place_and_a_newer_save_replaces_an_older_one(tmp_path):
    r = ResumeStore(tmp_path / "t.db")
    r.save("practice", "q1", {})
    r.save("study:circles", "q2", {})
    r.save("practice", "q3", {"elapsed": 5})
    assert r.get("practice") == ("q3", {"elapsed": 5}) and r.get("study:circles")[0] == "q2"
    r.clear("practice")
    assert r.get("practice") is None and r.get("study:circles") is not None


def test_a_corrupt_row_is_treated_as_nothing_saved_and_oversized_state_is_refused(tmp_path):
    r = ResumeStore(tmp_path / "t.db")
    with sqlite3.connect(tmp_path / "t.db") as c:
        c.execute("INSERT INTO resume VALUES ('x','q','{not json',0)")
    assert r.get("x") is None
    with pytest.raises(ValueError):
        r.save("x", "q", {"blob": "y" * 50_000})
