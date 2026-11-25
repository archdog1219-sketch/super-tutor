"""One place that wires the SAT stores and services to a database file."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from supersat import llm as sat_llm
from supersat.attempts import AttemptStore
from supersat.bank import BankStore
from supersat.db import sat_db_path
from supersat.explain import ExplanationService
from supersat.mastery import MasteryStore
from supersat.mistakes import MistakeStore
from supersat.pack import SAT_PACK
from supersat.plan import PlanService
from supersat.usage import UsageLog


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
