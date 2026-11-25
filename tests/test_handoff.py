import re

import pytest

from supertutor.handoff import build_fix_prompt, build_handoff_prompt
from supertutor.history import parse_history

SOURCES = ["compass", "bluebook", "generic"]


@pytest.mark.parametrize("source", SOURCES)
def test_prompt_pins_schema_nulls_and_batching(source):
    prompt = build_handoff_prompt(source)
    assert "sat-history/v1" in prompt
    assert "null" in prompt and "do not guess" in prompt.lower()
    assert "CONTINUE" in prompt


def test_prompt_names_its_source():
    assert "Compass" in build_handoff_prompt("compass")
    assert "Bluebook" in build_handoff_prompt("bluebook")


def test_compass_prompt_sends_claude_to_the_homework_page_without_a_student_id():
    prompt = build_handoff_prompt("compass")
    assert "Homework" in prompt
    assert not re.search(r"/student/\d+", prompt)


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
