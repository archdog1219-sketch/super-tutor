"""Settings for choosing the AI service, and for keeping API keys safe."""

from __future__ import annotations

from urllib.parse import urlsplit

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
import httpx
from pydantic import BaseModel, Field

from supertutor import paths
from supertutor.llm import client as llm_client
from supertutor.llm import helper as helper_mod
from supertutor.llm.secrets import ENV_NAMES, InvalidKey, SecretStore, redact
from supertutor.llm.settings import PROVIDERS, HelperConfig, LlmSettings, load_settings, model_for, save_settings, settings_exist
from supertutor.llm.status import check_claude_code, check_subscription
from supertutor.llm.types import TIERS, DeepNotConfirmed, LlmUnavailable, Task

router = APIRouter(prefix="/llm", tags=["llm"])


def get_secrets() -> SecretStore:
    return SecretStore(paths.data_dir())


def get_http():
    return httpx.AsyncClient(timeout=30)


def _error(status: int, code: str, hint: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "hint": hint})


def _unavailable(exc: LlmUnavailable) -> HTTPException:
    return _error(503, exc.reason, exc.hint)


def _subscriptions() -> dict[str, Any]:
    out = {}
    for pid in ("chatgpt_cli", "grok_cli"):
        st = check_subscription(pid)
        out[pid] = {"installed": st.installed, "logged_in": st.logged_in, "detail": st.detail}
    return out


def _found(secrets: SecretStore, claude_signed_in: bool, subs: dict[str, Any] | None = None) -> list[str]:
    """What the student already has on this computer: signed-in subscriptions, and any API keys already saved."""
    keys = [pid for pid in ("gemini", "openai", "anthropic") if secrets.status(pid)["set"]]
    subscriptions = [pid for pid, st in (subs or {}).items() if st["installed"] and st["logged_in"]]
    return (["claude_code"] if claude_signed_in else []) + subscriptions + keys


def _payload(settings: LlmSettings, secrets: SecretStore) -> dict[str, Any]:
    status = check_claude_code()
    subs = _subscriptions()
    found = _found(secrets, status.logged_in, subs)
    return {
        "found": found,
        "recommended": found[0] if found else None,
        "provider": settings.provider,
        "pin_tier": settings.pin_tier,
        "helpers": [{"id": cfg.id, "base_url": cfg.base_url, "model": cfg.model, "key": _helper_key_status(secrets, cfg.id, cfg.base_url)} for cfg in settings.helpers],
        "providers": [
            {
                "id": info.id, "label": info.label, "needs_key": info.needs_key, "key_help": info.key_help,
                "defaults": info.defaults, "models": {t: model_for(settings, t, info.id) for t in TIERS},
                "key": secrets.status(info.id) if info.needs_key else {"set": False, "source": None, "hint": None},
            }
            for info in PROVIDERS.values()
        ],
        "claude": {"installed": status.installed, "logged_in": status.logged_in, "detail": status.detail},
        "subscriptions": {"claude_code": {"installed": status.installed, "logged_in": status.logged_in, "detail": status.detail}, **subs},
    }



def _helper_key_status(secrets: SecretStore, helper_id: str, base_url: str) -> dict:
    own = secrets.status(helper_mod.key_name(helper_id))
    # an older Gemini helper uses the main Gemini key (see helper.key_for), so show that one rather than "no key"
    if helper_id == "gemini" and not own.get("set") and helper_mod.key_for(secrets, helper_id, base_url):
        return secrets.status("gemini")
    return own


@router.get("")
async def get_llm(secrets: SecretStore = Depends(get_secrets)):
    settings = load_settings()
    if not settings_exist():
        # First run: start on whatever the student already has, so setup is one click. Their later choices always win.
        found = _found(secrets, check_claude_code().logged_in, _subscriptions())
        if found:
            settings.provider = found[0]
            save_settings(settings)
    return _payload(settings, secrets)


class HelperIn(BaseModel):
    id: str
    base_url: str
    model: str
    key: str | None = Field(default=None, max_length=2000)  #: saved only once the address has been accepted


class SettingsBody(BaseModel):
    provider: str | None = None
    models: dict[str, dict[str, str]] | None = None
    pin_tier: str | None = None
    clear_pin: bool = False
    add_helper: HelperIn | None = None
    remove_helper: str | None = None
    move_helper_up: str | None = None


@router.put("")
async def put_llm(body: SettingsBody, secrets: SecretStore = Depends(get_secrets)):
    settings = load_settings()
    if body.provider is not None:
        if body.provider not in PROVIDERS:
            raise _error(422, "unknown_provider", "That AI service isn't one of the choices.")
        settings.provider = body.provider
    if body.pin_tier is not None:
        if body.pin_tier not in TIERS:
            raise _error(422, "unknown_tier", "Choose fast, balanced or deep.")
        settings.pin_tier = body.pin_tier  # type: ignore[assignment]
    if body.clear_pin:
        settings.pin_tier = None
    if body.add_helper is not None:
        hid = body.add_helper.id.strip() or "custom"
        if hid not in helper_mod.PRESET_IDS:
            raise _error(422, "unknown_helper", "That helper isn't one of the choices.")
        cfg = HelperConfig(id=hid, base_url=body.add_helper.base_url.strip(), model=body.add_helper.model.strip())
        try:
            parts = urlsplit(cfg.base_url)
            ok = parts.scheme in ("http", "https") and bool(parts.hostname) and not any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in cfg.base_url)
        except ValueError:
            ok = False
        if not ok:
            raise _error(422, "bad_helper_url", "The helper's server address must be a full http:// or https:// address.")
        if parts.scheme == "http" and parts.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise _error(422, "bad_helper_url", "Use an https:// address. Plain http:// is only allowed for a server on this computer.")
        old = next((h for h in settings.helpers if h.id == hid), None)
        if old is not None and not helper_mod.same_host(old.base_url, cfg.base_url):
            secrets.delete(helper_mod.key_name(hid))  # a key was given for one server; never carry it to another
        if (body.add_helper.key or "").strip():
            try:
                secrets.set(helper_mod.key_name(hid), body.add_helper.key)
            except InvalidKey as exc:
                raise _error(422, "invalid_key", str(exc)) from None
        llm_client._helper_resting_until.pop(hid, None)  # a re-added helper gets a fresh try
        settings.helpers = [h for h in settings.helpers if h.id != hid] + [cfg]
    if body.remove_helper is not None:
        settings.helpers = [h for h in settings.helpers if h.id != body.remove_helper]
        if body.remove_helper in helper_mod.PRESET_IDS:
            secrets.delete(helper_mod.key_name(body.remove_helper))  # the helper's own slot; never a main provider's key
    if body.move_helper_up is not None:
        ids = [h.id for h in settings.helpers]
        if body.move_helper_up in ids and (i := ids.index(body.move_helper_up)) > 0:
            settings.helpers[i - 1], settings.helpers[i] = settings.helpers[i], settings.helpers[i - 1]
    for provider, tiers in (body.models or {}).items():
        if provider not in PROVIDERS:
            raise _error(422, "unknown_provider", "That AI service isn't one of the choices.")
        for tier, model in tiers.items():
            if tier not in TIERS:
                raise _error(422, "unknown_tier", "Choose fast, balanced or deep.")
            model = model.strip()
            if not model or len(model) > 100 or any(ch.isspace() for ch in model):
                raise _error(422, "bad_model", "A model name has no spaces and is at most 100 characters.")
            settings.models.setdefault(provider, {})[tier] = model
    save_settings(settings)
    return _payload(settings, secrets)


class KeyBody(BaseModel):
    provider: str
    key: str = Field(max_length=2000)


@router.put("/key")
async def put_key(body: KeyBody, secrets: SecretStore = Depends(get_secrets)):
    if body.provider not in ENV_NAMES:
        raise _error(422, "no_key_needed", "That choice doesn't use an API key.")
    try:
        secrets.set(body.provider, body.key)
    except InvalidKey as exc:
        raise _error(422, "invalid_key", str(exc)) from None  # never chain: the message must not carry the key
    return secrets.status(body.provider)


@router.delete("/key/{provider}")
async def delete_key(provider: str, secrets: SecretStore = Depends(get_secrets)):
    if provider not in ENV_NAMES:
        raise _error(422, "no_key_needed", "That choice doesn't use an API key.")
    secrets.delete(provider)
    return secrets.status(provider)


@router.get("/helper/presets")
async def helper_presets():
    return {"presets": helper_mod.PRESETS}


@router.get("/plan-status")
async def plan_status():
    """Is the student's AI plan out, and is a free helper standing in?"""
    return {"limit_active": helper_mod.limit_active(), "seconds_left": helper_mod.seconds_left(), "helper_set": bool(load_settings().helpers)}


class HelperTestBody(BaseModel):
    base_url: str
    model: str
    id: str | None = None  #: when set, test with that preset's already-saved key
    key: str | None = Field(default=None, max_length=400)  #: a key typed but not saved yet; used for this one request only


@router.post("/helper/test")
async def helper_test(body: HelperTestBody, secrets: SecretStore = Depends(get_secrets), http: httpx.AsyncClient = Depends(get_http)):
    """One tiny request to find out whether the helper works. Saves nothing."""
    key = (body.key or "").strip()
    if not key and body.id == "custom":
        # The saved custom key only goes to the saved custom server, never to an address typed just for a test.
        saved = next((h for h in load_settings().helpers if h.id == "custom"), None)
        same = saved is not None and helper_mod.same_host(saved.base_url, body.base_url)
        key = (secrets.get("custom") or "") if same else ""
    elif not key:
        key = helper_mod.key_for(secrets, body.id, body.base_url)
    try:
        done = await helper_mod.call_helper(http, body.base_url, body.model, key, "Reply with the single word OK.", [{"role": "user", "content": "Say OK."}])
    except helper_mod.HelperError as exc:
        raise _error(502, "helper_failed", str(exc)) from exc
    finally:
        await http.aclose()
    llm_client._helper_resting_until.pop(body.id or "", None)  # it works now, so stop skipping it
    return {"ok": True, "model": done.model}


class TestBody(BaseModel):
    provider: str | None = None


@router.post("/test")
async def test_connection(body: TestBody, secrets: SecretStore = Depends(get_secrets), http: httpx.AsyncClient = Depends(get_http)):
    """Make one tiny request on the fast tier, to find out whether the key and model work. Saves nothing."""
    settings = load_settings()
    if body.provider:
        if body.provider not in PROVIDERS:
            raise _error(422, "unknown_provider", "That AI service isn't one of the choices.")
        settings.provider = body.provider
    settings.pin_tier = "fast"
    settings.helpers = []  # test the provider itself: a helper answering would say "Working" for a bad key
    try:
        done = await llm_client.complete(
            Task.EXPLAIN, "Reply with the single word OK.", [{"role": "user", "content": "Say OK."}],
            settings=settings, secrets=secrets, http=http, usage=_NoUsage(),
        )
    except LlmUnavailable as exc:
        raise _unavailable(exc) from exc
    except DeepNotConfirmed as exc:  # cannot happen on the fast tier
        raise _error(409, "deep_confirmation_required", "Confirm to continue.") from exc
    finally:
        await http.aclose()
    return {"ok": True, "model": done.model}


class _NoUsage:
    def add(self, *args: Any) -> None:
        """A connection test is not study usage."""


@router.get("/models")
async def list_models(provider: str = Query(...), secrets: SecretStore = Depends(get_secrets), http: httpx.AsyncClient = Depends(get_http)):
    if provider not in PROVIDERS:
        raise _error(422, "unknown_provider", "That AI service isn't one of the choices.")
    info = PROVIDERS[provider]
    if not info.needs_key:
        return {"models": list(info.defaults.values())}
    key = secrets.get(provider)
    if not key:
        raise _error(503, "not_configured", f"Add your {info.label} key first, then the app can list its models.")
    try:
        if provider == "openai":
            r = await http.get("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {key}"})
        elif provider == "anthropic":
            r = await http.get("https://api.anthropic.com/v1/models", headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
        else:
            r = await http.get("https://generativelanguage.googleapis.com/v1beta/models", headers={"x-goog-api-key": key})
    except httpx.TransportError:
        raise _error(503, "network", f"Couldn't reach {info.label}. Check your internet connection.") from None
    finally:
        await http.aclose()
    if r.status_code in (401, 403) or (r.status_code == 400 and "api key" in r.text.lower().replace("_", " ")):
        raise _error(503, "invalid_key", f"{info.label} rejected the API key. Check it in Settings.")
    if r.status_code >= 400:
        raise _error(503, "other", redact(f"{info.label} had a problem (HTTP {r.status_code}).", key))
    data = r.json()
    if provider == "gemini":
        names = [m["name"].removeprefix("models/") for m in data.get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])]
    elif provider == "openai":
        names = [m["id"] for m in data.get("data", []) if m["id"].startswith(("gpt-", "o1", "o3", "o4", "chatgpt"))]
    else:
        names = [m["id"] for m in data.get("data", [])]
    return {"models": sorted(names)}
