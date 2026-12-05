"""A free or local helper model for the quick jobs, and the stand-in when the student's plan runs out.

Any OpenAI-compatible server works: Ollama on this computer, a free Gemini, Groq or NVIDIA key, or OpenRouter. Hints, short
explanations and tips go to the helper first; when the main plan reports a usage limit, everything text-only goes to it for a
while. If the helper itself fails, the main model answers (or the original error is shown), so the student is never worse off.
"""

from __future__ import annotations

import time
from typing import Any

import httpx
from urllib.parse import urlsplit

from supertutor.llm.secrets import redact
from supertutor.llm.types import Completion, LlmUnavailable, Task

#: Short, frequent jobs a small model does well.
HELPER_TASKS = frozenset({Task.HINT, Task.EXPLAIN, Task.TIPS})

PRESETS: list[dict[str, Any]] = [
    {"id": "ollama", "label": "Ollama, on this computer (free, private, works offline)", "base_url": "http://localhost:11434/v1", "model": "gemma3:4b", "needs_key": False,
     "help": "Install Ollama (ollama.com), then run: ollama pull gemma3:4b"},
    {"id": "gemini", "label": "Google Gemini (free key)", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gemini-2.5-flash-lite", "needs_key": True,
     "help": "Get a free key at aistudio.google.com. The free tier has daily limits."},
    {"id": "groq", "label": "Groq (free tier, very fast)", "base_url": "https://api.groq.com/openai/v1", "model": "openai/gpt-oss-120b", "needs_key": True,
     "help": "Get a free key at console.groq.com. The free tier has per-minute and daily limits, and the model list changes."},
    {"id": "nvidia", "label": "NVIDIA NIM (free tier, includes Kimi and other open models)", "base_url": "https://integrate.api.nvidia.com/v1", "model": "moonshotai/kimi-k2-instruct", "needs_key": True,
     "help": "Get a free key at build.nvidia.com. Check the model list there, since names change."},
    {"id": "openrouter", "label": "OpenRouter (some free models)", "base_url": "https://openrouter.ai/api/v1", "model": "", "needs_key": True,
     "help": "Get a key at openrouter.ai and pick a model whose name ends in :free."},
    {"id": "custom", "label": "Another OpenAI-compatible server", "base_url": "", "model": "", "needs_key": False, "help": "Any server that speaks the OpenAI chat API."},
]

PRESET_IDS = frozenset(p["id"] for p in PRESETS)


def key_name(helper_id: str | None) -> str:
    """Where a helper's key is kept. The Gemini helper has a slot of its own, so it never overwrites the main Gemini key."""
    return "helper-gemini" if helper_id == "gemini" else (helper_id or "")


def same_host(a: str, b: str) -> bool:
    try:
        return bool(urlsplit(a).hostname) and urlsplit(a).hostname == urlsplit(b).hostname and urlsplit(a).port == urlsplit(b).port
    except ValueError:
        return False


def key_for(secrets: Any, helper_id: str | None, base_url: str) -> str:
    """The saved key for a helper preset, but only when it goes to that preset's own host, so a key can never be
    pointed at another server. The one shared key: a Gemini helper with no key of its own uses the main Gemini key, which
    still only goes to Google's server."""
    preset = next((p for p in PRESETS if p["id"] == helper_id), None)
    if preset is None:
        return ""
    try:
        if preset["base_url"] and urlsplit(base_url).hostname != urlsplit(preset["base_url"]).hostname:
            return ""
    except ValueError:  # not a valid address: send no key
        return ""
    # A Gemini helper set up before it had its own key slot used the main Gemini key; it goes to the same Google server.
    return secrets.get(key_name(helper_id)) or (secrets.get("gemini") if helper_id == "gemini" else "") or ""


COOLDOWN_SECONDS = 20 * 60
_limit_until = 0.0
_MARKERS = ("usage limit", "rate limit", "hit your limit", "reached its limit", "reached your limit", "quota", "too many requests", "credit balance", "out of credits", "limit reached")


def looks_like_usage_limit(text: str) -> bool:
    low = (text or "").lower()
    return any(m in low for m in _MARKERS)


def mark_limit(now: float | None = None) -> None:
    global _limit_until
    _limit_until = (now if now is not None else time.monotonic()) + COOLDOWN_SECONDS


def limit_active(now: float | None = None) -> bool:
    return (now if now is not None else time.monotonic()) < _limit_until


def seconds_left(now: float | None = None) -> int:
    return max(0, int(_limit_until - (now if now is not None else time.monotonic())))


def clear() -> None:
    global _limit_until
    _limit_until = 0.0


class HelperError(Exception):
    """The helper could not answer. The message never contains the key."""


def _check_url(base_url: str, key: str) -> None:
    """Only web addresses, and never send a key over plain http to another computer."""
    from urllib.parse import urlparse

    try:
        parts = urlparse(base_url.strip())
        parts.hostname  # noqa: B018 - raises ValueError for addresses like "https://[x"
    except ValueError:
        raise HelperError("The helper's server address isn't a valid web address.") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise HelperError("The helper's server address must start with http:// or https://.")
    if key and parts.scheme == "http" and parts.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise HelperError("A key is only sent over https, or to a server on this computer.")


async def call_helper(client: httpx.AsyncClient, base_url: str, model: str, key: str, system: str, messages: list[dict[str, Any]]) -> Completion:
    _check_url(base_url, key)
    url = base_url.strip().rstrip("/") + "/chat/completions"
    headers = {"content-type": "application/json", **({"authorization": f"Bearer {key}"} if key else {})}
    payload = {"model": model, "messages": [{"role": "system", "content": system}, *[{"role": m["role"], "content": str(m["content"])} for m in messages]], "stream": False}
    try:
        # A server that doesn't answer at all is given up on quickly, so a dead helper doesn't stall every hint.
        response = await client.post(url, headers=headers, json=payload, timeout=httpx.Timeout(45, connect=5))
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:  # a malformed saved address must fall back, not crash
        raise HelperError("The helper model could not be reached.") from exc
    if response.status_code in (401, 403) or (response.status_code == 400 and "api key" in response.text.lower().replace("_", " ")):
        raise HelperError("The helper rejected its API key. Check the key in Settings.")
    if response.status_code >= 400:
        raise HelperError(redact(f"The helper model answered with an error (HTTP {response.status_code}).", key))
    try:
        data = response.json()
        text = str(data["choices"][0]["message"]["content"] or "").strip()
    except (ValueError, KeyError, IndexError, TypeError):
        raise HelperError("The helper model sent a reply the app couldn't read.") from None
    if not text:
        raise HelperError("The helper model sent an empty reply.")
    usage = data.get("usage") or {}
    return Completion(text, str(data.get("model") or model), usage.get("prompt_tokens"), usage.get("completion_tokens"))


__all__ = ["HELPER_TASKS", "PRESETS", "HelperError", "LlmUnavailable", "call_helper", "clear", "limit_active", "looks_like_usage_limit", "mark_limit", "seconds_left"]
