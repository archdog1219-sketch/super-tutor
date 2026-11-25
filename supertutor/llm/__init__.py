"""Talking to a language model: Claude (subscription or key), ChatGPT/OpenAI, and Gemini."""

from supertutor.llm.client import complete
from supertutor.llm.settings import PROVIDERS, LlmSettings, load_settings, model_for, save_settings
from supertutor.llm.types import DEEP_TASKS, TASK_TIERS, TIERS, Completion, DeepNotConfirmed, LlmUnavailable, Task, Tier

__all__ = [
    "complete", "PROVIDERS", "LlmSettings", "load_settings", "save_settings", "model_for",
    "DEEP_TASKS", "TASK_TIERS", "TIERS", "Completion", "DeepNotConfirmed", "LlmUnavailable", "Task", "Tier",
]
