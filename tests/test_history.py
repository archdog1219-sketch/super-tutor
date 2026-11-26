import json
from pathlib import Path

from supertutor.attempts import AttemptStore
from supertutor.history import commit_history, parse_history, resolve_skill_id

FIX = Path(__file__).parent / "fixtures"


def test_valid_json_parses_with_a_preview():
    result = parse_history((FIX / "history_valid.json").read_text())
    assert result.errors == []
    p = result.preview
    assert (p.total, p.tests, p.misses) == (3, 2, 1)
    assert "question_text" in p.missing_fields  # only 1 of 3 attempts has it
    assert result.history.source == "practice_test"


def test_fenced_text_with_prose_and_smart_quotes_still_parses():
    result = parse_history((FIX / "history_fenced.txt").read_text())
    assert result.errors == []
    assert result.preview.total == 3


def test_item_missing_correct_is_reported_by_index():
    data = json.loads((FIX / "history_valid.json").read_text())
    del data["attempts"][1]["correct"]
    result = parse_history(json.dumps(data))
    assert result.history is None and result.preview is None
    assert any(e.startswith("attempts[1]") and "correct" in e for e in result.errors)


def test_truncated_json_is_an_error_not_a_crash():
    text = (FIX / "history_valid.json").read_text()[:200]
    result = parse_history(text)
    assert result.history is None and result.errors


def test_wrong_schema_version_is_rejected():
    data = json.loads((FIX / "history_valid.json").read_text())
    data["schema"] = "sat-history/v9"
    assert parse_history(json.dumps(data)).history is None


def test_resolve_skill_id_matches_names_loosely():
    assert resolve_skill_id("Algebra", "linear equations in one variable") == "linear-equations-in-one-variable"
    assert resolve_skill_id(None, "Words in Context") == "words-in-context"
    assert resolve_skill_id("Algebra", "Linear Functions.") == "linear-functions"
    assert resolve_skill_id("Algebra", "nonsense") is None
    assert resolve_skill_id("Algebra", None) is None


def test_commit_is_idempotent_and_keeps_unmapped_skills(tmp_path):
    data = json.loads((FIX / "history_valid.json").read_text())
    data["attempts"][2]["skill"] = "Mystery Skill"
    result = parse_history(json.dumps(data))
    assert result.preview.unmapped_skills == 1
    store = AttemptStore(tmp_path / "sat.db")
    assert commit_history(result.history, store) == 3
    assert commit_history(result.history, store) == 0
    assert {a.skill_id for a in store.all()} == {"linear-functions", "circles", "unmapped"}


def _batch(source_date, attempts):
    return json.dumps({"schema": "sat-history/v1", "source": "practice_test", "exported_at": source_date, "attempts": attempts})


def _item(n, **extra):
    base = {"test_or_set": "T1", "section": "math", "domain": "Algebra", "skill": "Linear functions",
            "question_text": f"Question {n}", "correct": bool(n % 2), "student_answer": "A", "correct_answer": "A"}
    base.update(extra)
    return base


def test_two_batches_pasted_together_are_merged():
    text = _batch("2026-11-20", [_item(1), _item(2)]) + "\n\nCONTINUE\n\nHere is the next batch:\n" + _batch("2026-11-20", [_item(3)])
    result = parse_history(text)
    assert result.errors == [] and result.preview.total == 3


def test_a_bad_item_in_the_second_batch_names_the_batch():
    bad = _item(3)
    del bad["correct"]
    result = parse_history(_batch("2026-11-20", [_item(1)]) + "\n" + _batch("2026-11-20", [bad]))
    assert result.history is None
    assert any(e.startswith("batch 2: attempts[0]") for e in result.errors)


def test_a_second_batch_that_was_cut_off_is_reported_not_dropped():
    cut = _batch("2026-11-20", [_item(3)])[:-15]
    result = parse_history(_batch("2026-11-20", [_item(1)]) + "\n" + cut)
    assert result.history is None and any("cut off" in e for e in result.errors)


def test_reimporting_undated_attempts_on_a_later_day_adds_nothing(tmp_path):
    undated = [_item(1, date=None), _item(2, date=None)]
    store = AttemptStore(tmp_path / "sat.db")
    first = parse_history(_batch("2026-11-01", undated)).history
    later = parse_history(_batch("2026-11-20", undated)).history
    assert commit_history(first, store) == 2
    assert commit_history(later, store) == 0


def test_practice_test_finer_skill_names_map_to_college_board_skills():
    assert resolve_skill_id("Advanced Math", "Graphing Nonlinear Relationships") == "nonlinear-functions"
    assert resolve_skill_id("Advanced Math", "Systems of Linear and Nonlinear Equations") == (
        "nonlinear-equations-in-one-variable-and-systems-of-equations-in-two-variables"
    )
    assert resolve_skill_id("Algebra", "Systems of Linear Equations") == (
        "systems-of-two-linear-equations-in-two-variables"
    )
    assert resolve_skill_id("Algebra", "Modeling and Graphing Linear Relationships") == (
        "linear-equations-in-two-variables"
    )


def test_unanswered_rows_with_null_correct_are_skipped_not_fatal():
    text = (
        '{"schema":"sat-history/v1","source":"practice_test","attempts":['
        '{"test_or_set":"T","skill":"Transitions","correct":true},'
        '{"test_or_set":"T","skill":"Transitions","correct":null}]}'
    )
    result = parse_history(text)
    assert result.errors == []
    assert (result.preview.total, result.preview.skipped) == (1, 1)


def test_duplicate_rows_are_not_collapsed_and_reimport_is_stable(tmp_path):
    row = '{"test_or_set":"T","date":"2026-01-01","skill":"Transitions","student_answer":"A","correct":true}'
    text = '{"schema":"sat-history/v1","source":"practice_test","attempts":[%s,%s]}' % (row, row)
    store = AttemptStore(tmp_path / "a.db")
    first = parse_history(text).history
    assert commit_history(first, store) == 2
    assert commit_history(parse_history(text).history, store) == 0
