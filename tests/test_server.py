"""The local server must only answer the app's own page, not other websites or other computers."""

from fastapi.testclient import TestClient
import pytest

from supertutor import api
from supertutor.llm.secrets import SecretStore
from supertutor.server import create_app

UI = "http://127.0.0.1:18802"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr("supertutor.server._default_webui", lambda: None)  # API only, even if web/out was built locally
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


# ---- serving the app's own pages -------------------------------------------------------------------------------

@pytest.fixture
def with_ui(tmp_path):
    ui = tmp_path / "webui"
    (ui / "practice").mkdir(parents=True)
    (ui / "index.html").write_text("<html>home</html>")
    (ui / "practice" / "index.html").write_text("<html>practice</html>")
    (tmp_path / "outside.txt").write_text("not a page")      # beside the pages folder, not inside it
    app = create_app(allowed_origins=[], webui_dir=ui)
    from supertutor import llm_api
    from supertutor.llm.secrets import SecretStore

    app.dependency_overrides[llm_api.get_secrets] = lambda: SecretStore(tmp_path, env={}, keyring_backend=None)
    return TestClient(app, base_url="http://127.0.0.1:18801")


def test_the_built_pages_are_served_from_the_same_address_as_the_api(with_ui):
    assert with_ui.get("/").text == "<html>home</html>"
    assert with_ui.get("/practice/").text == "<html>practice</html>"
    assert with_ui.get("/api/profile").status_code == 200 and with_ui.get("/health").json() == {"status": "ok"}


def test_the_pages_never_serve_files_outside_the_folder(with_ui):
    for path in ("/../outside.txt", "/%2e%2e/outside.txt", "/..%2foutside.txt", "/practice/../../outside.txt", "/%2e%2e%2foutside.txt"):
        assert "not a page" not in with_ui.get(path).text, path


def test_the_apps_own_origin_may_make_changes_without_being_listed(with_ui):
    key = {"provider": "openai", "key": "k" * 30}
    ok = with_ui.put("/api/llm/key", json=key, headers={"Origin": "http://127.0.0.1:18801"})
    assert ok.status_code == 200
    other_port = with_ui.put("/api/llm/key", json=key, headers={"Origin": "http://127.0.0.1:9999"})
    assert other_port.status_code == 403
    https = with_ui.put("/api/llm/key", json=key, headers={"Origin": "https://127.0.0.1:18801"})
    assert https.status_code == 403


def test_without_a_pages_folder_the_server_is_api_only(client):
    assert client.get("/").status_code == 404


def test_no_dev_origin_is_trusted_by_default_and_pages_cannot_be_framed():
    from fastapi.testclient import TestClient

    client = TestClient(create_app(webui_dir=None), base_url="http://127.0.0.1")
    blocked = client.put("/api/llm", json={}, headers={"origin": "http://localhost:3000"})
    assert blocked.status_code == 403
    ok = client.get("/health")
    assert ok.headers["x-frame-options"] == "SAMEORIGIN" and "frame-ancestors 'self'" in ok.headers["content-security-policy"]
    assert client.get("/health", headers={"host": "[evil.example]"}).status_code == 421
