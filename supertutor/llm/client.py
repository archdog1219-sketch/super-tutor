"""The one call the rest of the app makes to reach a language model."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import time

import httpx

from supertutor.llm import helper as helper_mod
from supertutor.llm import providers
from supertutor.llm.secrets import SecretStore
from supertutor.llm.settings import PROVIDERS, HelperConfig, LlmSettings, load_settings, model_for
from supertutor.llm.types import DEEP_TASKS, TASK_TIERS, Completion, DeepNotConfirmed, LlmUnavailable, Task


_FAKE_EXPLANATION = "Subtract 1 from both sides of the equation, so $x = 1$."
_FAKE_QUESTION = {
    "skill_id": "linear-equations-in-one-variable", "kind": "mcq", "difficulty": "easy",
    "stem_latex": "If $x + 1 = 2$, what is $x$?",
    "choices": [{"label": c, "text_latex": f"${i}$"} for i, c in enumerate("ABCD")], "key": "B",
}
_FAKE_REPLIES: dict[Task, str] = {
    Task.DIAGRAM: json.dumps({"elements": [
        {"t": "point", "label": "A", "x": 0, "y": 0}, {"t": "point", "label": "B", "x": 4, "y": 0},
        {"t": "segment", "from": "A", "to": "B", "label": "4"}], "axes": False}),
    Task.PLAN: json.dumps({"summary": "Start with circles.", "focus": [
        {"skill_id": "circles", "reason": "Placeholder plan used in tests", "target_questions": 5}]}),
    Task.TIPS: json.dumps({"reply": "Got it.", "difficulty": ["hard"], "section": None, "areas": [], "max_units": None, "reset": False}),
    Task.COACH: json.dumps({"reply": "Here is what your numbers show.", "actions": []}),
    Task.DESMOS_SET: json.dumps({"questions": [{"skill_id": "linear-functions", "difficulty": "easy", "stem": "Graph $y=2x+1$ and $y=-x+4$. At what x-value do they cross?", "choices": ["0", "1", "2", "3"], "answer": "B", "method": "1. Type y=2x+1. 2. Type y=-x+4. 3. Click the crossing point."}]}),
    Task.QUESTION_SET: json.dumps({"questions": [{"skill_id": "circles", "difficulty": "medium", "stem": "A circle has area $9\\pi$. What is its radius?", "choices": ["2", "3", "4", "9"], "answer": "B", "method": ""}]}),
    Task.PDF_PARSE: json.dumps([_FAKE_QUESTION]),
    Task.IMPORT_VISION: json.dumps([_FAKE_QUESTION]),
}


def _fake_reply(task: Task) -> str:
    """Canned output for offline runs (``SUPERTUTOR_FAKE_LLM=1``): no key, no network, no cost, deterministic."""
    return _FAKE_REPLIES.get(task, _FAKE_EXPLANATION)


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


async def _complete_main(
    task: Task,
    system: str,
    messages: list[dict[str, Any]],
    *,
    images: list[bytes] | None = None,
    confirmed: bool = False,
    settings: LlmSettings | None = None,
    secrets: SecretStore | None = None,
    usage: Any = None,
    http: httpx.AsyncClient | None = None,
    claude_runner: providers.Runner | None = None,
) -> Completion:
    settings = settings or load_settings()
    tier = settings.pin_tier or TASK_TIERS[task]
    if task in DEEP_TASKS and tier == "deep" and not confirmed:
        raise DeepNotConfirmed(task.value)
    if os.environ.get("SUPERTUTOR_FAKE_LLM") == "1":
        text = _fake_reply(task)
        done = Completion(text, f"fake-{tier}", _estimate_tokens(system + "".join(str(m["content"]) for m in messages)), _estimate_tokens(text))
        _log(usage, task, done)
        return done

    if (settings.helpers and task in helper_mod.HELPER_TASKS and not images) and (done := await _via_helper(settings, secrets, http, task, system, messages, usage)):
        return done
    provider = settings.provider
    info = PROVIDERS[provider]
    model = model_for(settings, tier)
    key = None
    if info.needs_key:
        from supertutor import paths

        key = (secrets or SecretStore(paths.data_dir())).get(provider)
        if not key:
            raise LlmUnavailable("not_configured", f"Add your {info.label} key in Settings to use it.")
    if provider == "claude_code":
        done = await providers.call_claude_code(claude_runner or providers.default_runner, model, system, messages, images)
    elif provider in ("chatgpt_cli", "grok_cli"):
        call_cli = providers.call_codex_cli if provider == "chatgpt_cli" else providers.call_grok_cli
        done = await call_cli(claude_runner or providers.default_runner, model, system, messages, images)
    else:
        call = {"anthropic": providers.call_anthropic, "openai": providers.call_openai, "gemini": providers.call_gemini}[provider]
        owned = http is None
        client = http or httpx.AsyncClient(timeout=120)
        try:
            done = await call(client, key or "", model, system, messages, images)
        finally:
            if owned:
                await client.aclose()
    _log(usage, task, done)
    return done


def _log(usage: Any, task: Task, done: Completion) -> None:
    if usage is None:
        from supertutor import paths
        from supertutor.usage import UsageLog

        usage = UsageLog(paths.db_path())
    usage.add(task.value, done.model, done.input_tokens or 0, done.output_tokens or 0)


async def _via_helper(settings: LlmSettings, secrets: SecretStore | None, http: httpx.AsyncClient | None, task: Task, system: str, messages: list[dict[str, Any]], usage: Any) -> Completion | None:
    """Try each helper in order. None means none of them could answer, so the caller should use the main model."""
    for cfg in settings.helpers:
        if (done := await _try_one_helper(cfg, secrets, http, task, system, messages, usage)) is not None:
            return done
    return None


#: A helper that just failed is skipped for a few minutes instead of being waited on again for every request.
HELPER_REST_SECONDS = 5 * 60
_helper_resting_until: dict[str, float] = {}


async def _try_one_helper(cfg: HelperConfig, secrets: SecretStore | None, http: httpx.AsyncClient | None, task: Task, system: str, messages: list[dict[str, Any]], usage: Any) -> Completion | None:
    if not cfg.base_url.strip() or not cfg.model.strip():
        return None
    if _helper_resting_until.get(cfg.id, 0.0) > time.monotonic():
        return None
    from supertutor import paths

    key = helper_mod.key_for(secrets or SecretStore(paths.data_dir()), cfg.id, cfg.base_url)
    owned = http is None
    client = http or httpx.AsyncClient(timeout=45)
    try:
        done = await helper_mod.call_helper(client, cfg.base_url, cfg.model, key, system, messages)
    except helper_mod.HelperError:
        _helper_resting_until[cfg.id] = time.monotonic() + HELPER_REST_SECONDS
        return None
    finally:
        if owned:
            await client.aclose()
    done.model = "helper:" + done.model
    done.input_tokens = done.input_tokens or _estimate_tokens(system + "".join(str(m["content"]) for m in messages))
    done.output_tokens = done.output_tokens or _estimate_tokens(done.text)
    _log(usage, task, done)
    return done


async def complete(
    task: Task,
    system: str,
    messages: list[dict[str, Any]],
    *,
    images: list[bytes] | None = None,
    confirmed: bool = False,
    settings: LlmSettings | None = None,
    secrets: SecretStore | None = None,
    usage: Any = None,
    http: httpx.AsyncClient | None = None,
    claude_runner: providers.Runner | None = None,
) -> Completion:
    """Ask the AI. When the student's plan has run out and a helper is set up, the helper answers instead.

    Nothing personal ever reaches the student: the prompt forbids it, and every reply is scrubbed of emails, home folders, keys and phone numbers."""
    from supertutor.privacy import PRIVACY_RULE, scrub

    system = f"{system}\n\n{PRIVACY_RULE}"
    done = await _complete_with_fallback(task, system, messages, images=images, confirmed=confirmed, settings=settings, secrets=secrets, usage=usage, http=http, claude_runner=claude_runner)
    done.text = scrub(done.text)
    return done


async def _complete_with_fallback(
    task: Task,
    system: str,
    messages: list[dict[str, Any]],
    *,
    images: list[bytes] | None = None,
    confirmed: bool = False,
    settings: LlmSettings | None = None,
    secrets: SecretStore | None = None,
    usage: Any = None,
    http: httpx.AsyncClient | None = None,
    claude_runner: providers.Runner | None = None,
) -> Completion:
    settings = settings or load_settings()
    can_fall_back = bool(settings.helpers and not images and os.environ.get("SUPERTUTOR_FAKE_LLM") != "1")
    if can_fall_back and helper_mod.limit_active() and (done := await _via_helper(settings, secrets, http, task, system, messages, usage)):
        return done
    try:
        return await _complete_main(task, system, messages, images=images, confirmed=confirmed, settings=settings, secrets=secrets, usage=usage, http=http, claude_runner=claude_runner)
    except LlmUnavailable as exc:
        if can_fall_back and exc.reason in ("usage_limit", "rate_limited"):
            helper_mod.mark_limit()
            if done := await _via_helper(settings, secrets, http, task, system, messages, usage):
                return done
        raise
