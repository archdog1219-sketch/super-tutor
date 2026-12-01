"""Shared types for talking to a language model."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

Tier = Literal["fast", "balanced", "deep"]
TIERS: tuple[Tier, ...] = ("fast", "balanced", "deep")


class Task(StrEnum):
    EXPLAIN = "explain"
    HINT = "hint"
    TUTOR_CHAT = "tutor_chat"
    DIAGRAM = "diagram"
    PLAN = "plan"
    DEEP_EXPLAIN = "deep_explain"
    PDF_PARSE = "pdf_parse"
    IMPORT_VISION = "import_vision"
    MATH_REWRITE = "math_rewrite"
    LESSON = "lesson"
    REVIEW = "review"
    TIPS = "tips"
    COACH = "coach"
    DESMOS_SET = "desmos_set"
    QUESTION_SET = "question_set"
    TUTOR = "tutor"
    NOTES = "notes"


#: Which model tier each job needs. Small and frequent jobs use the fast tier so a student's quota or bill lasts.
TASK_TIERS: dict[Task, Tier] = {
    Task.EXPLAIN: "fast",
    Task.HINT: "fast",
    Task.MATH_REWRITE: "fast",
    Task.TUTOR_CHAT: "balanced",
    Task.LESSON: "balanced",
    Task.REVIEW: "balanced",
    Task.TIPS: "fast",
    Task.COACH: "balanced",
    Task.DESMOS_SET: "balanced",
    Task.QUESTION_SET: "balanced",
    Task.TUTOR: "fast",
    Task.NOTES: "fast",
    Task.DIAGRAM: "balanced",
    Task.IMPORT_VISION: "balanced",
    Task.PLAN: "deep",
    Task.DEEP_EXPLAIN: "deep",
    Task.PDF_PARSE: "deep",
}
#: Jobs that use the most expensive tier. The app asks the student before running one.
DEEP_TASKS = frozenset({Task.PLAN, Task.DEEP_EXPLAIN, Task.PDF_PARSE})


@dataclass
class Completion:
    text: str
    model: str
    input_tokens: int | None
    output_tokens: int | None


class DeepNotConfirmed(Exception):
    """An expensive-tier job was requested without the student's confirmation."""


Reason = Literal[
    "not_configured", "invalid_key", "rate_limited", "usage_limit", "not_installed", "not_logged_in", "network", "other"
]


class LlmUnavailable(Exception):
    """The model could not be reached or refused the request. ``hint`` is safe to show: it never contains a key."""

    def __init__(self, reason: Reason, hint: str):
        super().__init__(hint)
        self.reason = reason
        self.hint = hint
