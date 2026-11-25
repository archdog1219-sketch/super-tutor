import json

import pytest

from supertutor.bank import BankQuestion, Choice
from supertutor.llm import Completion, Task
from supertutor.whiteboard import draw_diagram, review_board

PNG = b"\x89PNG\r\n\x1a\nfake"
SPEC = {"elements": [{"t": "point", "label": "A", "x": 0, "y": 0}], "axes": False}


class FakeLLM:
    def __init__(self, *texts):
        self.texts, self.calls = list(texts), []

    async def __call__(self, task, system, messages, *, images=None, confirmed=False, **kw):
        self.calls.append({"task": task, "system": system, "messages": messages, "images": images})
        text = self.texts.pop(0) if len(self.texts) > 1 else self.texts[0]
        return Completion(text=text, model="sonnet", input_tokens=1, output_tokens=1)


@pytest.fixture
def q():
    return BankQuestion(
        id="q1", skill_id="circles", kind="mcq", stem_latex="A circle has radius $3$. Find its area.",
        key="C", source="t", choices=[Choice(label=c, text_latex=f"opt{c}") for c in "ABCD"],
    )


@pytest.mark.asyncio
async def test_draw_returns_the_spec_and_never_leaks_the_answer_key(q):
    llm = FakeLLM("Sure:\n```json\n" + json.dumps(SPEC) + "\n```")
    spec = await draw_diagram(q, None, llm)
    assert spec == SPEC
    call = llm.calls[0]
    assert call["task"] is Task.DIAGRAM
    body = call["messages"][0]["content"]
    assert "radius $3$" in body and "Correct answer" not in body and "key" not in body.lower()


@pytest.mark.asyncio
async def test_draw_retries_once_on_a_malformed_reply(q):
    llm = FakeLLM("sorry, no json", json.dumps(SPEC))
    assert await draw_diagram(q, "show the circle", llm) == SPEC
    assert len(llm.calls) == 2
    assert "show the circle" in llm.calls[0]["messages"][0]["content"]


@pytest.mark.asyncio
async def test_draw_gives_up_after_two_bad_replies(q):
    llm = FakeLLM("nope")
    with pytest.raises(ValueError):
        await draw_diagram(q, None, llm)
    assert len(llm.calls) == 2


@pytest.mark.asyncio
async def test_a_spec_without_elements_counts_as_malformed(q):
    llm = FakeLLM('{"shapes": []}', json.dumps(SPEC))
    assert await draw_diagram(q, None, llm) == SPEC


@pytest.mark.asyncio
async def test_review_sends_the_snapshot_and_a_linted_reply(q):
    llm = FakeLLM("Check x^2 = 9 again.")
    text = await review_board(q, PNG, "Board: 3 strokes", "is my radius right?", llm)
    call = llm.calls[0]
    assert call["task"] is Task.TUTOR_CHAT and call["images"] == [PNG]
    body = call["messages"][0]["content"]
    assert "Board: 3 strokes" in body and "is my radius right?" in body
    assert "$x^2 = 9$" in text


@pytest.mark.asyncio
async def test_review_does_not_ask_for_the_final_answer_to_be_given_away(q):
    llm = FakeLLM("ok")
    await review_board(q, PNG, "Board: empty", None, llm)
    assert "do not state the final answer" in llm.calls[0]["system"].lower()
