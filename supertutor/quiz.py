"""Checkpoint and area-test question selection: hard-heavy, no repeats, with graceful shortfalls."""

from __future__ import annotations

import math
import random

from supertutor.bank import BankQuestion, BankStore
from dataclasses import replace

from supertutor.mastery import QuizSpec
from supertutor.study import CHECK_N, CHECK_PASS

# When a difficulty runs out, borrow from the others in this order (hard questions are what a test is for).
_FALLBACK = ("hard", "medium", "easy")


def build_quiz(bank: BankStore, spec: QuizSpec, exclude: set[str] | None = None) -> list[BankQuestion]:
    want = {"hard": spec.hard, "medium": spec.medium, "easy": spec.n - spec.hard - spec.medium}
    chosen: list[BankQuestion] = []
    taken: set[str] = set(exclude or ())
    for level in _FALLBACK:
        got = bank.pick(spec.skill_ids, exclude=taken, n=want[level], difficulty=level)
        chosen += got
        taken |= {q.id for q in got}
    for level in _FALLBACK:  # fill any shortfall, hardest first
        if len(chosen) >= spec.n:
            break
        got = bank.pick(spec.skill_ids, exclude=taken, n=spec.n - len(chosen), difficulty=level)
        chosen += got
        taken |= {q.id for q in got}
    if len(chosen) < spec.n:  # unrated questions still count toward a quiz
        chosen += bank.pick(spec.skill_ids, exclude=taken, n=spec.n - len(chosen))
    random.shuffle(chosen)
    return chosen[: spec.n]


def pass_mark(spec: QuizSpec, asked: int) -> int:
    """The pass mark, scaled down when the bank could not supply a full quiz."""
    if asked >= spec.n:
        return spec.pass_needed
    return max(1, math.ceil(spec.pass_needed * asked / spec.n))


def build_check(bank: BankStore, skill_id: str, title: str, seen: set[str]) -> tuple[QuizSpec, list[BankQuestion]]:
    """A unit's mastery check: one easy, two medium, two hard, questions the student has not answered where possible."""
    spec = QuizSpec(f"study:{skill_id}", "", title, [skill_id], CHECK_N, CHECK_PASS, hard=2, medium=2)
    got = build_quiz(bank, spec, exclude=seen)
    if len(got) < spec.n:   # a small bank: reuse questions rather than shorten the check
        ids = {q.id for q in got}
        got += build_quiz(bank, replace(spec, n=spec.n - len(got), hard=0, medium=0), exclude=ids)
    return spec, got


def check_pass_mark(asked: int) -> int:
    """4 of 5, scaled down when the check had fewer questions."""
    return CHECK_PASS if asked >= CHECK_N else max(1, math.ceil(CHECK_PASS * asked / CHECK_N))
