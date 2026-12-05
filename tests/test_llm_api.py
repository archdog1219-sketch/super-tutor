"""Settings endpoints for choosing the AI service and handling API keys."""

import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest

from supertutor import llm_api
from supertutor.llm import settings as llm_settings
from supertutor.llm.secrets import SecretStore
from supertutor.llm.status import ClaudeStatus

KEY = "sk-test-1234567890abcdefghijklmnop"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_settings, "_path", lambda: tmp_path / "llm.json")
    monkeypatch.setattr(llm_api, "check_claude_code", lambda: ClaudeStatus(True, True, "Signed in to Claude Code."))
    monkeypatch.setattr(llm_api, "check_subscription", lambda pid: ClaudeStatus(False, False, f"{pid} is not installed."))
    secrets = SecretStore(tmp_path, env={}, keyring_backend=None)
    holder = {"handler": lambda req: httpx.Response(200, json={})}
    app = FastAPI()
    app.include_router(llm_api.router, prefix="/api")
    app.dependency_overrides[llm_api.get_secrets] = lambda: secrets
    app.dependency_overrides[llm_api.get_http] = lambda: httpx.AsyncClient(transport=httpx.MockTransport(lambda r: holder["handler"](r)))
    return TestClient(app, base_url="http://127.0.0.1"), secrets, holder


def test_lists_the_launch_providers_with_defaults_and_key_status(env):
    client, *_ = env
    data = client.get("/api/llm").json()
    assert data["provider"] == "claude_code" and data["pin_tier"] is None
    ids = [p["id"] for p in data["providers"]]
    assert ids == ["claude_code", "chatgpt_cli", "grok_cli", "anthropic", "openai", "gemini"]
    openai = next(p for p in data["providers"] if p["id"] == "openai")
    assert openai["needs_key"] and openai["key"] == {"set": False, "source": None, "hint": None}
    assert set(openai["models"]) == {"fast", "balanced", "deep"} and openai["label"] and openai["key_help"]
    assert data["claude"]["logged_in"] is True


def test_provider_models_and_pinning_are_saved(env):
    client, *_ = env
    r = client.put("/api/llm", json={"provider": "gemini", "models": {"gemini": {"fast": "my-flash"}}, "pin_tier": "fast"})
    assert r.status_code == 200
    got = client.get("/api/llm").json()
    assert got["provider"] == "gemini" and got["pin_tier"] == "fast"
    gem = next(p for p in got["providers"] if p["id"] == "gemini")
    assert gem["models"]["fast"] == "my-flash" and gem["models"]["deep"] == gem["defaults"]["deep"]


@pytest.mark.parametrize("body", [
    {"provider": "nonsense"}, {"pin_tier": "ultra"}, {"models": {"gemini": {"fast": "has space"}}},
    {"models": {"nope": {"fast": "x"}}}, {"models": {"gemini": {"turbo": "x"}}}, {"models": {"gemini": {"fast": "x" * 200}}},
])
def test_bad_settings_are_refused(env, body):
    client, *_ = env
    assert client.put("/api/llm", json=body).status_code == 422


def test_a_key_is_stored_and_never_sent_back(env):
    client, secrets, _ = env
    r = client.put("/api/llm/key", json={"provider": "openai", "key": KEY})
    assert r.status_code == 200 and r.json() == {"set": True, "source": "file", "hint": "…mnop"}
    assert secrets.get("openai") == KEY
    for text in (r.text, client.get("/api/llm").text):
        assert KEY not in text
    assert next(p for p in client.get("/api/llm").json()["providers"] if p["id"] == "openai")["key"]["set"] is True


def test_a_bad_key_is_refused_without_repeating_it(env):
    client, secrets, _ = env
    bad = "not a key because it has spaces in it"
    r = client.put("/api/llm/key", json={"provider": "openai", "key": bad})
    assert r.status_code == 422 and bad not in r.text and secrets.get("openai") is None
    assert client.put("/api/llm/key", json={"provider": "claude_code", "key": KEY}).status_code == 422


def test_a_key_can_be_removed(env):
    client, secrets, _ = env
    client.put("/api/llm/key", json={"provider": "gemini", "key": KEY})
    assert client.delete("/api/llm/key/gemini").status_code == 200 and secrets.get("gemini") is None
    assert client.delete("/api/llm/key/nonsense").status_code == 422


def test_test_connection_uses_the_chosen_provider_without_changing_settings(env, monkeypatch):
    client, secrets, holder = env
    monkeypatch.delenv("SUPERTUTOR_FAKE_LLM", raising=False)
    secrets.set("openai", KEY)
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}], "usage": {"prompt_tokens": 3, "completion_tokens": 1}})

    holder["handler"] = handler
    r = client.post("/api/llm/test", json={"provider": "openai"})
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["model"]
    assert seen[0].url.host == "api.openai.com" and client.get("/api/llm").json()["provider"] == "claude_code"


def test_test_connection_explains_a_rejected_key_without_the_key(env, monkeypatch):
    client, secrets, holder = env
    monkeypatch.delenv("SUPERTUTOR_FAKE_LLM", raising=False)
    secrets.set("gemini", KEY)
    holder["handler"] = lambda req: httpx.Response(403, json={"error": {"message": f"key {KEY} invalid"}})
    r = client.post("/api/llm/test", json={"provider": "gemini"})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "invalid_key" and KEY not in r.text


def test_test_connection_without_a_key_says_to_add_one(env, monkeypatch):
    client, *_ = env
    monkeypatch.delenv("SUPERTUTOR_FAKE_LLM", raising=False)
    r = client.post("/api/llm/test", json={"provider": "anthropic"})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "not_configured"


def test_model_lists_come_from_the_provider_and_are_sorted(env):
    client, secrets, holder = env
    secrets.set("openai", KEY)
    secrets.set("gemini", KEY)
    secrets.set("anthropic", KEY)
    holder["handler"] = lambda r: httpx.Response(200, json={"data": [{"id": "gpt-5"}, {"id": "gpt-5-mini"}, {"id": "text-embedding-3-small"}, {"id": "dall-e-3"}]})
    assert client.get("/api/llm/models", params={"provider": "openai"}).json()["models"] == ["gpt-5", "gpt-5-mini"]
    holder["handler"] = lambda r: httpx.Response(200, json={"models": [
        {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/embedding-001", "supportedGenerationMethods": ["embedContent"]}]})
    assert client.get("/api/llm/models", params={"provider": "gemini"}).json()["models"] == ["gemini-2.5-pro"]
    holder["handler"] = lambda r: httpx.Response(200, json={"data": [{"id": "claude-sonnet-5-5"}, {"id": "claude-haiku-5-5"}]})
    assert client.get("/api/llm/models", params={"provider": "anthropic"}).json()["models"] == ["claude-haiku-5-5", "claude-sonnet-5-5"]


def test_model_list_needs_a_key_and_claude_code_lists_its_aliases(env):
    client, *_ = env
    r = client.get("/api/llm/models", params={"provider": "openai"})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "not_configured"
    assert client.get("/api/llm/models", params={"provider": "claude_code"}).json()["models"] == ["haiku", "sonnet", "opus"]
    assert client.get("/api/llm/models", params={"provider": "x"}).status_code == 422


# ---- detecting what the student already has -------------------------------------------------------------------

def test_first_run_picks_the_claude_subscription_when_claude_code_is_signed_in(env, tmp_path):
    client, *_ = env
    data = client.get("/api/llm").json()
    assert data["found"] == ["claude_code"] and data["recommended"] == "claude_code" and data["provider"] == "claude_code"


def test_first_run_picks_a_provider_whose_key_is_already_on_the_computer(env, monkeypatch, tmp_path):
    client, secrets, _ = env
    monkeypatch.setattr(llm_api, "check_claude_code", lambda: ClaudeStatus(False, False, "Claude Code is not installed."))
    secrets.set("openai", KEY)
    data = client.get("/api/llm").json()
    assert data["found"] == ["openai"] and data["provider"] == "openai"
    assert (tmp_path / "llm.json").exists()


def test_a_signed_in_claude_is_preferred_over_stored_keys(env):
    client, secrets, _ = env
    secrets.set("gemini", KEY)
    data = client.get("/api/llm").json()
    assert data["found"] == ["claude_code", "gemini"] and data["recommended"] == "claude_code"


def test_nothing_found_means_no_recommendation_and_the_default_stays(env, monkeypatch):
    client, *_ = env
    monkeypatch.setattr(llm_api, "check_claude_code", lambda: ClaudeStatus(True, False, "Not signed in."))
    data = client.get("/api/llm").json()
    assert data["found"] == [] and data["recommended"] is None and data["provider"] == "claude_code"


def test_the_students_own_choice_is_never_overridden_by_detection(env):
    client, secrets, _ = env
    client.put("/api/llm", json={"provider": "gemini"})
    secrets.set("openai", KEY)
    assert client.get("/api/llm").json()["provider"] == "gemini"


def test_chatgpt_and_grok_subscriptions_are_choices_with_their_sign_in_status(env, monkeypatch):
    client, *_ = env
    monkeypatch.setattr(llm_api, "check_subscription", lambda pid: ClaudeStatus(True, pid == "chatgpt_cli", "Signed in with your ChatGPT account." if pid == "chatgpt_cli" else "Not signed in."))
    data = client.get("/api/llm").json()
    chatgpt = next(p for p in data["providers"] if p["id"] == "chatgpt_cli")
    assert chatgpt["needs_key"] is False and "subscription" in chatgpt["label"] and chatgpt["models"] == {"fast": "default", "balanced": "default", "deep": "default"}
    assert data["subscriptions"]["chatgpt_cli"]["logged_in"] is True and data["subscriptions"]["grok_cli"]["logged_in"] is False
    assert "chatgpt_cli" in data["found"] and "grok_cli" not in data["found"]
    assert client.put("/api/llm", json={"provider": "chatgpt_cli"}).json()["provider"] == "chatgpt_cli"
    assert client.put("/api/llm/key", json={"provider": "grok_cli", "key": KEY}).status_code == 422     # subscriptions use no key


# ---- helper model --------------------------------------------------------------------------------------------

def test_helper_is_saved_with_its_key_kept_out_of_the_settings_and_the_page(env):
    client, secrets, _ = env
    r = client.put("/api/llm", json={"add_helper": {"id": "ollama", "base_url": "http://localhost:11434/v1", "model": "gemma3:4b"}})
    assert r.json()["helpers"] == [{"id": "ollama", "base_url": "http://localhost:11434/v1", "model": "gemma3:4b", "key": {"set": False, "source": None, "hint": None}}]
    assert client.put("/api/llm/key", json={"provider": "ollama", "key": KEY}).status_code == 200
    got = client.get("/api/llm").json()["helpers"][0]
    assert got["key"]["set"] is True and KEY not in json.dumps(client.get("/api/llm").json())
    assert KEY not in llm_settings._path().read_text()
    client.put("/api/llm", json={"remove_helper": "ollama"})
    assert client.get("/api/llm").json()["helpers"] == [] and secrets.get("ollama") is None


def test_several_helpers_form_an_ordered_fallback_chain(env):
    client, _, _ = env
    for hid, model in (("groq", "g1"), ("gemini", "g2"), ("nvidia", "g3")):
        client.put("/api/llm", json={"add_helper": {"id": hid, "base_url": f"https://{hid}.example/v1", "model": model}})
    r = client.get("/api/llm").json()
    assert [h["id"] for h in r["helpers"]] == ["groq", "gemini", "nvidia"]
    client.put("/api/llm", json={"move_helper_up": "nvidia"})
    assert [h["id"] for h in client.get("/api/llm").json()["helpers"]] == ["groq", "nvidia", "gemini"]
    client.put("/api/llm", json={"move_helper_up": "nvidia"})
    client.put("/api/llm", json={"move_helper_up": "nvidia"})  # already first: no change
    assert [h["id"] for h in client.get("/api/llm").json()["helpers"]] == ["nvidia", "groq", "gemini"]
    assert client.put("/api/llm", json={"add_helper": {"id": "custom", "base_url": "http://remote.example/v1", "model": "m"}}).status_code == 422
    client.put("/api/llm", json={"remove_helper": "gemini"})
    assert [h["id"] for h in client.get("/api/llm").json()["helpers"]] == ["nvidia", "groq"]


def test_helper_presets_and_connection_test(env):
    client, _, holder = env
    assert {"ollama", "gemini", "groq", "nvidia"} <= {p["id"] for p in client.get("/api/llm/helper/presets").json()["presets"]}
    holder["handler"] = lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}], "model": "gemma3"})
    assert client.post("/api/llm/helper/test", json={"base_url": "http://x/v1", "model": "m"}).json() == {"ok": True, "model": "gemma3"}
    holder["handler"] = lambda req: httpx.Response(500, text="down")
    r = client.post("/api/llm/helper/test", json={"base_url": "http://x/v1", "model": "m"})
    assert r.status_code == 502 and "error" in r.json()["detail"]["hint"]


def test_plan_status_reports_a_limit(env):
    from supertutor.llm import helper

    client, *_ = env
    helper.clear()
    assert client.get("/api/llm/plan-status").json()["limit_active"] is False
    helper.mark_limit()
    got = client.get("/api/llm/plan-status").json()
    helper.clear()
    assert got["limit_active"] is True and got["seconds_left"] > 0


def test_removing_the_gemini_helper_keeps_the_main_gemini_key_and_bad_helper_urls_are_refused(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from supertutor.server import create_app

    monkeypatch.setenv("SUPERTUTOR_HOME", str(tmp_path))
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.fail.Keyring")
    client = TestClient(create_app(webui_dir=None), base_url="http://127.0.0.1")
    assert client.put("/api/llm/key", json={"provider": "gemini", "key": "AIza-main-gemini-key-000000"}).status_code == 200
    gem = {"id": "gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gemini-2.5-flash-lite"}
    assert client.put("/api/llm", json={"add_helper": gem}).status_code == 200
    assert client.put("/api/llm", json={"remove_helper": "gemini"}).status_code == 200
    assert next(p for p in client.get("/api/llm").json()["providers"] if p["id"] == "gemini")["key"]["set"]
    bad = client.put("/api/llm", json={"add_helper": {"id": "groq", "base_url": "https://[api.groq.com/v1", "model": "m"}})
    assert bad.status_code == 422


def test_a_helper_address_with_control_characters_is_refused(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from supertutor.server import create_app

    monkeypatch.setenv("SUPERTUTOR_HOME", str(tmp_path))
    client = TestClient(create_app(webui_dir=None), base_url="http://127.0.0.1")
    bad = client.put("/api/llm", json={"add_helper": {"id": "custom", "base_url": "https://x.example/v1\u0000", "model": "m"}})
    assert bad.status_code == 422


def test_the_saved_custom_key_is_never_sent_to_an_address_typed_only_for_a_test(env):
    client, secrets, holder = env
    client.put("/api/llm", json={"add_helper": {"id": "custom", "base_url": "https://mine.example/v1", "model": "m"}})
    client.put("/api/llm/key", json={"provider": "custom", "key": "custom-key-0123456789abcdef"})
    sent: list[str | None] = []

    async def fake_call(http, base_url, model, key, system, messages):
        sent.append(key)
        from supertutor.llm.types import Completion
        return Completion("OK", model, 1, 1)

    import supertutor.llm.helper as helper_mod
    original = helper_mod.call_helper
    helper_mod.call_helper = fake_call
    try:
        client.post("/api/llm/helper/test", json={"id": "custom", "base_url": "https://other.example/v1", "model": "m"})
        client.post("/api/llm/helper/test", json={"id": "custom", "base_url": "https://mine.example/v1", "model": "m"})
    finally:
        helper_mod.call_helper = original
    assert sent == ["", "custom-key-0123456789abcdef"]


def test_the_gemini_helper_has_its_own_key_slot_and_a_refused_helper_saves_no_key(env):
    client, secrets, _ = env
    client.put("/api/llm/key", json={"provider": "gemini", "key": "AIza-main-key-0000000000000"})
    gem = {"id": "gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "g", "key": "AIza-helper-key-999999999999"}
    assert client.put("/api/llm", json={"add_helper": gem}).status_code == 200
    assert secrets.get("gemini") == "AIza-main-key-0000000000000" and secrets.get("helper-gemini") == "AIza-helper-key-999999999999"
    client.put("/api/llm", json={"remove_helper": "gemini"})
    assert secrets.get("gemini") == "AIza-main-key-0000000000000" and secrets.get("helper-gemini") is None
    refused = {"id": "groq", "base_url": "http://remote.example/v1", "model": "m", "key": "gsk-should-not-be-saved-123"}
    assert client.put("/api/llm", json={"add_helper": refused}).status_code == 422 and secrets.get("groq") is None


def test_a_custom_helper_moved_to_another_server_does_not_take_its_old_key_along(env):
    client, secrets, _ = env
    client.put("/api/llm", json={"add_helper": {"id": "custom", "base_url": "https://mine.example/v1", "model": "m", "key": "custom-key-0123456789abcdef"}})
    client.put("/api/llm", json={"add_helper": {"id": "custom", "base_url": "https://mine.example/v1", "model": "m2"}})
    assert secrets.get("custom") == "custom-key-0123456789abcdef"  # same server: the key stays
    client.put("/api/llm", json={"add_helper": {"id": "custom", "base_url": "https://other.example/v1", "model": "m"}})
    assert secrets.get("custom") is None


def test_test_connection_checks_the_provider_even_when_a_helper_would_answer(env, monkeypatch):
    client, secrets, holder = env
    monkeypatch.delenv("SUPERTUTOR_FAKE_LLM", raising=False)
    client.put("/api/llm", json={"add_helper": {"id": "ollama", "base_url": "http://localhost:11434/v1", "model": "m"}})
    secrets.set("gemini", KEY)
    holder["handler"] = lambda req: httpx.Response(403, json={"error": {"message": "bad key"}}) if "googleapis" in str(req.url) else httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}], "model": "m"})
    r = client.post("/api/llm/test", json={"provider": "gemini"})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "invalid_key"


def test_a_gemini_helper_from_before_its_own_key_slot_still_uses_the_main_gemini_key():
    from supertutor.llm import helper

    class S(dict):
        def get(self, k):
            return dict.get(self, k)

    url = "https://generativelanguage.googleapis.com/v1beta/openai"
    assert helper.key_for(S(gemini="main"), "gemini", url) == "main"
    assert helper.key_for(S(gemini="main", **{"helper-gemini": "own"}), "gemini", url) == "own"
    assert helper.key_for(S(gemini="main"), "groq", "https://api.groq.com/openai/v1") == ""


def test_an_old_gemini_helper_using_the_main_key_is_shown_as_having_one(env):
    client, secrets, _ = env
    client.put("/api/llm/key", json={"provider": "gemini", "key": "AIza-main-key-0000000000000"})
    client.put("/api/llm", json={"add_helper": {"id": "gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "g"}})
    row = next(h for h in client.get("/api/llm").json()["helpers"] if h["id"] == "gemini")
    assert row["key"]["set"] is True and "AIza-main-key" not in str(row)
