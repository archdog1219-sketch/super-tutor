import json

import pytest

from supertutor.llm import DEEP_TASKS, Completion, DeepNotConfirmed, Task
from supertutor.pack import SAT_PACK
from supertutor.plan import PlanService, compact_plan_input
from supertutor.skillmap import SkillState

PLAN_JSON = json.dumps(
    {"summary": "Work on circles first.", "focus": [{"skill_id": "circles", "reason": "weak", "target_questions": 10}]}
)


class FakeLLM:
    def __init__(self, *texts):
        self.texts, self.calls = list(texts), []

    async def __call__(self, task, system, messages, *, images=None, confirmed=False, **kw):
        self.calls.append((task, messages))
        if task in DEEP_TASKS and not confirmed:
            raise DeepNotConfirmed(task.value)
        text = self.texts.pop(0) if len(self.texts) > 1 else self.texts[0]
        return Completion(text=text, model="opus", input_tokens=1, output_tokens=1)


def smap(accuracy=0.2):
    m = {s.id: SkillState(s.id, 0.5, 0.0, 0) for s in SAT_PACK.skills()}
    m["circles"] = SkillState("circles", accuracy, 0.8, 12)
    return m


def test_compact_input_is_small_and_rounded():
    data = compact_plan_input(smap(0.123456), {"circles": 4})
    row = next(r for r in data["skills"] if r["id"] == "circles")
    assert row == {"id": "circles", "accuracy": 0.12, "confidence": 0.8, "n": 12, "bank": 4}


def test_confident_well_known_skills_are_dropped_from_the_input():
    m = smap()
    m["percentages"] = SkillState("percentages", 0.9, 0.9, 40)
    ids = {r["id"] for r in compact_plan_input(m, {})["skills"]}
    assert "percentages" not in ids and "circles" in ids


@pytest.mark.asyncio
async def test_plan_is_generated_once_and_then_cached(tmp_path):
    llm = FakeLLM(PLAN_JSON)
    svc = PlanService(tmp_path / "sat.db", llm=llm)
    first = await svc.get_or_create(smap(), {}, confirmed=True)
    second = await svc.get_or_create(smap(), {}, confirmed=False)  # cached: no confirmation needed
    assert len(llm.calls) == 1 and second == first
    assert first.focus[0].skill_id == "circles" and first.generated_for


@pytest.mark.asyncio
async def test_changed_skill_map_or_force_regenerates(tmp_path):
    llm = FakeLLM(PLAN_JSON)
    svc = PlanService(tmp_path / "sat.db", llm=llm)
    await svc.get_or_create(smap(0.2), {}, confirmed=True)
    await svc.get_or_create(smap(0.7), {}, confirmed=True)
    await svc.get_or_create(smap(0.7), {}, confirmed=True, force=True)
    assert len(llm.calls) == 3


@pytest.mark.asyncio
async def test_uncached_plan_needs_confirmation(tmp_path):
    svc = PlanService(tmp_path / "sat.db", llm=FakeLLM(PLAN_JSON))
    with pytest.raises(DeepNotConfirmed):
        await svc.get_or_create(smap(), {}, confirmed=False)


@pytest.mark.asyncio
async def test_prompt_contains_the_compact_map_and_no_raw_history(tmp_path):
    llm = FakeLLM(PLAN_JSON)
    await PlanService(tmp_path / "sat.db", llm=llm).get_or_create(smap(), {}, confirmed=True)
    task, messages = llm.calls[0]
    assert task is Task.PLAN
    body = messages[0]["content"]
    assert '"circles"' in body and "compass" not in body.lower()


@pytest.mark.asyncio
async def test_invalid_json_is_retried_once_then_raises(tmp_path):
    llm = FakeLLM("not json at all")
    with pytest.raises(ValueError):
        await PlanService(tmp_path / "sat.db", llm=llm).get_or_create(smap(), {}, confirmed=True)
    assert len(llm.calls) == 2
