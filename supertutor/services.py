"""One place that wires the SAT stores and services to a database file."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from supertutor import llm as sat_llm
from supertutor.attempts import AttemptStore
from supertutor.bank import BankStore
from supertutor.db import sat_db_path
from supertutor.explain import ExplanationService
from supertutor.mastery import MasteryStore
from supertutor.mistakes import MistakeStore
from supertutor.pack import SAT_PACK
from supertutor.plan import PlanService
from supertutor.usage import UsageLog


@dataclass
class SatServices:
    db_path: Path
    bank: BankStore
    attempts: AttemptStore
    explanations: ExplanationService
    plans: PlanService
    usage: UsageLog
    llm: Any
    mastery: MasteryStore
    mistakes: MistakeStore


def build_services(db_path: Path | None = None, llm: Any = None) -> SatServices:
    db_path = db_path or sat_db_path()
    usage = UsageLog(db_path)
    llm = llm or (lambda *a, **k: sat_llm.complete(*a, usage=usage, **k))
    return SatServices(
        db_path=db_path,
        bank=BankStore(db_path, SAT_PACK),
        attempts=AttemptStore(db_path),
        explanations=ExplanationService(db_path, llm=llm),
        plans=PlanService(db_path, llm=llm),
        usage=usage,
        llm=llm,
        mastery=MasteryStore(db_path),
        mistakes=MistakeStore(db_path, SAT_PACK),
    )
