"""The local server must only answer the app's own page, not other websites or other computers."""

from fastapi.testclient import TestClient
import pytest

from supertutor import api
from supertutor.llm.secrets import SecretStore
from supertutor.server import create_app

UI = "http://127.0.0.1:18802"


@pytest.fixture
def client(tmp_path):
    app = create_app(allowed_origins=[UI, "http://localhost:18802"])
    from supertutor import llm_api
    from supertutor.services import build_services

    services = build_services(tmp_path / "t.db")
    app.dependency_overrides[api.get_services] = lambda: services
    app.dependency_overrides[llm_api.get_secrets] = lambda: SecretStore(tmp_path, env={}, keyring_backend=None)
    return TestClient(app, base_url="http://127.0.0.1:18801")


def test_health_and_the_api_are_mounted_under_api(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/profile").status_code == 200 and client.get("/api/llm").status_code == 200
    assert client.get("/docs").status_code == 404 and client.get("/openapi.json").status_code == 404


def test_other_websites_cannot_make_changes(client):
    for origin in ("https://evil.example", "http://127.0.0.1:9999", "null"):
        r = client.put("/api/llm/key", json={"provider": "openai", "key": "k" * 30}, headers={"Origin": origin})
        assert r.status_code == 403, origin
    assert client.get("/api/llm").json()["providers"][2]["key"]["set"] is False


def test_the_apps_own_page_can_make_changes(client):
    r = client.put("/api/llm/key", json={"provider": "openai", "key": "k" * 30}, headers={"Origin": UI})
    assert r.status_code == 200


def test_tools_without_an_origin_header_still_work(client):
    assert client.post("/api/profile", json={"onboarded": True}).status_code == 200


def test_a_request_aimed_at_another_host_name_is_refused(client):
    """DNS rebinding: a hostile page can make its own name point at 127.0.0.1."""
    r = client.get("/api/profile", headers={"Host": "evil.example:18801"})
    assert r.status_code == 421


def test_cross_origin_reads_are_not_allowed_by_the_browser_policy(client):
    ok = client.options("/api/profile", headers={"Origin": UI, "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == UI
    bad = client.options("/api/profile", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers
    plain = client.get("/api/profile", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in plain.headers


def test_a_saved_key_is_never_in_any_response(client):
    key = "sk-test-1234567890abcdefghijklmnop"
    client.put("/api/llm/key", json={"provider": "openai", "key": key})
    for path in ("/api/llm", "/api/profile", "/api/usage", "/health"):
        assert key not in client.get(path).text
