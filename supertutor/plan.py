"""The study plan: one Opus call over a compact skill map, cached by that map's hash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ValidationError

from supertutor import llm as sat_llm
from supertutor.db import connect
from supertutor.jsonutil import outer_json_object
from supertutor.llm import Task
from supertutor.skillmap import SkillState

SYSTEM = (
    "You are an SAT study planner. Given a student's per-skill accuracy, confidence and question-bank "
    'availability, reply with ONLY JSON: {"summary": str, "focus": [{"skill_id": str, "reason": str, '
    '"target_questions": int}]}. Order focus by priority; at most 8 items; skill_id must come from the input.'
)


class PlanItem(BaseModel):
    skill_id: str
    reason: str
    target_questions: int


class StudyPlan(BaseModel):
    summary: str
    focus: list[PlanItem]
    generated_for: str = ""


def compact_plan_input(skill_map: dict[str, SkillState], bank_counts: dict[str, int]) -> dict:
    rows = [
        {
            "id": s.skill_id,
            "accuracy": round(s.accuracy, 2),
            "confidence": round(s.confidence, 2),
            "n": s.n,
            "bank": bank_counts.get(s.skill_id, 0),
        }
        for s in sorted(skill_map.values(), key=lambda s: s.skill_id)
        if s.confidence < 0.3 or s.accuracy < 0.8
    ]
    return {"skills": rows}


class PlanService:
    def __init__(self, db_path: Path, llm=sat_llm.complete):
        self._path = db_path
        self._llm = llm
        with connect(db_path) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS study_plans (hash TEXT PRIMARY KEY, plan_json TEXT NOT NULL)")

    def _cached(self, key: str) -> StudyPlan | None:
        with connect(self._path) as conn:
            row = conn.execute("SELECT plan_json FROM study_plans WHERE hash=?", (key,)).fetchone()
        return StudyPlan.model_validate_json(row[0]) if row else None

    async def get_or_create(
        self,
        skill_map: dict[str, SkillState],
        bank_counts: dict[str, int],
        *,
        confirmed: bool,
        force: bool = False,
    ) -> StudyPlan:
        compact = compact_plan_input(skill_map, bank_counts)
        payload = json.dumps(compact, sort_keys=True, separators=(",", ":"))
        key = hashlib.sha1(payload.encode()).hexdigest()
        if not force and (hit := self._cached(key)):
            return hit
        last_error = "no JSON object in reply"
        for _ in range(2):
            done = await self._llm(Task.PLAN, SYSTEM, [{"role": "user", "content": payload}], confirmed=confirmed)
            blob = outer_json_object(done.text)
            try:
                plan = StudyPlan.model_validate(json.loads(blob)) if blob else None
            except (ValueError, ValidationError) as exc:
                plan, last_error = None, str(exc)
            if plan:
                plan.generated_for = key
                with connect(self._path) as conn:
                    conn.execute("INSERT OR REPLACE INTO study_plans VALUES (?,?)", (key, plan.model_dump_json()))
                return plan
        raise ValueError(f"The model did not return a valid study plan: {last_error}")
