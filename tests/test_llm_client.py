"""Choosing a model for a task, the confirmation gate, fake mode, usage and settings."""

import httpx
import pytest

from supertutor.llm.client import complete
from supertutor.llm.settings import PROVIDERS, LlmSettings, load_settings, model_for, save_settings
from supertutor.llm.secrets import SecretStore
from supertutor.llm.types import DEEP_TASKS, TASK_TIERS, Completion, DeepNotConfirmed, LlmUnavailable, Task
from supertutor.usage import UsageLog


class Usage:
    def __init__(self):
        self.rows = []

    def add(self, task, model, i, o):
        self.rows.append((task, model, i, o))


def http_ok(text="ok", seen=None):
    def handler(req):
        if seen is not None:
            seen.append(req)
        if "anthropic" in req.url.host:
            return httpx.Response(200, json={"content": [{"type": "text", "text": text}], "usage": {"input_tokens": 5, "output_tokens": 2}})
        if "openai" in req.url.host:
            return httpx.Response(200, json={"choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}], "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 2}})
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def secrets(tmp_path, **keys):
    s = SecretStore(tmp_path, env={}, keyring_backend=None)
    for provider, key in keys.items():
        s.set(provider, key)
    return s


KEY = "k" * 30


def test_every_task_has_a_tier_and_only_the_expensive_ones_need_confirming():
    assert set(TASK_TIERS) == set(Task)
    assert TASK_TIERS[Task.EXPLAIN] == "fast" and TASK_TIERS[Task.TUTOR_CHAT] == "balanced" and TASK_TIERS[Task.PLAN] == "deep"
    assert DEEP_TASKS == {Task.PLAN, Task.DEEP_EXPLAIN, Task.PDF_PARSE}


def test_the_three_launch_providers_have_models_for_every_tier():
    assert {"claude_code", "anthropic", "openai", "gemini"} <= set(PROVIDERS)
    for info in PROVIDERS.values():
        assert set(info.defaults) == {"fast", "balanced", "deep"} and all(info.defaults.values())
    assert PROVIDERS["claude_code"].needs_key is False and PROVIDERS["openai"].needs_key is True


def test_settings_default_to_the_students_claude_subscription_and_round_trip(tmp_path):
    path = tmp_path / "llm.json"
    assert load_settings(path) == LlmSettings() and LlmSettings().provider == "claude_code"
    save_settings(LlmSettings(provider="gemini", models={"gemini": {"fast": "my-model"}}, pin_tier="fast"), path)
    got = load_settings(path)
    assert got.provider == "gemini" and model_for(got, "fast") == "my-model" and model_for(got, "deep") == PROVIDERS["gemini"].defaults["deep"]


def test_garbage_in_the_settings_file_falls_back_to_defaults(tmp_path):
    path = tmp_path / "llm.json"
    path.write_text("{not json")
    assert load_settings(path).provider == "claude_code"
    path.write_text('{"provider": "nonsense"}')
    assert load_settings(path).provider == "claude_code"


@pytest.mark.asyncio
async def test_a_task_uses_its_tier_model_on_the_chosen_provider(tmp_path):
    seen = []
    out = await complete(Task.TUTOR_CHAT, "sys", [{"role": "user", "content": "hi"}],
                         settings=LlmSettings(provider="openai"), secrets=secrets(tmp_path, openai=KEY), http=http_ok("yo", seen), usage=Usage())
    assert out.text == "yo" and seen[0].url.host == "api.openai.com"
    assert PROVIDERS["openai"].defaults["balanced"] in seen[0].content.decode()


@pytest.mark.asyncio
async def test_pinning_a_tier_uses_it_for_everything_and_skips_the_deep_confirmation(tmp_path):
    seen = []
    await complete(Task.PLAN, "s", [{"role": "user", "content": "x"}], settings=LlmSettings(provider="anthropic", pin_tier="fast"),
                   secrets=secrets(tmp_path, anthropic=KEY), http=http_ok(seen=seen), usage=Usage())
    assert PROVIDERS["anthropic"].defaults["fast"] in seen[0].content.decode()


@pytest.mark.asyncio
@pytest.mark.parametrize("task", sorted(DEEP_TASKS, key=str))
async def test_deep_tasks_need_the_students_say_so_first(tmp_path, task):
    s = secrets(tmp_path, openai=KEY)
    with pytest.raises(DeepNotConfirmed):
        await complete(task, "s", [{"role": "user", "content": "x"}], settings=LlmSettings(provider="openai"), secrets=s, http=http_ok(), usage=Usage())
    out = await complete(task, "s", [{"role": "user", "content": "x"}], confirmed=True, settings=LlmSettings(provider="openai"), secrets=s, http=http_ok(), usage=Usage())
    assert out.text == "ok"


@pytest.mark.asyncio
async def test_a_provider_without_a_key_says_how_to_add_one(tmp_path):
    with pytest.raises(LlmUnavailable) as err:
        await complete(Task.EXPLAIN, "s", [{"role": "user", "content": "x"}], settings=LlmSettings(provider="gemini"), secrets=secrets(tmp_path), http=http_ok(), usage=Usage())
    assert err.value.reason == "not_configured" and "Settings" in err.value.hint


@pytest.mark.asyncio
async def test_usage_is_logged_with_the_real_model_and_token_counts(tmp_path):
    usage = Usage()
    await complete(Task.EXPLAIN, "s", [{"role": "user", "content": "x"}], settings=LlmSettings(provider="gemini"),
                   secrets=secrets(tmp_path, gemini=KEY), http=http_ok(), usage=usage)
    assert usage.rows == [("explain", PROVIDERS["gemini"].defaults["fast"], 5, 2)]


@pytest.mark.asyncio
async def test_fake_mode_makes_no_network_call_and_needs_no_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPERTUTOR_FAKE_LLM", "1")

    def boom(req):
        raise AssertionError("network used in fake mode")

    usage = Usage()
    out = await complete(Task.EXPLAIN, "s", [{"role": "user", "content": "x"}], settings=LlmSettings(provider="openai"), secrets=secrets(tmp_path),
                         http=httpx.AsyncClient(transport=httpx.MockTransport(boom)), usage=usage)
    assert "$x = 1$" in out.text and usage.rows


@pytest.mark.asyncio
async def test_fake_mode_still_asks_before_the_expensive_tier(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPERTUTOR_FAKE_LLM", "1")
    with pytest.raises(DeepNotConfirmed):
        await complete(Task.PLAN, "s", [{"role": "user", "content": "x"}], secrets=secrets(tmp_path), usage=Usage())


@pytest.mark.asyncio
async def test_the_students_claude_subscription_goes_through_the_runner(tmp_path):
    calls = []

    async def runner(argv, stdin, cwd, env):
        calls.append(argv)
        return 0, '{"result": "hello", "is_error": false, "usage": {"input_tokens": 1, "output_tokens": 1}, "modelUsage": {"claude-sonnet-5-5": {}}}', ""

    out = await complete(Task.TUTOR_CHAT, "s", [{"role": "user", "content": "x"}], settings=LlmSettings(), secrets=secrets(tmp_path), claude_runner=runner, usage=Usage())
    assert out.text == "hello" and calls[0][calls[0].index("--model") + 1] == "sonnet"


def test_usage_log_totals_by_model(tmp_path):
    log = UsageLog(tmp_path / "u.db")
    log.add("explain", "gpt-5-mini", 10, 5)
    log.add("explain", "gpt-5-mini", 20, 5)
    assert log.totals() == {"gpt-5-mini": {"calls": 2, "input": 30, "output": 10}}


@pytest.mark.asyncio
@pytest.mark.parametrize(("provider", "first_arg", "reply"), [
    ("chatgpt_cli", "codex", '{"type":"item.completed","item":{"type":"agent_message","text":"from chatgpt"}}'),
    ("grok_cli", "grok", '{"type":"text","data":"from grok"}\n{"type":"end","stopReason":"end_turn"}'),
])
async def test_chatgpt_and_grok_subscriptions_go_through_the_runner(tmp_path, provider, first_arg, reply):
    calls = []

    async def runner(argv, stdin, cwd, env):
        calls.append(argv)
        return 0, reply, ""

    out = await complete(Task.TUTOR_CHAT, "s", [{"role": "user", "content": "x"}], settings=LlmSettings(provider=provider), secrets=secrets(tmp_path), claude_runner=runner, usage=Usage())
    assert out.text.startswith("from ") and calls[0][0] == first_arg


# ---- helper model and the plan running out -------------------------------------------------------------------

import httpx as _httpx
from supertutor.llm import helper as _helper
from supertutor.llm.settings import HelperConfig as _HelperConfig, LlmSettings as _LlmSettings
from supertutor.llm.types import LlmUnavailable as _Unavailable, Task as _Task


def _helper_http(text="helper says hi", status=200):
    return _httpx.AsyncClient(transport=_httpx.MockTransport(lambda r: _httpx.Response(status, json={"choices": [{"message": {"content": text}}], "model": "gemma3", "usage": {"prompt_tokens": 4, "completion_tokens": 3}})))


class _Log:
    def add(self, *a):
        pass


async def _plan_runs_out(*a, **k):
    raise _Unavailable("usage_limit", "limit")


@pytest.mark.asyncio
async def test_quick_jobs_go_to_the_helper_and_hard_ones_do_not(monkeypatch):
    monkeypatch.delenv("SUPERTUTOR_FAKE_LLM", raising=False)
    _helper.clear()
    settings = _LlmSettings(provider="claude_code", helpers=[_HelperConfig(base_url="http://x/v1", model="gemma3")])
    from supertutor.llm import providers

    async def plan(*a, **k):
        from supertutor.llm.types import Completion

        return Completion("from the plan", "haiku", 1, 1)

    monkeypatch.setattr(providers, "call_claude_code", plan)
    quick = await complete(_Task.HINT, "s", [{"role": "user", "content": "hi"}], settings=settings, http=_helper_http(), usage=_Log())
    assert quick.text == "helper says hi" and quick.model == "helper:gemma3"
    hard = await complete(_Task.COACH, "s", [{"role": "user", "content": "hi"}], settings=settings, http=_helper_http(), usage=_Log())
    assert hard.text == "from the plan"


@pytest.mark.asyncio
async def test_when_the_plan_runs_out_the_helper_takes_over_and_stays_until_the_cooldown_ends(monkeypatch):
    monkeypatch.delenv("SUPERTUTOR_FAKE_LLM", raising=False)
    _helper.clear()
    settings = _LlmSettings(provider="claude_code", helpers=[_HelperConfig(base_url="http://x/v1", model="gemma3")])
    from supertutor.llm import providers

    calls = []

    async def plan(*a, **k):
        calls.append(1)
        raise _Unavailable("usage_limit", "limit")

    monkeypatch.setattr(providers, "call_claude_code", plan)
    out = await complete(_Task.COACH, "s", [{"role": "user", "content": "hi"}], settings=settings, http=_helper_http("study on"), usage=_Log())
    assert out.text == "study on" and _helper.limit_active() and len(calls) == 1
    again = await complete(_Task.COACH, "s", [{"role": "user", "content": "hi"}], settings=settings, http=_helper_http("still on"), usage=_Log())
    assert again.text == "still on" and len(calls) == 1
    _helper.clear()


@pytest.mark.asyncio
async def test_no_helper_means_the_limit_error_is_shown_and_pictures_never_go_to_it(monkeypatch):
    monkeypatch.delenv("SUPERTUTOR_FAKE_LLM", raising=False)
    _helper.clear()
    from supertutor.llm import providers

    monkeypatch.setattr(providers, "call_claude_code", _plan_runs_out)
    with pytest.raises(_Unavailable):
        await complete(_Task.COACH, "s", [{"role": "user", "content": "hi"}], settings=_LlmSettings(provider="claude_code"), usage=_Log())
    with_helper = _LlmSettings(provider="claude_code", helpers=[_HelperConfig(base_url="http://x/v1", model="gemma3")])
    with pytest.raises(_Unavailable):
        await complete(_Task.IMPORT_VISION, "s", [{"role": "user", "content": "hi"}], images=[b"x"], settings=with_helper, http=_helper_http(), usage=_Log())
    _helper.clear()


@pytest.mark.asyncio
async def test_a_dead_helper_falls_through_to_the_next_one_in_the_chain(monkeypatch):
    """Several free tiers back each other up: the first one failing moves to the second, not to an error."""
    monkeypatch.delenv("SUPERTUTOR_FAKE_LLM", raising=False)
    _helper.clear()
    from supertutor.llm import providers

    monkeypatch.setattr(providers, "call_claude_code", _plan_runs_out)
    settings = _LlmSettings(provider="claude_code", helpers=[
        _HelperConfig(id="groq", base_url="http://dead/v1", model="g1"),
        _HelperConfig(id="gemini", base_url="https://x/v1", model="g2"),
    ])

    def route(req):
        if "dead" in str(req.url):
            return httpx.Response(500, text="down")
        return httpx.Response(200, json={"choices": [{"message": {"content": "second helper answered"}}], "model": "g2"})

    out = await complete(_Task.COACH, "s", [{"role": "user", "content": "hi"}], settings=settings, http=httpx.AsyncClient(transport=httpx.MockTransport(route)), usage=_Log())
    assert out.text == "second helper answered" and out.model == "helper:g2"
    _helper.clear()


@pytest.mark.asyncio
@pytest.mark.parametrize("url,key", [("file:///etc/passwd", ""), ("ftp://x/v1", ""), ("not a url", ""), ("http://example.com/v1", "sk-secret-1234567890")])
async def test_unsafe_helper_addresses_are_refused_before_any_request(url, key):
    def never(req):
        raise AssertionError("no request should be made")

    c = httpx.AsyncClient(transport=httpx.MockTransport(never))
    with pytest.raises(_helper.HelperError):
        await _helper.call_helper(c, url, "m", key, "s", [{"role": "user", "content": "hi"}])


def test_a_helper_key_only_goes_to_its_own_preset_host():
    from supertutor.llm import helper as helper_mod

    class Keys:
        def get(self, name):
            return {"groq": "gsk-groq-key-123456", "anthropic": "sk-ant-main-key-1234567890"}.get(name)

    assert helper_mod.key_for(Keys(), "groq", "https://api.groq.com/openai/v1") == "gsk-groq-key-123456"
    assert helper_mod.key_for(Keys(), "groq", "https://evil.example/v1") == ""
    assert helper_mod.key_for(Keys(), "anthropic", "https://api.anthropic.com/v1") == ""  # main keys are never helper keys
    assert helper_mod.key_for(Keys(), None, "https://api.groq.com/openai/v1") == ""
