"""One student session through the real FastAPI app (all routing, validation and auth dependencies),
with the model replaced by SUPERTUTOR_FAKE_LLM canned replies. Only the SQLite file and settings are redirected."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from supertutor import api as sat_router
from supertutor import profile as sat_profile
from supertutor.services import build_services

FIXTURE = Path(__file__).parent / "fixtures" / "history_valid.json"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
QUESTION = {
    "id": "e2e-1", "skill_id": "linear-equations-in-one-variable", "kind": "mcq", "difficulty": "easy",
    "stem_latex": "If $x + 1 = 2$, what is $x$?", "key": "B", "source": "e2e",
    "choices": [{"label": c, "text_latex": f"${i}$"} for i, c in enumerate("ABCD")],
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    from supertutor.server import create_app

    app = create_app(allowed_origins=[])

    monkeypatch.setenv("SUPERTUTOR_FAKE_LLM", "1")
    monkeypatch.setattr(sat_profile, "_profile_path", lambda: tmp_path / "profile.json")
    services = build_services(tmp_path / "sat.db")
    app.dependency_overrides[sat_router.get_services] = lambda: services
    yield TestClient(app, base_url="http://127.0.0.1")
    app.dependency_overrides.pop(sat_router.get_services, None)


def test_a_first_session_from_setup_to_practice(client):
    # first run
    profile = client.get("/api/profile").json()
    assert profile["onboarded"] is False and client.get("/api/llm").json()["provider"] == "claude_code"

    # the question bank (history import was removed from the app)
    assert client.post("/api/bank/import/commit", json={"questions": [QUESTION]}).json() == {"inserted": 1}

    # diagnostic and practice never reveal the key
    diag = client.post("/api/diagnostic").json()
    assert [q["id"] for q in diag["questions"]] == ["e2e-1"] and "key" not in diag["questions"][0]
    nxt = client.post("/api/practice/next", json={"skill_ids": [], "exclude": []}).json()
    assert nxt["id"] == "e2e-1" and "key" not in nxt

    # a wrong answer, then a typeset explanation that is cached on the second request
    wrong = client.post("/api/practice/answer", json={"question_id": "e2e-1", "answer": "A"}).json()
    assert (wrong["correct"], wrong["correct_answer"]) == (False, "B")
    first = client.post("/api/practice/explain", json={"question_id": "e2e-1", "answer": "A"}).json()
    again = client.post("/api/practice/explain", json={"question_id": "e2e-1", "answer": "A"}).json()
    assert "$x = 1$" in first["text"] and (first["cached"], again["cached"]) == (False, True)

    # the study plan asks before using Opus, then is cached
    assert client.post("/api/plan", json={}).status_code == 409
    plan = client.post("/api/plan", json={"confirmed": True}).json()
    assert plan["focus"][0]["skill_id"] == "circles"
    assert client.post("/api/plan", json={}).json() == plan

    # usage shows which models did the work
    assert {"fake-fast", "fake-deep"} <= set(client.get("/api/usage").json())

    # setup finished
    client.post("/api/profile", json={"onboarded": True, "source": "compass"})
    assert client.get("/api/profile").json()["onboarded"] is True


