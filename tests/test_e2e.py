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
    yield TestClient(app)
    app.dependency_overrides.pop(sat_router.get_services, None)


def test_a_first_session_from_setup_to_whiteboard(client):
    # first run
    profile = client.get("/api/profile").json()
    assert profile["onboarded"] is False and client.get("/api/llm").json()["provider"] == "claude_code"

    # import history pasted back from Claude in Chrome, then the question bank
    prompt = client.get("/api/handoff-prompt", params={"source": "compass"}).json()["prompt"]
    assert "Homework" in prompt
    history = FIXTURE.read_text()
    preview = client.post("/api/history/preview", json={"text": history}).json()
    assert preview["ok"] and preview["preview"]["total"] == 3
    assert client.post("/api/history/commit", json={"text": history}).json() == {"inserted": 3}
    assert client.post("/api/bank/import/commit", json={"questions": [QUESTION]}).json() == {"inserted": 1}

    # the skill map reflects the imported misses (the missed Circles question)
    skills = {s["id"]: s for s in client.get("/api/skillmap").json()["skills"]}
    assert skills["circles"]["n"] == 1 and skills["circles"]["accuracy"] < 0.5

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

    # whiteboard: Claude draws, the student's snapshot is reviewed
    spec = client.post("/api/whiteboard/draw", json={"question_id": "e2e-1"}).json()["spec"]
    assert {e["t"] for e in spec["elements"]} >= {"point", "segment"}
    review = client.post(
        "/api/whiteboard/review",
        data={"question_id": "e2e-1", "summary": "Board: 3 strokes."},
        files={"image": ("board.png", PNG, "image/png")},
    ).json()
    assert "$x = 1$" in review["text"]

    # the study plan asks before using Opus, then is cached
    assert client.post("/api/plan", json={}).status_code == 409
    plan = client.post("/api/plan", json={"confirmed": True}).json()
    assert plan["focus"][0]["skill_id"] == "circles"
    assert client.post("/api/plan", json={}).json() == plan

    # usage shows which models did the work
    assert {"fake-fast", "fake-balanced", "fake-deep"} <= set(client.get("/api/usage").json())

    # setup finished
    client.post("/api/profile", json={"onboarded": True, "source": "compass"})
    assert client.get("/api/profile").json()["onboarded"] is True


def test_the_pasted_history_fixture_is_the_documented_format():
    assert json.loads(FIXTURE.read_text())["schema"] == "sat-history/v1"
