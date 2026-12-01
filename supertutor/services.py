"""One place that wires the SAT stores and services to a database file."""

from __future__ import annotations

import os

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from supertutor import llm as sat_llm
from supertutor.attempts import AttemptStore
from supertutor.coach import CoachStore
from supertutor.bank import BankStore
from supertutor.brain import BrainStore
from supertutor.db import sat_db_path
from supertutor.explain import ExplanationService
from supertutor.resume import ResumeStore
from supertutor.flags import FlagStore
from supertutor.sets import SetStore
from supertutor.lesson import LessonService
from supertutor.mastery import MasteryStore
from supertutor.mistakes import MistakeStore
from supertutor.pack import SAT_PACK
from supertutor.study import StudyStore
from supertutor.seed import apply_seeds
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
    study: StudyStore
    lessons: LessonService
    coach: CoachStore
    flags: FlagStore
    resume: ResumeStore
    sets: SetStore
    brain: BrainStore


def build_services(db_path: Path | None = None, llm: Any = None) -> SatServices:
    db_path = db_path or sat_db_path()
    usage = UsageLog(db_path)
    llm = llm or (lambda *a, **k: sat_llm.complete(*a, usage=usage, **k))
    bank = BankStore(db_path, SAT_PACK)
    if os.environ.get("SUPERTUTOR_SEED") != "off":  # off only in tests, so they start from an empty bank
        apply_seeds(bank)  # preloaded questions: the starter set, plus the student's own seed if they have one
    return SatServices(
        db_path=db_path,
        bank=bank,
        attempts=AttemptStore(db_path),
        explanations=ExplanationService(db_path, llm=llm),
        plans=PlanService(db_path, llm=llm),
        usage=usage,
        llm=llm,
        mastery=MasteryStore(db_path),
        mistakes=MistakeStore(db_path, SAT_PACK),
        study=StudyStore(db_path),
        lessons=LessonService(db_path, llm=llm),
        coach=CoachStore(db_path),
        flags=FlagStore(db_path),
        resume=ResumeStore(db_path),
        sets=SetStore(db_path),
        brain=BrainStore(db_path),
    )
