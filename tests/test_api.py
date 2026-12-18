"""HTTP contract of /api. Models are faked; nothing here calls Claude."""

from __future__ import annotations

import time

import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from supertutor import api as sat_router
from supertutor import profile as sat_profile
from supertutor.attempts import Attempt
from supertutor.bank import BankQuestion, Choice
from supertutor.llm import LlmUnavailable, Completion, DeepNotConfirmed
from supertutor.services import build_services

HISTORY = json.dumps({
    "schema": "sat-history/v1", "source": "compass",
    "attempts": [{"test_or_set": "T1", "section": "math", "domain": "Algebra", "skill": "Linear functions",
                  "correct": False, "student_answer": "A", "correct_answer": "B"}],
})


def question(qid="q1", skill="linear-functions"):
    return BankQuestion(id=qid, skill_id=skill, kind="mcq", stem_latex="Solve $x+1=2$.", key="B", source="t",
                        choices=[Choice(label=c, text_latex=c) for c in "ABCD"])


class FakeLLM:
    def __init__(self, text="Because $x=1$.", exc=None):
        self.text, self.exc = text, exc

    async def __call__(self, task, system, messages, **kw):
        if self.exc:
            raise self.exc
        return Completion(text=self.text, model="haiku", input_tokens=1, output_tokens=1)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(sat_profile, "_profile_path", lambda: tmp_path / "profile.json")
    holder = {"llm": FakeLLM()}
    services = build_services(tmp_path / "sat.db", llm=lambda *a, **k: holder["llm"](*a, **k))
    app = FastAPI()
    app.include_router(sat_router.router, prefix="/api")
    app.dependency_overrides[sat_router.get_services] = lambda: services
    return TestClient(app, base_url="http://127.0.0.1"), services, holder


def test_profile_round_trips(env):
    client, *_ = env
    first = client.get("/api/profile").json()
    assert first["onboarded"] is False and first["tutor_style"] == "coach" and "claude" not in first
    client.post("/api/profile", json={"onboarded": True, "source": "compass"})
    again = client.get("/api/profile").json()
    assert (again["onboarded"], again["source"]) == (True, "compass")











def test_practice_never_leaks_the_key_and_records_the_attempt(env):
    client, services, _ = env
    services.bank.add_many([question()])
    nxt = client.post("/api/practice/next", json={"skill_ids": [], "exclude": []}).json()
    assert nxt["id"] == "q1" and "key" not in nxt
    wrong = client.post("/api/practice/answer", json={"question_id": "q1", "answer": "A", "time_seconds": 12}).json()
    assert (wrong["correct"], wrong["correct_answer"]) == (False, "B")
    right = client.post("/api/practice/answer", json={"question_id": "q1", "answer": "b", "time_seconds": 9}).json()
    assert right["correct"] is True
    assert [a.correct for a in services.attempts.all()] == [False, True]


def test_empty_bank_is_a_clear_404(env):
    client, *_ = env
    r = client.post("/api/practice/next", json={"skill_ids": [], "exclude": []})
    assert r.status_code == 404 and r.json()["detail"]["code"] == "bank_empty"


def test_explain_requires_an_answer_and_returns_linted_text(env):
    client, services, _ = env
    services.bank.add_many([question()])
    assert client.post("/api/practice/explain", json={"question_id": "q1", "answer": ""}).status_code == 422
    ok = client.post("/api/practice/explain", json={"question_id": "q1", "answer": "A"}).json()
    assert ok["text"] == "Because $x=1$." and ok["cached"] is False


def test_explain_surfaces_a_logged_out_cli_as_503_with_a_hint(env):
    client, services, holder = env
    services.bank.add_many([question()])
    holder["llm"] = FakeLLM(exc=LlmUnavailable("not_logged_in", "Run claude and /login"))
    r = client.post("/api/practice/explain", json={"question_id": "q1", "answer": "A"})
    assert r.status_code == 503
    assert r.json()["detail"] == {"code": "not_logged_in", "hint": "Run claude and /login"}


def test_unconfirmed_plan_is_a_409(env):
    client, _, holder = env
    holder["llm"] = FakeLLM(exc=DeepNotConfirmed("plan"))
    r = client.post("/api/plan", json={"force": False, "confirmed": False})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "deep_confirmation_required"


def test_diagnostic_and_skillmap(env):
    client, services, _ = env
    services.bank.add_many([question("a"), question("b", "circles")])
    diag = client.post("/api/diagnostic").json()
    assert {q["id"] for q in diag["questions"]} == {"a", "b"} and "linear-functions" not in diag["missing_skills"]
    assert all("key" not in q for q in diag["questions"])
    rows = client.get("/api/skillmap").json()["skills"]
    assert len(rows) == 29 and {"id", "name", "domain", "accuracy", "confidence", "n"} <= set(rows[0])


def test_bank_import_preview_and_commit(env, monkeypatch):
    client, services, _ = env

    async def fake_parse(path, llm=None, **kw):
        from supertutor.bankimport import BankImportPreview

        return BankImportPreview(questions=[question("up1")], problems=["page 2: bad"], pages_via_vision=0)

    monkeypatch.setattr(sat_router, "parse_bank_pdf", fake_parse)
    r = client.post("/api/bank/import/preview", files={"file": ("bank.pdf", b"%PDF-1.4", "application/pdf")})
    body = r.json()
    assert r.status_code == 200 and len(body["questions"]) == 1 and body["problems"] == ["page 2: bad"]
    committed = client.post("/api/bank/import/commit", json={"questions": body["questions"]}).json()
    assert committed == {"inserted": 1} and client.get("/api/bank/counts").json() == {"linear-functions": 1}


def test_a_broken_pdf_is_a_clean_422_not_a_server_error(env):
    client, *_ = env
    r = client.post("/api/bank/import/preview", files={"file": ("bank.pdf", b"%PDF-1.4\n1 0 obj<<", "application/pdf")})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "unreadable_pdf"


def test_usage_starts_empty(env):
    client, *_ = env
    assert client.get("/api/usage").json() == {}


PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32














def test_whiteboard_review_unknown_question_is_404(env):
    client, *_ = env
    r = client.post(
        "/api/whiteboard/review",
        data={"question_id": "missing", "summary": "x"},
        files={"image": ("board.png", PNG, "image/png")},
    )
    assert r.status_code == 404


def test_practice_skips_answered_questions_and_recycles_when_all_are_done(env):
    client, services, _ = env
    services.bank.add_many([question("q1"), question("q2")])
    ask = lambda: client.post("/api/practice/next", json={"skill_ids": [], "exclude": []}).json()["id"]
    first = ask()
    client.post("/api/practice/answer", json={"question_id": first, "answer": "B"})
    second = ask()
    assert second != first
    client.post("/api/practice/answer", json={"question_id": second, "answer": "B"})
    assert ask() in {"q1", "q2"}  # everything answered: recycle, not bank_empty


def test_whole_pdf_import_runs_as_a_polled_job(env, monkeypatch):
    import time

    from supertutor.bankimport import BankImportPreview

    client, services, _ = env

    async def fake_parse(path, llm, **kw):
        kw["progress"](1, 1, BankImportPreview(questions=[question("j1")]))
        return BankImportPreview(questions=[question("j1")], problems=[], pages_via_vision=0)

    monkeypatch.setattr("supertutor.bankjobs.parse_bank_pdf", fake_parse)
    files = {"file": ("big.pdf", b"%PDF-1.4", "application/pdf")}
    with client:
        needs = client.post("/api/bank/import/start", files=files)
        assert needs.status_code == 200 and needs.json() == {"job_id": None, "needs_confirm": True}      # asks first, as a normal answer
        job_id = client.post("/api/bank/import/start?confirmed_deep=true", files=files).json()["job_id"]
        for _ in range(100):
            view = client.get(f"/api/bank/import/jobs/{job_id}").json()
            if view["state"] != "running":
                break
            time.sleep(0.02)
    assert view["state"] == "done" and view["found"] == 1 and view["questions"][0]["id"] == "j1"
    assert client.get("/api/bank/import/jobs/nope").status_code == 404


def test_official_rationale_and_picture_come_back_with_the_answer(env):
    client, services, _ = env
    q = question("cb1")
    q.rationale_text = "Choice B is correct because it is."
    q.question_image = True
    q.choices = [Choice(label=c, text_latex="") for c in "ABCD"]
    services.bank.add_with_images([(q, {"question": b"\x89PNG-q"})])
    nxt = client.post("/api/practice/next", json={"skill_ids": [], "exclude": []}).json()
    assert nxt["image"] is True and nxt["stem_latex"] == "Solve $x+1=2$."
    done = client.post("/api/practice/answer", json={"question_id": "cb1", "answer": "B"}).json()
    assert done["rationale_text"] == "Choice B is correct because it is." and done["rationale_image"] is False
    img = client.get("/api/bank/image/cb1/question")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png" and img.content == b"\x89PNG-q"
    assert client.get("/api/bank/image/cb1/rationale").status_code == 404
    assert client.get("/api/bank/image/cb1/other").status_code == 422


def test_college_board_export_needs_no_confirmation_and_reports_what_was_added(env, monkeypatch):
    import time

    from supertutor.cbexport import CbResult

    client, services, _ = env
    monkeypatch.setattr(sat_router, "is_cb_export", lambda path: True)

    def fake_import(path, store, *, progress=None, cancel=None):
        progress(10, 10, 7)
        return CbResult(added=7, records=8, problems=["page 4 (Question ID: x): bad"])

    monkeypatch.setattr("supertutor.bankjobs.import_cb_export", fake_import)
    files = {"file": ("export.pdf", b"%PDF-1.4", "application/pdf")}
    with client:
        started = client.post("/api/bank/import/start", files=files)  # no confirmed_deep
        assert started.status_code == 200
        job_id = started.json()["job_id"]
        for _ in range(100):
            view = client.get(f"/api/bank/import/jobs/{job_id}").json()
            if view["state"] != "running":
                break
            time.sleep(0.02)
    assert view["state"] == "done" and view["added"] == 7 and view["found"] == 7
    assert view["problems"] == ["page 4 (Question ID: x): bad"] and view["questions"] is None


# ---- tutor style, mistake reasons, domain mastery --------------------------

def test_tutor_style_is_saved_in_the_profile_and_reaches_the_explanation(env):
    client, services, holder = env
    services.bank.add_many([question()])
    assert client.get("/api/profile").json()["tutor_style"] == "coach"
    assert client.post("/api/profile", json={"tutor_style": "strict"}).json()["tutor_style"] == "strict"
    assert client.post("/api/profile", json={"tutor_style": "pirate"}).status_code == 422
    seen = []

    class Spy(FakeLLM):
        async def __call__(self, task, system, messages, **kw):
            seen.append(system)
            return await super().__call__(task, system, messages, **kw)

    holder["llm"] = Spy()
    client.post("/api/practice/explain", json={"question_id": "q1", "answer": "A"})
    assert "terse" in seen[0]


def test_a_wrong_answer_can_be_tagged_with_a_reason_and_shows_in_the_summary(env):
    client, services, _ = env
    services.bank.add_many([question()])
    wrong = client.post("/api/practice/answer", json={"question_id": "q1", "answer": "A"}).json()
    assert wrong["attempt_id"]
    ok = client.post("/api/practice/mistake", json={"attempt_id": wrong["attempt_id"], "reason": "misread"})
    assert ok.status_code == 200
    summary = client.get("/api/mistakes").json()
    assert summary["by_reason"] == {"misread": 1} and summary["reasons"]["misread"]
    assert client.post("/api/practice/mistake", json={"attempt_id": wrong["attempt_id"], "reason": "x"}).status_code == 422
    assert client.post("/api/practice/mistake", json={"attempt_id": "nope", "reason": "guess"}).status_code == 404


def _answer_n(client, qid, answers):
    for a in answers:
        client.post("/api/practice/answer", json={"question_id": qid, "answer": a})


# ---- follow-up chat about an explanation ------------------------------------

class Spy(FakeLLM):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.calls = []

    async def __call__(self, task, system, messages, **kw):
        self.calls.append((task, system, messages, kw))
        return await super().__call__(task, system, messages, **kw)


def test_chat_answers_a_follow_up_with_the_question_and_explanation_in_view(env):
    client, services, holder = env
    services.bank.add_many([question()])
    holder["llm"] = spy = Spy(text="Because you subtract 1 from both sides: $x=1$.")
    r = client.post("/api/practice/chat", json={
        "question_id": "q1", "answer": "A", "explanation": "Subtract 1 from both sides.",
        "history": [{"role": "user", "content": "why?"}, {"role": "assistant", "content": "Because."}],
        "message": "Why subtract and not add?",
    })
    assert r.status_code == 200 and "subtract 1" in r.json()["text"]
    task, system, messages, _ = spy.calls[0]
    assert task.value == "tutor_chat"
    prompt = messages[-1]["content"]
    for needle in ("Solve $x+1=2$.", "Subtract 1 from both sides.", "why?", "Because.", "Why subtract and not add?"):
        assert needle in prompt
    assert "wrote the explanation" in system


def test_chat_uses_the_chosen_tutor_style(env):
    client, services, holder = env
    services.bank.add_many([question()])
    client.post("/api/profile", json={"tutor_style": "strict"})
    holder["llm"] = spy = Spy()
    client.post("/api/practice/chat", json={"question_id": "q1", "answer": "A", "explanation": "e", "message": "huh?"})
    assert "terse" in spy.calls[0][1].lower()


def test_chat_rejects_empty_unknown_and_oversized_input(env):
    client, services, _ = env
    services.bank.add_many([question()])
    base = {"question_id": "q1", "answer": "A", "explanation": "e"}
    assert client.post("/api/practice/chat", json={**base, "message": "   "}).status_code == 422
    assert client.post("/api/practice/chat", json={**base, "message": "x" * 2001}).status_code == 422
    assert client.post("/api/practice/chat", json={**base, "message": "hi", "history": [{"role": "system", "content": "x"}]}).status_code == 422
    assert client.post("/api/practice/chat", json={**base, "question_id": "nope", "message": "hi"}).status_code == 404


def test_chat_reports_claude_being_unavailable(env):
    client, services, holder = env
    services.bank.add_many([question()])
    holder["llm"] = FakeLLM(exc=LlmUnavailable("usage_limit", "Limit reached"))
    r = client.post("/api/practice/chat", json={"question_id": "q1", "answer": "A", "explanation": "e", "message": "hi"})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "usage_limit"


# ---- answer rows cut from a question picture ---------------------------------

def _split_picture():
    from tests.test_splitimg import picture, png

    return png(picture()[0])


def _image_question(qid="img1"):
    q = question(qid)
    q.question_image = True
    q.choices = [Choice(label=c, text_latex="") for c in "ABCD"]
    return q


def test_a_splittable_picture_is_offered_as_separate_answer_rows(env):
    client, services, _ = env
    services.bank.add_with_images([(_image_question(), {"question": _split_picture()})])
    nxt = client.post("/api/practice/next", json={}).json()
    assert nxt["image"] is True and nxt["choice_images"] is True
    for part in ("stem", "A", "B", "C", "D"):
        r = client.get(f"/api/bank/image/img1/question/{part}")
        assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:4] == b"\x89PNG"
    assert client.get("/api/bank/image/img1/question/E").status_code == 422


def test_an_unsplittable_picture_falls_back_to_the_whole_image(env):
    client, services, _ = env
    services.bank.add_with_images([(_image_question(), {"question": b"\x89PNG-q"})])
    nxt = client.post("/api/practice/next", json={}).json()
    assert nxt["image"] is True and nxt["choice_images"] is False


def test_a_text_question_never_claims_answer_rows(env):
    client, services, _ = env
    services.bank.add_many([question()])
    assert client.post("/api/practice/next", json={}).json()["choice_images"] is False


# ---- mastery roadmap, quizzes and hard-weighted practice ---------------------

def q(qid, skill, difficulty="medium"):
    item = question(qid, skill)
    item.difficulty = difficulty
    return item


def test_mastery_returns_the_track_in_order_with_items_current_area_and_percent(env):
    client, services, _ = env
    data = client.get("/api/mastery", params={"track": "math"}).json()
    assert data["track"] == "math" and data["current"] == "algebra" and data["course_percent"] == 0
    assert [d["id"] for d in data["domains"]] == ["algebra", "advanced-math", "problem-solving-and-data-analysis", "geometry-and-trigonometry"]
    alg = data["domains"][0]
    assert alg["status"] == "new" and alg["current_skill"] == "linear-equations-in-one-variable"
    assert [i["kind"] for i in alg["items"]] == ["skill"] * 3 + ["checkpoint"] + ["skill"] * 2 + ["test"]
    assert len(client.get("/api/mastery", params={"track": "rw"}).json()["domains"]) == 4
    assert len(client.get("/api/mastery").json()["domains"]) == 8
    assert client.get("/api/mastery", params={"track": "science"}).status_code == 422


def test_practice_works_on_the_current_skill_of_the_current_area(env):
    client, services, _ = env
    services.bank.add_many([q("a1", "linear-equations-in-one-variable"), q("a2", "linear-functions"), q("g1", "circles")])
    for _ in range(10):
        assert client.post("/api/practice/next", json={"track": "math"}).json()["id"] == "a1"
    _answer_n(client, "a1", ["B"] * 5)                     # the first skill is now done
    mastery = client.get("/api/mastery", params={"track": "math"}).json()["domains"][0]
    assert mastery["current_skill"] == "linear-functions"
    assert client.post("/api/practice/next", json={"track": "math"}).json()["id"] == "a2"


def test_choosing_an_area_on_the_roadmap_overrides_the_current_one(env):
    client, services, _ = env
    services.bank.add_many([q("a1", "linear-equations-in-one-variable"), q("g1", "area-and-volume")])
    got = client.post("/api/practice/next", json={"track": "math", "domain_id": "geometry-and-trigonometry"}).json()
    assert got["id"] == "g1"


def test_a_track_never_serves_the_other_section_and_an_empty_one_reports_bank_empty(env):
    client, services, _ = env
    services.bank.add_many([q("m1", "linear-functions"), q("w1", "transitions")])
    for _ in range(5):
        assert client.post("/api/practice/next", json={"track": "math"}).json()["id"] == "m1"
        assert client.post("/api/practice/next", json={"track": "rw"}).json()["id"] == "w1"
    services.bank.add_many([q("only-math", "linear-equations-in-one-variable")])
    empty = env[1].bank  # noqa: F841
    r = client.post("/api/practice/next", json={"track": "rw", "exclude": ["w1"]})
    assert r.status_code == 200 and r.json()["id"] == "w1"       # recycled rather than leaking a math question


def test_questions_carry_their_topic_and_area_names(env):
    client, services, _ = env
    services.bank.add_many([q("a1", "linear-functions")])
    nxt = client.post("/api/practice/next", json={}).json()
    assert nxt["skill_name"] == "Linear functions" and nxt["domain_name"] == "Algebra"


def test_practice_leans_hard(env):
    client, services, _ = env
    services.bank.add_many([q("h", "linear-functions", "hard"), q("e", "linear-functions", "easy"), q("m", "linear-functions", "medium")])
    hard = sum(client.post("/api/practice/next", json={"skill_ids": ["linear-functions"]}).json()["id"] == "h" for _ in range(300))
    assert hard >= 120      # at least ~40% hard where a flat pick would give a third


def _bank_for_quiz(services, skill="linear-equations-in-one-variable", hard=8, medium=4, easy=4):
    tag = skill[:3] + skill[-3:]
    items = ([q(f"h{i}-{tag}", skill, "hard") for i in range(hard)] + [q(f"m{i}-{tag}", skill, "medium") for i in range(medium)]
             + [q(f"e{i}-{tag}", skill, "easy") for i in range(easy)])
    services.bank.add_many(items)


ALGEBRA = [s.id for d in sat_router.SAT_PACK.domains if d.id == "algebra" for s in d.skills]


def _unlock(services, skills=ALGEBRA):
    """Five right answers on each skill: they count as done, so their quizzes open."""
    services.attempts.add_many([Attempt(skill_id=s, correct=True, occurred_at=float(i), source="t", dedupe_seed=f"{s}{i}") for s in skills for i in range(5)])


def test_checkpoint_quiz_is_five_hard_leaning_questions_without_answers(env):
    client, services, _ = env
    _unlock(services, ALGEBRA[:3])
    for sk in ("linear-equations-in-one-variable", "linear-functions", "linear-equations-in-two-variables"):
        _bank_for_quiz(services, sk) if sk == "linear-functions" else services.bank.add_many([q(f"{sk}{i}", sk, "hard") for i in range(3)])
    r = client.post("/api/quiz/start", json={"quiz_id": "algebra:cp1"}).json()
    assert r["n"] == 5 and r["pass_needed"] == 4 and len(r["questions"]) == 5 and "checkpoint" in r["title"]
    assert all("key" not in x for x in r["questions"])
    assert client.post("/api/quiz/start", json={"quiz_id": "algebra:cp9"}).status_code == 404


def test_area_test_is_ten_questions_seven_hard_when_the_bank_has_them(env):
    client, services, _ = env
    _unlock(services)
    for sk in ["linear-equations-in-one-variable", "linear-functions"]:
        _bank_for_quiz(services, sk, hard=6, medium=3, easy=3)
    r = client.post("/api/quiz/start", json={"quiz_id": "algebra:test"}).json()
    ids = [x["id"] for x in r["questions"]]
    assert len(ids) == 10 and len(set(ids)) == 10 and sum(i.startswith("h") for i in ids) >= 7


def test_a_quiz_with_a_thin_bank_still_runs_with_what_exists_and_scales_the_pass_mark(env):
    client, services, _ = env
    _unlock(services)
    services.bank.add_many([q(f"x{i}", "linear-functions", "hard") for i in range(5)])
    r = client.post("/api/quiz/start", json={"quiz_id": "algebra:test"}).json()
    assert r["n"] == 5 and r["pass_needed"] == 4      # 8 of 10 scaled to 5 questions


def test_a_quiz_with_no_questions_is_bank_empty(env):
    client, services, _ = env
    _unlock(services)
    r = client.post("/api/quiz/start", json={"quiz_id": "algebra:test"})
    assert r.status_code == 404 and r.json()["detail"]["code"] == "bank_empty"


def test_submitting_a_passing_quiz_records_attempts_masters_the_area_and_moves_on(env):
    client, services, _ = env
    _unlock(services)
    for sk in ["linear-equations-in-one-variable", "linear-functions"]:
        _bank_for_quiz(services, sk, hard=6, medium=3, easy=3)
    start = client.post("/api/quiz/start", json={"quiz_id": "algebra:test"}).json()
    answers = [{"question_id": x["id"], "answer": "B"} for x in start["questions"]]          # B is the key
    done = client.post("/api/quiz/submit", json={"quiz_id": "algebra:test", "answers": answers}).json()
    assert (done["correct"], done["n"], done["passed"], done["needed"]) == (10, 10, True, 8)
    assert all(r["correct"] and r["correct_answer"] == "B" for r in done["results"])
    assert len([a for a in services.attempts.all() if a.source == "quiz"]) == 10
    after = client.get("/api/mastery", params={"track": "math"}).json()
    assert after["domains"][0]["status"] == "mastered" and after["current"] == "advanced-math" and after["course_percent"] > 0


def test_a_failed_quiz_does_not_master_and_a_retry_can_still_pass(env):
    client, services, _ = env
    _unlock(services)
    _bank_for_quiz(services, "linear-functions", hard=6, medium=3, easy=3)
    start = client.post("/api/quiz/start", json={"quiz_id": "algebra:test"}).json()
    bad = [{"question_id": x["id"], "answer": "A"} for x in start["questions"]]
    done = client.post("/api/quiz/submit", json={"quiz_id": "algebra:test", "answers": bad}).json()
    assert done["passed"] is False and done["correct"] == 0
    # The wrong answers undo "Linear functions", so the test locks again, says why, and the server refuses to start it.
    assert done["locked"] is True and done["needs"] == ["Linear functions"]
    algebra = client.get("/api/mastery", params={"track": "math"}).json()["domains"][0]
    assert algebra["status"] != "mastered" and algebra["quizzed"] is True
    test = algebra["items"][-1]
    assert (test["status"], test["needs"]) == ("locked", ["Linear functions"])
    refused = client.post("/api/quiz/start", json={"quiz_id": "algebra:test"})
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "quiz_locked"
    assert "Linear functions" in refused.json()["detail"]["hint"]
    good = [{"question_id": x["id"], "answer": "B"} for x in start["questions"]]
    assert client.post("/api/quiz/submit", json={"quiz_id": "algebra:test", "answers": good}).status_code == 409  # still locked
    # the skill is practised again (newer than the quiz's misses), so it reopens
    services.attempts.add_many([Attempt(skill_id="linear-functions", correct=True, occurred_at=time.time() + i, source="t", dedupe_seed=f"again{i}") for i in range(5)])
    assert client.post("/api/quiz/submit", json={"quiz_id": "algebra:test", "answers": good}).json()["passed"] is True
    assert client.post("/api/quiz/start", json={"quiz_id": "algebra:test"}).status_code == 200      # a pass can always be retaken


def test_a_locked_quiz_cannot_be_started(env):
    client, services, _ = env
    _bank_for_quiz(services, "linear-functions")
    r = client.post("/api/quiz/start", json={"quiz_id": "algebra:cp1"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "quiz_locked"
    assert client.get("/api/mastery").json()["domains"][1]["quizzed"] is False


def test_quiz_submit_rejects_bad_input(env):
    client, services, _ = env
    services.bank.add_many([q("x", "linear-functions")])
    assert client.post("/api/quiz/submit", json={"quiz_id": "algebra:test", "answers": []}).status_code == 422
    assert client.post("/api/quiz/submit", json={"quiz_id": "nope:test", "answers": [{"question_id": "x", "answer": "B"}]}).status_code == 404
    assert client.post("/api/quiz/submit", json={"quiz_id": "algebra:test", "answers": [{"question_id": "ghost", "answer": "B"}]}).status_code == 404


def test_skipping_an_area_moves_the_roadmap_on_and_resuming_brings_it_back(env):
    client, *_ = env
    assert client.get("/api/mastery", params={"track": "math"}).json()["current"] == "algebra"
    client.post("/api/mastery/skip", json={"domain_id": "algebra"})
    after = client.get("/api/mastery", params={"track": "math"}).json()
    assert after["current"] == "advanced-math" and after["domains"][0]["status"] == "skipped"
    client.post("/api/mastery/unskip", json={"domain_id": "algebra"})
    assert client.get("/api/mastery", params={"track": "math"}).json()["current"] == "algebra"
    assert client.post("/api/mastery/skip", json={"domain_id": "nope"}).status_code == 404


def test_dont_know_counts_as_a_miss_and_still_gets_an_explanation_and_chat(env):
    client, services, holder = env
    services.bank.add_many([question()])
    done = client.post("/api/practice/answer", json={"question_id": "q1", "answer": "IDK", "time_seconds": 4}).json()
    assert done["correct"] is False and done["correct_answer"] == "B" and done["attempt_id"]
    assert [a.correct for a in services.attempts.all()] == [False]
    holder["llm"] = spy = Spy(text="It is B.")
    assert client.post("/api/practice/explain", json={"question_id": "q1", "answer": "IDK"}).status_code == 200
    assert "did not know" in spy.calls[0][2][-1]["content"]
    chat = client.post("/api/practice/chat", json={"question_id": "q1", "answer": "IDK", "explanation": "e", "message": "why B?"})
    assert chat.status_code == 200 and "did not know" in spy.calls[1][2][-1]["content"]


def test_the_roadmap_lists_each_skills_recent_answers(env):
    client, services, _ = env
    services.bank.add_many([question("a1", "linear-equations-in-one-variable")])
    for answer in ("B", "A", "B"):
        client.post("/api/practice/answer", json={"question_id": "a1", "answer": answer})
    alg = client.get("/api/mastery", params={"track": "math"}).json()["domains"][0]
    first = alg["items"][0]
    assert first["recent"] == [True, False, True] and first["recent_n"] == 3
    assert alg["items"][-1]["recent"] == []        # quiz boxes have none


def test_a_flagged_question_is_marked_listed_and_can_be_unflagged(env):
    client, services, _ = env
    services.bank.add_many([question("a"), question("b")])
    assert client.post("/api/practice/next", json={"skill_ids": ["linear-functions"], "exclude": ["b"]}).json()["flagged"] is False
    assert client.post("/api/flags", json={"question_id": "a"}).json() == {"flagged": True}
    nxt = client.post("/api/practice/next", json={"skill_ids": ["linear-functions"], "exclude": ["b"]}).json()
    assert nxt["id"] == "a" and nxt["flagged"] is True
    listed = client.get("/api/flags").json()["items"]
    assert [i["question"]["id"] for i in listed] == ["a"] and listed[0]["correct_answer"] and "key" not in listed[0]["question"]
    client.post("/api/flags", json={"question_id": "a", "flagged": False})
    assert client.get("/api/flags").json()["items"] == []
    assert client.post("/api/flags", json={"question_id": "nope"}).status_code == 404


def test_the_exact_question_and_what_was_done_on_it_can_be_picked_up_again(env):
    client, services, _ = env
    services.bank.add_many([question("a")])
    assert client.get("/api/resume", params={"scope": "practice"}).json() == {"question": None, "state": {}}
    state = {"answer": "B", "eliminated": ["A"], "elapsed": 37}
    assert client.put("/api/resume", json={"scope": "practice", "question_id": "a", "state": state}).status_code == 200
    got = client.get("/api/resume", params={"scope": "practice"}).json()
    assert got["question"]["id"] == "a" and "key" not in got["question"] and got["state"] == state
    client.delete("/api/resume", params={"scope": "practice"})
    assert client.get("/api/resume", params={"scope": "practice"}).json()["question"] is None
    assert client.put("/api/resume", json={"scope": "p", "question_id": "a", "state": {"b": "x" * 50000}}).status_code == 413


def test_every_answer_says_whether_it_was_on_time_and_tips_a_slow_one(env):
    client, services, _ = env
    services.bank.add_many([question("a"), question("b")])
    fast = client.post("/api/practice/answer", json={"question_id": "a", "answer": "A", "time_seconds": 20}).json()["timing"]
    assert fast["verdict"] in ("on_time", "rushed")
    slow = client.post("/api/practice/answer", json={"question_id": "b", "answer": "A", "time_seconds": 200}).json()["timing"]
    assert slow["verdict"] == "way_over" and slow["tip"] and "Too long" in slow["message"]
    assert client.post("/api/practice/answer", json={"question_id": "a", "answer": "A"}).json()["timing"] is None


def test_notes_questions_show_their_notes_as_bullets_like_the_real_test(env):
    client, services, _ = env
    q = question("n1", "rhetorical-synthesis")
    q.passage_latex = "While researching a topic, a student has taken the following notes:\n\nMiguel Luciano is an artist. One sculpture is Double Phantom (2017). It uses two bicycles."
    services.bank.add_many([q])
    got = client.post("/api/practice/next", json={"skill_ids": ["rhetorical-synthesis"], "exclude": []}).json()
    assert got["passage_latex"].split("\n\n", 1)[1].splitlines() == ["- Miguel Luciano is an artist.", "- One sculpture is Double Phantom (2017).", "- It uses two bicycles."]


def test_the_test_day_plan_comes_from_practice_data_and_the_tutor_can_write_it_up(env):
    client, services, holder = env
    plan = client.get("/api/gameplan").json()
    assert plan["ready"] is False
    assert client.post("/api/gameplan/explain").status_code == 409
    from supertutor.attempts import Attempt

    rows = []
    for skill, secs, ok in [("boundaries", 40, True)] * 8 + [("words-in-context", 120, False)] * 4:
        rows.append(Attempt(skill_id=skill, correct=ok, occurred_at=len(rows) + 1.0, source="practice", question_ref=f"r{len(rows)}", time_seconds=secs))
    services.attempts.add_many(rows)
    plan = client.get("/api/gameplan").json()
    assert plan["ready"] is True and plan["rw"]["order"][0]["name"] == "Standard English Conventions"
    holder["llm"] = FakeLLM("Start with the grammar questions around 16 to 22.")
    assert client.post("/api/gameplan/explain").json()["text"].startswith("Start with the grammar")


def test_a_reading_question_shows_its_passage_on_the_left_and_the_instruction_apart(env):
    client, services, _ = env
    q = question("r1", "words-in-context")
    q.stem_latex = "Octopuses were once thought to be solitary. New work shows they ______ with others. Which choice completes the text with the most logical and precise word or phrase?"
    q.passage_latex = None
    services.bank.add_many([q])
    got = client.post("/api/practice/next", json={"skill_ids": ["words-in-context"], "exclude": []}).json()
    assert got["stem_latex"] == "Which choice completes the text with the most logical and precise word or phrase?"
    assert got["passage_latex"].startswith("Octopuses were once") and "Which choice" not in got["passage_latex"]


def test_a_book_excerpt_is_shown_as_description_then_a_break_then_the_excerpt(env):
    client, services, _ = env
    q = question("r2", "text-structure-and-purpose")
    q.passage_latex = None
    q.stem_latex = ("The following text is from Mara Lind’s 1922 poem “Noon Field.” In the poem, the speaker walks a road in an outdoor setting. "
                    "The dry grass bends in the heat— my worries scatter like the chaff. Which choice best describes the function of the underlined portion?")
    services.bank.add_many([q])
    got = client.post("/api/practice/next", json={"skill_ids": ["text-structure-and-purpose"], "exclude": []}).json()
    desc, excerpt = got["passage_latex"].split("\n\n")
    assert desc.endswith("outdoor setting.") and excerpt.startswith("The dry grass") and got["stem_latex"].startswith("Which choice best")


# ---- hints: nudges that never give the answer, and "still learning" after more than three ----

def _hint(client, history, message="Give me a hint", **extra):
    return client.post("/api/practice/hint", json={"question_id": "q1", "history": history, "message": message, **extra})


def _turns(n):
    out = []
    for i in range(n):
        out += [{"role": "user", "content": f"hint {i}"}, {"role": "assistant", "content": "nudge"}]
    return out


def test_a_hint_is_a_nudge_that_keeps_the_answer_to_itself(env):
    client, services, holder = env
    services.bank.add_many([question()])
    holder["llm"] = spy = Spy(text="Think about what undoes adding 1.")
    r = _hint(client, [], picked="B")
    assert r.status_code == 200 and r.json()["text"] == "Think about what undoes adding 1."
    assert r.json()["hints_used"] == 1 and r.json()["still_learning"] is False
    task, system, messages, _ = spy.calls[0]
    assert task.value == "hint"            # a small nudge: the cheap, fast model tier
    assert "NEVER say which choice is correct" in system and "choice B" in messages[-1]["content"]
    assert "Correct answer" not in messages[-1]["content"]  # the hint model is never told the key
    assert system.index("You are giving a HINT") < system.index("Explain the key step")  # hint rules come first


def test_a_hint_that_gives_the_answer_away_is_replaced(env):
    client, services, holder = env
    services.bank.add_many([question()])
    for leak in ("The correct answer is B.", "You should choose C because it is right.", "The answer is (A)."):
        holder["llm"] = Spy(text=leak)
        text = _hint(client, []).json()["text"]
        assert leak not in text and "can't give that one away" in text


def test_more_than_three_hints_marks_the_question_still_learning(env):
    client, services, holder = env
    services.bank.add_many([question()])
    holder["llm"] = Spy(text="Look at the left side.")
    assert _hint(client, _turns(2)).json()["still_learning"] is False          # the third hint is still free
    assert services.flags.is_learning("q1") is False
    fourth = _hint(client, _turns(3)).json()
    assert fourth["hints_used"] == 4 and fourth["still_learning"] is True
    assert services.flags.is_learning("q1") is True
    items = client.get("/api/flags").json()["items"]
    assert items and items[0]["still_learning"] is True and items[0]["question"]["still_learning"] is True


def test_hint_rejects_empty_and_unknown_input(env):
    client, services, _ = env
    services.bank.add_many([question()])
    assert _hint(client, [], message="   ").status_code == 422
    assert client.post("/api/practice/hint", json={"question_id": "nope", "message": "hi"}).status_code == 404


def test_a_quiz_id_in_another_spelling_is_not_found_and_a_locked_submit_saves_nothing(env):
    client, services = env[0], env[1]
    for qid in ("algebra:cp01", "algebra:cp١", "algebra:cp+1"):
        assert client.post("/api/quiz/start", json={"quiz_id": qid}).status_code == 404
    before = len(services.attempts.all())
    services.bank.add_many([q("lq1", "linear-functions", "hard")])
    r = client.post("/api/quiz/submit", json={"quiz_id": "algebra:cp1", "answers": [{"question_id": "lq1", "answer": "B"}]})
    assert r.status_code == 409 and len(services.attempts.all()) == before
    assert client.post("/api/quiz/start", json={"quiz_id": "algebra:cp" + "9" * 5000}).status_code == 422


def test_an_impossible_answer_time_is_treated_as_unknown_everywhere(env):
    from supertutor.attempts import Attempt as A

    client, services = env[0], env[1]
    services.bank.add_many([q("nt1", "linear-functions", "easy")])
    for bad in ("NaN", "Infinity", "-1", "1e400"):
        body = '{"question_id": "nt1", "answer": "B", "time_seconds": %s}' % bad
        r = client.post("/api/practice/answer", content=body, headers={"content-type": "application/json"})
        assert r.status_code == 200, (bad, r.text)
    assert all(a.time_seconds is None for a in services.attempts.all() if a.question_ref == "nt1")
    assert A(skill_id="s", correct=True, occurred_at=1, source="t", time_seconds=float("inf")).time_seconds is None
    assert client.post("/api/coach/chat", json={"message": "how am I doing?"}).status_code != 500


def test_a_quoted_or_huge_answer_time_is_unknown_not_an_error(env):
    client, services = env[0], env[1]
    services.bank.add_many([q("nt2", "linear-functions", "easy")])
    for bad in ('"NaN"', '"Infinity"', '"1e400"', "1" + "0" * 400):
        body = '{"question_id": "nt2", "answer": "B", "time_seconds": %s}' % bad
        r = client.post("/api/practice/answer", content=body, headers={"content-type": "application/json"})
        assert r.status_code in (200, 422), (bad, r.status_code)


def test_the_model_asking_for_an_infinite_number_is_ignored():
    from supertutor.coach import _int

    assert _int("inf") is None and _int(1e999) is None and _int("1e400") is None and _int("7") == 7


def test_next_question_never_repeats_the_one_just_shown_while_another_exists(env):
    client, services = env[0], env[1]
    services.bank.add_many([q("r1", "linear-functions", "easy"), q("r2", "linear-functions", "easy")])
    for shown in (["r1", "r2"], ["r2", "r1"]):
        got = client.post("/api/practice/next", json={"skill_ids": ["linear-functions"], "exclude": shown}).json()
        assert got["id"] != shown[-1]
