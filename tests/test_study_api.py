"""The study plan over HTTP: building it, working it one rigid unit at a time, mastery checks, and the score estimate."""

from __future__ import annotations

import json
import time

from supertutor.attempts import Attempt
from supertutor.pack import SAT_PACK
from supertutor.study import MIN_ATTEMPTS_FOR_PLAN
from tests.test_api import FakeLLM, env, q  # noqa: F401  (env is a fixture)

SKILLS = [s.id for s in SAT_PACK.skills()]


def fill_bank(services, per_skill=8):
    for skill in SKILLS:
        items = [q(f"{skill}-{i}", skill, ("easy", "medium", "hard")[i % 3]) for i in range(per_skill)]
        services.bank.add_many(items)


def give_history(services, weak="circles", n=MIN_ATTEMPTS_FOR_PLAN + 4):
    now = time.time()
    services.attempts.add_many(
        [Attempt(skill_id=weak, correct=i % 4 == 0, occurred_at=now - i, source="compass", dedupe_seed=f"h{i}") for i in range(n)]
        + [Attempt(skill_id="percentages", correct=True, occurred_at=now - i, source="compass", dedupe_seed=f"p{i}") for i in range(10)]
    )


def build(client, **body):
    return client.post("/api/study/plan", json={"confirmed": True, **body})


def state(client):
    return client.get("/api/study").json()


def start_unit(client, services, per_skill=8):
    """Build a plan and get past the first unit's lesson."""
    fill_bank(services, per_skill)
    give_history(services)
    build(client)
    first = state(client)["current"]["skill_id"]
    client.post("/api/study/lesson/done", json={"skill_id": first})
    return first


def practise(client, skill, answers):
    out = None
    for a in answers:
        question = client.post("/api/study/next", json={"skill_id": skill, "exclude": []}).json()
        out = client.post("/api/study/answer", json={"skill_id": skill, "question_id": question["id"], "answer": a}).json()
    return out


def pass_unit(client, services):
    skill = start_unit(client, services)
    practise(client, skill, ["B"] * 6)
    check = client.post("/api/study/check/start", json={"skill_id": skill}).json()
    done = client.post("/api/study/check/submit", json={"skill_id": skill, "answers": [{"question_id": x["id"], "answer": "B"} for x in check["questions"]]}).json()
    return skill, done


# ---- before there is a plan -------------------------------------------------------

def test_without_enough_results_there_is_no_plan_and_the_state_says_what_to_do(env):
    client, services, _ = env
    got = state(client)
    assert got["has_plan"] is False and got["enough_data"] is False and got["min_attempts"] == MIN_ATTEMPTS_FOR_PLAN
    assert build(client).status_code == 409
    assert build(client).json()["detail"]["code"] == "not_enough_data"


def test_building_a_plan_uses_the_model_and_puts_the_first_unit_at_the_lesson(env):
    client, services, holder = env
    fill_bank(services)
    give_history(services)
    holder["llm"] = FakeLLM(json.dumps({"summary": "Geometry first.", "order": [{"skill_id": "circles", "reason": "Weakest."}]}))
    got = build(client).json()
    assert got["has_plan"] and got["ai"] is True and got["summary"] == "Geometry first."
    assert got["current"]["skill_id"] == "circles" and got["current"]["stage"] == "learn"
    assert (got["done"], got["total"], got["percent"]) == (0, len(SKILLS), 0)
    statuses = [u["status"] for u in got["units"]]
    assert statuses[0] == "current" and set(statuses[1:]) == {"locked"}       # everything else is locked


def test_the_plan_deep_model_needs_the_students_confirmation(env):
    client, services, _ = env
    fill_bank(services)
    give_history(services)
    from supertutor.llm import DeepNotConfirmed

    holder = env[2]
    holder["llm"] = FakeLLM(exc=DeepNotConfirmed("plan"))
    assert client.post("/api/study/plan", json={}).json()["detail"]["code"] == "deep_confirmation_required"


def test_asking_again_without_force_keeps_the_plan_and_force_rebuilds_it_keeping_finished_units(env):
    client, services, _ = env
    skill, _done = pass_unit(client, services)
    again = build(client).json()
    assert again["done"] == 1
    rebuilt = build(client, force=True).json()
    assert rebuilt["done"] == 1 and next(u for u in rebuilt["units"] if u["skill_id"] == skill)["status"] == "done"


# ---- the rigid structure -----------------------------------------------------------

def test_only_the_current_unit_can_be_worked(env):
    client, services, _ = env
    fill_bank(services)
    give_history(services)
    build(client)
    other = next(u["skill_id"] for u in state(client)["units"] if u["status"] == "locked")
    for path in ("/api/study/lesson", "/api/study/lesson/done", "/api/study/next", "/api/study/check/start", "/api/study/defer"):
        r = client.post(path, json={"skill_id": other})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "not_allowed", path


def test_practice_is_closed_until_the_lesson_is_done(env):
    client, services, _ = env
    fill_bank(services)
    give_history(services)
    build(client)
    skill = state(client)["current"]["skill_id"]
    assert client.post("/api/study/next", json={"skill_id": skill}).status_code == 409
    assert client.post("/api/study/lesson/done", json={"skill_id": skill}).json()["current"]["stage"] == "practice"


def test_guided_practice_climbs_in_difficulty_and_counts_toward_the_check(env):
    client, services, _ = env
    skill = start_unit(client, services)
    levels = []
    for _ in range(6):
        nxt = client.post("/api/study/next", json={"skill_id": skill, "exclude": []}).json()
        levels.append(nxt["difficulty"])
        out = client.post("/api/study/answer", json={"skill_id": skill, "question_id": nxt["id"], "answer": "B"}).json()
    assert levels[:2] == ["easy", "easy"] and "key" not in nxt
    assert out["unit"]["stage"] == "check"                      # 6 answered, all right: the check opens
    assert {a.source for a in services.attempts.all() if a.skill_id == skill and a.source == "study"} == {"study"}


def test_practice_that_is_going_badly_keeps_the_student_practicing(env):
    client, services, _ = env
    skill = start_unit(client, services)
    out = practise(client, skill, ["A"] * 6)
    assert out["unit"]["stage"] == "practice" and out["unit"]["practice"]["n"] == 6


def test_an_answer_for_a_different_skill_is_refused(env):
    client, services, _ = env
    skill = start_unit(client, services)
    r = client.post("/api/study/answer", json={"skill_id": skill, "question_id": "words-in-context-0", "answer": "B"})
    assert r.status_code == 400


# ---- mastery checks ------------------------------------------------------------------

def test_the_check_is_five_questions_with_no_answers_leaked_and_opens_only_when_ready(env):
    client, services, _ = env
    skill = start_unit(client, services)
    assert client.post("/api/study/check/start", json={"skill_id": skill}).status_code == 409   # practice first
    practise(client, skill, ["B"] * 6)
    check = client.post("/api/study/check/start", json={"skill_id": skill}).json()
    assert check["n"] == 5 and check["pass_needed"] == 4 and all("key" not in x for x in check["questions"])
    assert {x["skill_id"] for x in check["questions"]} == {skill}


def test_passing_the_check_finishes_the_unit_and_opens_the_next(env):
    client, services, _ = env
    skill, done = pass_unit(client, services)
    assert done["passed"] is True and done["correct"] == 5
    assert done["unit"]["stage"] == "done"
    after = state(client)
    assert after["done"] == 1 and after["current"]["skill_id"] != skill and after["current"]["stage"] == "learn"


def test_failing_the_check_returns_a_tutor_review_of_the_misses_and_back_to_practice(env):
    client, services, holder = env
    skill = start_unit(client, services)
    practise(client, skill, ["B"] * 6)
    check = client.post("/api/study/check/start", json={"skill_id": skill}).json()
    holder["llm"] = FakeLLM("You rushed the setup.")
    out = client.post("/api/study/check/submit", json={"skill_id": skill, "answers": [{"question_id": x["id"], "answer": "A"} for x in check["questions"]]}).json()
    assert out["passed"] is False and out["correct"] == 0 and out["needed"] == 4
    assert out["review"] == "You rushed the setup."
    assert all(r["correct_answer"] == "B" and r["your_answer"] == "A" for r in out["results"])
    assert out["unit"]["stage"] == "practice" and out["unit"]["check"]["fails"] == 1
    assert state(client)["current"]["skill_id"] == skill                     # still this unit


def test_a_check_still_grades_when_the_tutor_cannot_be_reached(env):
    client, services, holder = env
    skill = start_unit(client, services)
    practise(client, skill, ["B"] * 6)
    check = client.post("/api/study/check/start", json={"skill_id": skill}).json()
    from supertutor.llm import LlmUnavailable

    holder["llm"] = FakeLLM(exc=LlmUnavailable("network", "offline"))
    out = client.post("/api/study/check/submit", json={"skill_id": skill, "answers": [{"question_id": x["id"], "answer": "A"} for x in check["questions"]]}).json()
    assert out["passed"] is False and out["review"] is None


def test_checks_use_questions_not_yet_answered_when_the_bank_has_them(env):
    client, services, _ = env
    skill = start_unit(client, services, per_skill=15)
    practise(client, skill, ["B"] * 6)
    seen = {a.question_ref for a in services.attempts.all() if a.skill_id == skill and a.question_ref}
    check = client.post("/api/study/check/start", json={"skill_id": skill}).json()
    assert not seen & {x["id"] for x in check["questions"]}


def test_a_small_bank_still_gives_a_full_check_by_reusing_questions(env):
    client, services, _ = env
    fill_bank(services, per_skill=5)
    give_history(services)
    build(client)
    skill = state(client)["current"]["skill_id"]
    client.post("/api/study/lesson/done", json={"skill_id": skill})
    practise(client, skill, ["B"] * 6)
    assert client.post("/api/study/check/start", json={"skill_id": skill}).json()["n"] == 5


# ---- stuck ---------------------------------------------------------------------------

def fail_check(client, skill):
    check = client.post("/api/study/check/start", json={"skill_id": skill}).json()
    return client.post("/api/study/check/submit", json={"skill_id": skill, "answers": [{"question_id": x["id"], "answer": "A"} for x in check["questions"]]}).json()


def test_skipping_is_refused_until_the_tutor_sees_two_failed_checks(env):
    client, services, _ = env
    skill = start_unit(client, services)
    practise(client, skill, ["B"] * 6)
    assert client.post("/api/study/defer", json={"skill_id": skill}).json()["detail"]["code"] == "not_allowed"
    first = fail_check(client, skill)
    assert first["unit"]["stuck"] is False
    practise(client, skill, ["B"] * 6)
    second = fail_check(client, skill)
    assert second["unit"]["stuck"] is True and state(client)["current"]["can_defer"] is True
    moved = client.post("/api/study/defer", json={"skill_id": skill}).json()
    assert moved["current"]["skill_id"] != skill
    assert [u["skill_id"] for u in moved["units"]][-1] == skill               # it waits at the end of the plan


# ---- score ---------------------------------------------------------------------------

def test_prediction_needs_answers_then_gives_a_range_and_remembers_it_over_time(env):
    client, services, _ = env
    empty = client.get("/api/predict").json()
    assert empty["total"] is None and empty["history"] == []
    now = time.time()
    rows = [Attempt(skill_id=s, correct=i % 4 != 0, occurred_at=now - i, source="compass", dedupe_seed=f"{s}{i}")
            for s in ("linear-functions", "circles", "words-in-context", "transitions") for i in range(20)]
    services.attempts.add_many(rows)
    got = client.get("/api/predict").json()
    assert 400 <= got["total"]["low"] <= got["total"]["mid"] <= got["total"]["high"] <= 1600
    assert got["rw"] and got["math"] and got["confidence"] in ("low", "medium", "high") and got["note"]
    assert {d["id"] for d in got["domains"]} >= {"algebra", "craft-and-structure"}
    assert len(got["history"]) == 1
    assert len(client.get("/api/predict").json()["history"]) == 1                 # nothing new: no new row
    services.attempts.add_many([Attempt(skill_id="circles", correct=True, occurred_at=now + 5, source="practice", dedupe_seed="new")])
    assert len(client.get("/api/predict").json()["history"]) == 2


def test_the_study_state_carries_the_prediction(env):
    client, services, _ = env
    fill_bank(services)
    give_history(services)
    build(client)
    assert "prediction" in state(client)
