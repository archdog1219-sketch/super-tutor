"""The study plan over HTTP: building it, working it one unit at a time, the tutor's tips, the review of misses, and the score estimate."""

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
    """Build a plan; the first unit is open on a problem."""
    fill_bank(services, per_skill)
    give_history(services)
    build(client)
    return state(client)["current"]["skill_id"]


def practise(client, skill, answers):
    out = None
    for a in answers:
        question = client.post("/api/study/next", json={"skill_id": skill, "exclude": []}).json()
        out = client.post("/api/study/answer", json={"skill_id": skill, "question_id": question["id"], "answer": a}).json()
        if out["unit"]["stage"] != "practice":
            break
    return out


def pass_unit(client, services):
    skill = start_unit(client, services)
    return skill, practise(client, skill, ["B"] * 8)


# ---- before there is a plan -------------------------------------------------------

def test_without_enough_results_there_is_no_plan_and_the_state_says_what_to_do(env):
    client, services, _ = env
    got = state(client)
    assert got["has_plan"] is False and got["enough_data"] is False and got["min_attempts"] == MIN_ATTEMPTS_FOR_PLAN
    assert build(client).status_code == 409
    assert build(client).json()["detail"]["code"] == "not_enough_data"


def test_building_a_plan_uses_the_model_and_opens_the_first_unit_on_a_problem(env):
    client, services, holder = env
    fill_bank(services)
    give_history(services)
    holder["llm"] = FakeLLM(json.dumps({"summary": "Geometry first.", "order": [{"skill_id": "circles", "reason": "Weakest."}]}))
    got = build(client).json()
    assert got["has_plan"] and got["ai"] is True and got["summary"] == "Geometry first."
    assert got["current"]["skill_id"] == "circles" and got["current"]["stage"] == "practice"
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


# ---- the structure -----------------------------------------------------------------

def test_only_the_current_unit_can_be_worked(env):
    client, services, _ = env
    fill_bank(services)
    give_history(services)
    build(client)
    other = next(u["skill_id"] for u in state(client)["units"] if u["status"] == "locked")
    for path in ("/api/study/lesson", "/api/study/lesson/done", "/api/study/next", "/api/study/defer"):
        r = client.post(path, json={"skill_id": other})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "not_allowed", path


def test_the_tutor_picks_the_difficulty_and_it_follows_how_the_student_does(env):
    client, services, _ = env
    skill = start_unit(client, services)
    nxt = client.post("/api/study/next", json={"skill_id": skill, "exclude": []}).json()
    assert nxt["difficulty"] == "medium" and "key" not in nxt                 # a weak skill opens in the middle
    out = client.post("/api/study/answer", json={"skill_id": skill, "question_id": nxt["id"], "answer": "B"}).json()
    assert out["correct"] is True and out["correct_answer"] == "B"             # the right answer is always shown
    nxt = client.post("/api/study/next", json={"skill_id": skill, "exclude": [nxt["id"]]}).json()
    out = client.post("/api/study/answer", json={"skill_id": skill, "question_id": nxt["id"], "answer": "B"}).json()
    assert out["unit"]["practice"]["next_level"] == "hard"                     # two right in a row: harder
    assert {a.source for a in services.attempts.all() if a.skill_id == skill and a.source == "study"} == {"study"}


def test_a_wrong_answer_still_shows_the_right_one_and_two_in_a_row_bring_a_lesson(env):
    client, services, holder = env
    skill = start_unit(client, services)
    out = practise(client, skill, ["A"])
    assert out["correct"] is False and out["correct_answer"] == "B" and out["unit"]["stage"] == "practice"
    out = practise(client, skill, ["A"])
    assert out["unit"]["stage"] == "learn" and state(client)["current"]["stage"] == "learn"
    assert client.post("/api/study/next", json={"skill_id": skill}).status_code == 409   # lesson first
    holder["llm"] = FakeLLM("# The idea\nA short lesson.")
    assert "short lesson" in client.post("/api/study/lesson", json={"skill_id": skill}).json()["text"]
    back = client.post("/api/study/lesson/done", json={"skill_id": skill}).json()["current"]
    assert back["stage"] == "practice" and back["lessons"] == 1 and back["practice"]["next_level"] == "easy"


def test_a_student_who_is_doing_well_finishes_the_unit_without_ever_seeing_a_lesson(env):
    client, services, _ = env
    skill, out = pass_unit(client, services)
    assert out["unit"]["stage"] == "done" and out["unit"]["lessons"] == 0
    after = state(client)
    assert after["done"] == 1 and after["current"]["skill_id"] != skill and after["current"]["stage"] == "practice"


def test_an_answer_for_a_different_skill_is_refused(env):
    client, services, _ = env
    skill = start_unit(client, services)
    r = client.post("/api/study/answer", json={"skill_id": skill, "question_id": "words-in-context-0", "answer": "B"})
    assert r.status_code == 400


def test_skipping_is_refused_until_the_tutor_sees_the_student_is_stuck(env):
    client, services, _ = env
    skill = start_unit(client, services)
    practise(client, skill, ["A"])
    assert client.post("/api/study/defer", json={"skill_id": skill}).json()["detail"]["code"] == "not_allowed"
    for _ in range(20):
        if state(client)["current"]["stage"] == "learn":
            client.post("/api/study/lesson/done", json={"skill_id": skill})
        practise(client, skill, ["A"])
        if state(client)["current"]["can_defer"]:
            break
    assert state(client)["current"]["can_defer"] is True
    moved = client.post("/api/study/defer", json={"skill_id": skill}).json()
    assert moved["current"]["skill_id"] != skill and [u["skill_id"] for u in moved["units"]][-1] == skill


# ---- telling the tutor how to study ---------------------------------------------------

def tell(client, message):
    return client.post("/api/study/tips", json={"message": message})


def test_telling_the_tutor_to_use_only_hard_problems_rebuilds_the_plan_with_hard_questions_only(env):
    client, services, holder = env
    fill_bank(services, 12)
    give_history(services)
    build(client)
    holder["llm"] = FakeLLM(json.dumps({"reply": "Hard problems only, six skills.", "difficulty": ["hard"], "section": None, "areas": [], "max_units": 6, "reset": False}))
    got = tell(client, "I have a test coming up soon, so only give me Hard rated problems").json()
    assert got["tips"]["prefs"]["levels"] == ["hard"] and got["total"] == 6
    assert got["tips"]["log"][-1] == {"role": "tutor", "text": "Hard problems only, six skills."}
    assert got["tips"]["log"][-2]["role"] == "student"
    skill = got["current"]["skill_id"]
    seen = set()
    for _ in range(4):
        q = client.post("/api/study/next", json={"skill_id": skill, "exclude": list(seen)}).json()
        seen.add(q["id"])
        assert q["difficulty"] == "hard"
        client.post("/api/study/answer", json={"skill_id": skill, "question_id": q["id"], "answer": "A"})
        if state(client)["current"]["stage"] == "learn":
            client.post("/api/study/lesson/done", json={"skill_id": skill})


def test_tips_still_work_from_the_words_when_the_tutor_is_unreachable(env):
    client, services, holder = env
    fill_bank(services, 12)
    give_history(services)
    from supertutor.llm import LlmUnavailable

    holder["llm"] = FakeLLM(exc=LlmUnavailable("network", "offline"))
    got = tell(client, "test tomorrow, only hard problems please").json()
    assert got["tips"]["prefs"]["levels"] == ["hard"] and got["total"] == 6 and got["has_plan"]


def test_tips_can_be_cleared_back_to_the_full_plan(env):
    client, services, holder = env
    fill_bank(services, 12)
    give_history(services)
    holder["llm"] = FakeLLM("no json here")
    tell(client, "quick, only hard")
    got = client.post("/api/study/tips/clear").json()
    assert got["tips"]["prefs"]["empty"] is True and got["total"] == len(SKILLS)


def test_a_rebuilt_plan_keeps_following_the_students_instructions(env):
    client, services, holder = env
    fill_bank(services, 12)
    give_history(services)
    holder["llm"] = FakeLLM("no json here")
    tell(client, "only math, only hard")
    again = build(client, force=True).json()
    assert again["tips"]["prefs"]["section"] == "math" and all(u["section"] == "math" for u in again["units"])


def test_tips_need_some_results_first_and_a_message(env):
    client, services, _ = env
    assert tell(client, "only hard").json()["detail"]["code"] == "not_enough_data"
    assert client.post("/api/study/tips", json={"message": ""}).status_code == 422


# ---- reviewing what you missed in the diagnostic ---------------------------------------

def test_the_review_lists_diagnostic_misses_with_the_students_answer_and_remembers_what_was_reviewed(env):
    client, services, _ = env
    fill_bank(services, 4)
    now = time.time()
    services.attempts.add_many([
        Attempt(skill_id="circles", correct=False, occurred_at=now, source="diagnostic", question_ref="circles-0", student_answer="A", correct_answer="B"),
        Attempt(skill_id="circles", correct=True, occurred_at=now, source="diagnostic", question_ref="circles-1", student_answer="B", correct_answer="B"),
        Attempt(skill_id="circles", correct=False, occurred_at=now, source="practice", question_ref="circles-2", student_answer="A", correct_answer="B"),
    ])
    got = client.get("/api/review/missed").json()
    assert got["total"] == 2 and got["reviewed"] == 0  # misses from practice count too
    assert [i["question"]["id"] for i in got["items"]] == ["circles-0", "circles-2"]
    item = got["items"][0]
    assert item["question"]["id"] == "circles-0" and item["your_answer"] == "A" and item["correct_answer"] == "B" and "key" not in item["question"]
    assert client.post("/api/review/done", json={"question_id": "circles-0"}).json() == {"ok": True}
    assert client.get("/api/review/missed").json()["reviewed"] == 1
    services.attempts.add_many([Attempt(skill_id="circles", correct=True, occurred_at=now + 1, source="practice", question_ref="circles-2", student_answer="B", correct_answer="B")])
    assert [i["question"]["id"] for i in client.get("/api/review/missed").json()["items"]] == ["circles-0"]  # got right since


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


def test_study_practice_starting_over_never_begins_with_the_question_just_shown(env):
    client, services, _ = env
    skill = start_unit(client, services, per_skill=2)
    ids = [f"{skill}-{i}" for i in range(2)]
    for _ in range(20):
        got = client.post("/api/study/next", json={"skill_id": skill, "exclude": ids}).json()
        assert got["id"] != ids[-1]
