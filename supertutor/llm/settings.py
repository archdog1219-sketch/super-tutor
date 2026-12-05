"""Which AI service and which models the student chose."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from pydantic import BaseModel

from supertutor.llm.types import Tier


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    label: str
    needs_key: bool
    defaults: dict[str, str]
    key_help: str = ""


# Model names change often, so every one of these can be edited in Settings. The app also lists the models a key can use.
PROVIDERS: dict[str, ProviderInfo] = {
    "claude_code": ProviderInfo(
        "claude_code", "Claude (your Claude subscription)", False,
        {"fast": "haiku", "balanced": "sonnet", "deep": "opus"},
        "Uses the Claude Code app, signed in with your Claude subscription. No API key and no extra bill.",
    ),
    "chatgpt_cli": ProviderInfo(
        "chatgpt_cli", "ChatGPT (your ChatGPT subscription)", False,
        {"fast": "default", "balanced": "default", "deep": "default"},
        "Uses the Codex app signed in with your ChatGPT account (npm i -g @openai/codex, then `codex login`). No API key. "
        "\"default\" means the model your plan gives you; type a model name to choose another.",
    ),
    "grok_cli": ProviderInfo(
        "grok_cli", "Grok (your Grok subscription)", False,
        {"fast": "default", "balanced": "default", "deep": "default"},
        "Uses xAI's Grok app signed in with your Grok account (`grok login`). No API key. It can't read picture questions.",
    ),
    "anthropic": ProviderInfo(
        "anthropic", "Claude (API key)", True,
        {"fast": "claude-haiku-5-5", "balanced": "claude-sonnet-5-5", "deep": "claude-opus-5-5"},
        "Create a key at console.anthropic.com. API use is billed separately from a Claude subscription.",
    ),
    "openai": ProviderInfo(
        "openai", "ChatGPT / OpenAI (API key)", True,
        {"fast": "gpt-5-mini", "balanced": "gpt-5", "deep": "gpt-5"},
        "Create a key at platform.openai.com. API use is billed separately from a ChatGPT subscription.",
    ),
    "gemini": ProviderInfo(
        "gemini", "Google Gemini (API key)", True,
        {"fast": "gemini-2.5-flash-lite", "balanced": "gemini-2.5-flash", "deep": "gemini-2.5-pro"},
        "Create a free key at aistudio.google.com. The free tier has daily limits.",
    ),
}
DEFAULT_PROVIDER = "claude_code"


class HelperConfig(BaseModel):
    """A free or local OpenAI-compatible model for quick jobs. Its key is kept in the secret store, never here."""

    id: str = "custom"  #: preset id (or "custom"); also the name its key is saved under
    base_url: str
    model: str


class LlmSettings(BaseModel):
    #: A fallback chain, tried in order: quick jobs go to the first entry; if the main plan runs out, every
    #: entry is tried in turn until one answers, so several free tiers back each other up.
    helpers: list[HelperConfig] = []
    provider: str = DEFAULT_PROVIDER
    #: Per-provider overrides of the default model for a tier.
    models: dict[str, dict[str, str]] = {}
    #: Use this one tier for every job (and skip the expensive-tier confirmation).
    pin_tier: Tier | None = None


def model_for(settings: LlmSettings, tier: Tier, provider: str | None = None) -> str:
    provider = provider or settings.provider
    chosen = settings.models.get(provider, {}).get(tier)
    return chosen.strip() if chosen and chosen.strip() else PROVIDERS[provider].defaults[tier]


def _path() -> Path:
    from supertutor import paths

    return paths.settings_file("llm")


def settings_exist(path: Path | None = None) -> bool:
    return (path or _path()).exists()


def load_settings(path: Path | None = None) -> LlmSettings:
    try:
        loaded = LlmSettings.model_validate_json((path or _path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return LlmSettings()
    return loaded if loaded.provider in PROVIDERS else LlmSettings()


def save_settings(settings: LlmSettings, path: Path | None = None) -> None:
    target = path or _path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(settings.model_dump(), indent=2), encoding="utf-8")
