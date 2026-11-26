"""Bringing results in: pasted history from a practice test or prep course, and the in-app diagnostic."""

from __future__ import annotations

import json

from tests.test_api import env, q  # noqa: F401  (env is a fixture)

HISTORY = json.dumps({
    "schema": "sat-history/v1", "source": "prep_course", "exported_at": "2026-11-20",
    "attempts": [
        {"test_or_set": "Set 1", "date": "2026-10-01", "section": "math", "domain": "Algebra", "skill": "Linear functions",
         "student_answer": "B", "correct_answer": "B", "correct": True},
        {"test_or_set": "Set 1", "date": "2026-10-01", "section": "math", "domain": "Algebra", "skill": "Linear functions",
         "student_answer": "A", "correct_answer": "B", "correct": False},
        {"test_or_set": "Set 1", "date": "2026-10-01", "section": "rw", "domain": "Craft and Structure", "skill": "Words in Context",
         "student_answer": "C", "correct_answer": "C", "correct": True},
    ],
})


def test_handoff_prompts_come_in_three_sources(env):
    client, *_ = env
    for source in ("practice_test", "prep_course", "other"):
        got = client.get("/api/handoff-prompt", params={"source": source}).json()["prompt"]
        assert "sat-history/v1" in got and f'"source": "{source}"' in got
    assert client.get("/api/handoff-prompt", params={"source": "compass"}).status_code == 422


def test_preview_counts_and_does_not_save(env):
    client, services, _ = env
    got = client.post("/api/history/preview", json={"text": HISTORY}).json()
    assert got["ok"] is True and got["preview"]["total"] == 3 and got["preview"]["misses"] == 1
    assert services.attempts.all() == []


def test_preview_of_garbage_explains_and_offers_a_fix_prompt(env):
    client, *_ = env
    got = client.post("/api/history/preview", json={"text": "here you go {oops"}).json()
    assert got["ok"] is False and got["errors"] and "only the corrected JSON" in got["fix_prompt"]


def test_commit_saves_attempts_and_skill_map_gets_data(env):
    client, services, _ = env
    assert client.post("/api/history/commit", json={"text": HISTORY}).json() == {"inserted": 3}
    assert client.post("/api/history/commit", json={"text": HISTORY}).json() == {"inserted": 0}   # no double counting
    assert {a.source for a in services.attempts.all()} == {"prep_course"}
    skills = {s["id"]: s for s in client.get("/api/skillmap").json()["skills"]}
    assert skills["linear-functions"]["n"] == 2 and skills["words-in-context"]["n"] == 1


def test_commit_of_unreadable_text_is_rejected(env):
    client, *_ = env
    assert client.post("/api/history/commit", json={"text": "nope"}).status_code == 422


def test_diagnostic_submit_grades_saves_and_reports_by_area(env):
    client, services, _ = env
    services.bank.add_many([q("a1", "linear-functions"), q("a2", "linear-equations-in-one-variable"), q("w1", "words-in-context")])
    answers = [{"question_id": "a1", "answer": "B"}, {"question_id": "a2", "answer": "A"}, {"question_id": "w1", "answer": "B"}]
    got = client.post("/api/diagnostic/submit", json={"answers": answers}).json()
    assert (got["correct"], got["n"]) == (2, 3)
    by = {a["name"]: a for a in got["areas"]}
    assert (by["Algebra"]["correct"], by["Algebra"]["n"]) == (1, 2)
    assert (by["Craft and Structure"]["correct"], by["Craft and Structure"]["n"]) == (1, 1)
    assert [r["correct"] for r in got["results"]] == [True, False, True]
    assert {a.source for a in services.attempts.all()} == {"diagnostic"}
    assert len(services.attempts.all()) == 3


def test_diagnostic_submit_needs_answers_to_real_questions(env):
    client, *_ = env
    assert client.post("/api/diagnostic/submit", json={"answers": []}).status_code == 422
    assert client.post("/api/diagnostic/submit", json={"answers": [{"question_id": "ghost", "answer": "A"}]}).status_code == 404
