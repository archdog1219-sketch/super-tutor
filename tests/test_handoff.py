import re

import pytest

from supertutor.handoff import build_fix_prompt, build_handoff_prompt
from supertutor.history import parse_history

SOURCES = ["practice_test", "prep_course", "other"]


@pytest.mark.parametrize("source", SOURCES)
def test_prompt_pins_schema_nulls_and_batching(source):
    prompt = build_handoff_prompt(source)
    assert "sat-history/v1" in prompt
    assert "null" in prompt and "do not guess" in prompt.lower()
    assert "CONTINUE" in prompt


def test_each_prompt_says_where_the_results_come_from():
    assert "score report" in build_handoff_prompt("practice_test")
    assert "prep course" in build_handoff_prompt("prep_course")
    assert "spreadsheet" in build_handoff_prompt("other")


@pytest.mark.parametrize("source", SOURCES)
def test_no_prompt_names_a_particular_school_or_student(source):
    prompt = build_handoff_prompt(source)
    assert "Compass" not in prompt and not re.search(r"/student/\d+", prompt)


@pytest.mark.parametrize("source", SOURCES)
def test_the_embedded_example_is_valid_history(source):
    prompt = build_handoff_prompt(source)
    block = re.search(r"```json\n(.*?)\n```", prompt, re.S).group(1)
    result = parse_history(block)
    assert result.errors == [] and result.preview.total >= 1


def test_fix_prompt_lists_errors_and_asks_for_json_only():
    prompt = build_fix_prompt(["attempts[4]: missing correct"])
    assert "attempts[4]: missing correct" in prompt
    assert "only the corrected JSON" in prompt


@pytest.mark.parametrize("source", SOURCES)
def test_the_example_names_the_chosen_source(source):
    assert f'"source": "{source}"' in build_handoff_prompt(source)
