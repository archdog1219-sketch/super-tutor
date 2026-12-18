"""Desmos: the calculator key, question sets made for it, and a tutor that knows the calculator."""

from __future__ import annotations

import json

import pytest

from supertutor import llm_api
from supertutor.desmos import DESMOS_GUIDE, calculator_note, clean_expressions, parse_set
from supertutor.llm.secrets import SecretStore
from tests.test_api import Spy, env, question  # noqa: F401  (env is a fixture)

GOOD = {"skill_id": "linear-functions", "difficulty": "medium", "stem": "Graph $y=2x+1$ and $y=-x+4$. Where do they cross, in x?",
        "choices": ["0", "1", "2", "3"], "answer": "B", "method": "1. Type y=2x+1. 2. Type y=-x+4. 3. Click the crossing."}
TYPED = {"skill_id": "linear-functions", "difficulty": "easy", "stem": "Find x where $x+1=2x-3$ using a graph.", "choices": None, "answer": "4", "method": "1. Type both sides."}


def reply(*questions):
    return json.dumps({"questions": list(questions)})


def test_a_good_set_becomes_labelled_ai_questions_and_bad_ones_are_dropped():
    bad = [{"skill_id": "not-a-skill", "stem": "x", "choices": ["a", "b", "c", "d"], "answer": "A"},          # unknown skill
           {**GOOD, "stem": "No answer", "answer": ""},                                                    # nothing to grade against
           {**GOOD, "stem": "Three choices", "choices": ["a", "b", "c"]},                                   # not four choices
           {**GOOD, "stem": "Bad letter", "answer": "Z"}, "nonsense", 7]
    made = parse_set("Sure!\n" + reply(GOOD, TYPED, *bad), limit=10)
    assert [q.kind for q in made] == ["mcq", "grid_in"]
    q = made[0]
    assert q.tool == "desmos" and q.generated and q.source == "desmos-ai" and q.key == "B" and q.id.startswith("dz-")
    assert q.desmos_method.startswith("1. Type")
    assert parse_set("not json at all", limit=5) == [] and parse_set(reply(GOOD, TYPED), limit=1) == made[:1]


def test_a_question_that_refers_to_a_figure_this_pipeline_cannot_draw_is_dropped():
    # This pipeline only ever produces text (stem/passage/choices) -- it has no way to
    # attach a diagram. A generated stem that promises one anyway is unusable and must
    # be dropped like any other malformed item, not kept with a dangling reference.
    figure_stem = {**GOOD, "stem": "In the figure shown, two lines cross at point E. What is the measure of angle E?"}
    made = parse_set(reply(figure_stem), limit=5)
    assert made == []


def test_a_written_question_with_a_dollar_amount_as_math_is_stored_as_plain_text():
    item = {**GOOD, "stem": r"A ride costs $\$4$ plus $\$0.25$ a minute. Which is the cost?",
            "choices": [r"$\$4$", r"$\$5$", "$c = 4 + 0.25m$", r"$\$6$"], "answer": "C"}
    q = parse_set(reply(item), limit=1, tool=None, source="tutor-ai")[0]
    assert q.stem_latex == r"A ride costs \$4 plus \$0.25 a minute. Which is the cost?"
    assert [c.text_latex for c in q.choices] == [r"\$4", r"\$5", "$c = 4 + 0.25m$", r"\$6"]


def test_what_is_read_off_the_calculator_is_short_plain_and_bounded():
    assert clean_expressions(["y=2x+1", "  ", 5, "x" * 201, None, "y=x"]) == ["y=2x+1", "y=x"]
    assert clean_expressions("nope") == [] and len(clean_expressions([f"y={i}" for i in range(99)])) == 20
    assert "y=2x+1; y=x" in calculator_note(["y=2x+1", "y=x"]) and calculator_note([]) == ""


def test_the_set_endpoint_stores_questions_and_practice_serves_only_those(env):
    client, services, holder = env
    services.bank.add_many([question()])                                         # an ordinary question that must not be served
    holder["llm"] = spy = Spy(text=reply(GOOD, TYPED))
    r = client.post("/api/desmos/set", json={"count": 2, "topic": "systems", "difficulty": "medium"})
    assert r.status_code == 200 and r.json()["added"] == 2
    task, system, messages, _ = spy.calls[0]
    assert task.value == "desmos_set" and "systems" in messages[-1]["content"] and "linear-functions" in messages[-1]["content"]
    got = {client.post("/api/practice/next", json={"tool": "desmos"}).json()["id"] for _ in range(12)}
    assert got <= set(r.json()["ids"]) and "q1" not in got
    first = client.post("/api/practice/next", json={"tool": "desmos"}).json()
    assert first["tool"] == "desmos" and "key" not in first and "desmos_method" not in first   # the steps wait until it is answered
    done = client.post("/api/practice/answer", json={"question_id": first["id"], "answer": "B", "time_seconds": 5}).json()
    assert done["desmos_method"]


def test_a_set_that_comes_back_unusable_says_so_and_bad_sizes_are_refused(env):
    client, _, holder = env
    holder["llm"] = Spy(text="I can't do that.")
    assert client.post("/api/desmos/set", json={"count": 3}).status_code == 502
    assert client.post("/api/desmos/set", json={"count": 0}).status_code == 422
    assert client.post("/api/desmos/set", json={"count": 11}).status_code == 422
    assert client.post("/api/practice/next", json={"tool": "desmos"}).status_code == 404


def test_the_tutor_knows_desmos_on_math_questions_and_sees_what_is_on_the_calculator(env):
    client, services, holder = env
    services.bank.add_many([question()])
    holder["llm"] = spy = Spy(text="Type it in.")
    client.post("/api/practice/hint", json={"question_id": "q1", "message": "how", "calculator": ["y=2x+1", "y=x", "x" * 500]})
    _, system, messages, _ = spy.calls[0]
    assert "Desmos" in system and "```desmos" in system
    assert "y=2x+1; y=x" in messages[-1]["content"] and "x" * 500 not in messages[-1]["content"]
    client.post("/api/practice/chat", json={"question_id": "q1", "answer": "A", "explanation": "e", "message": "why", "calculator": ["y=3"]})
    assert "Desmos" in spy.calls[1][1] and "y=3" in spy.calls[1][2][-1]["content"]


def test_the_desmos_guide_stays_short_so_it_costs_few_tokens():
    assert len(DESMOS_GUIDE.split()) < 360   # grew a little: a correction stopping the tutor from wrongly telling students a working ~ (regression) entry is a mistake


@pytest.fixture
def keyed(env, tmp_path):
    client, *_ = env
    store = SecretStore(tmp_path, env={}, keyring_backend=None)
    client.app.dependency_overrides[llm_api.get_secrets] = lambda: store
    return client, store


def test_the_calculator_key_is_kept_in_the_secret_store_and_can_be_removed(keyed):
    client, store = keyed
    assert client.get("/api/desmos/config").json() == {"key": None}
    fake = "k" * 32
    assert client.put("/api/desmos/key", json={"key": fake}).json()["set"] is True
    assert client.get("/api/desmos/config").json() == {"key": fake} and store.get("desmos") == fake
    assert client.put("/api/desmos/key", json={"key": "short"}).status_code == 422
    assert client.put("/api/desmos/key", json={"key": "<script>alert(1)</script>"}).status_code == 422
    assert client.delete("/api/desmos/key").json()["set"] is False and client.get("/api/desmos/config").json() == {"key": None}


def test_the_desmos_key_never_touches_the_keychain_so_it_can_never_freeze_the_app(tmp_path):
    class Keychain:
        """A keychain that would block (a permission prompt) if it were ever asked."""

        def get_password(self, *a):
            raise AssertionError("the keychain must not be read for the Desmos key")

        set_password = delete_password = get_password

    store = SecretStore(tmp_path, env={}, keyring_backend=Keychain())
    store.set("desmos", "d" * 32)
    assert store.get("desmos") == "d" * 32 and store.status("desmos")["source"] == "file"
    assert (tmp_path / "secrets.json").stat().st_mode & 0o777 == 0o600                   # readable by the current user alone
    store.delete("desmos")
    assert store.get("desmos") is None


def test_a_models_own_choice_letters_are_removed_from_the_choices():
    import json

    from supertutor.desmos import parse_set

    item = {"stem": "Which is larger?", "choices": ["A. 3 is larger", "(B) 2 is larger", "C) equal", "D: none"], "answer": "A", "skill_id": "linear-functions"}
    got = parse_set(json.dumps({"questions": [item]}), limit=1, tool=None, source="tutor-ai")
    assert [c.text_latex for c in got[0].choices] == ["3 is larger", "2 is larger", "equal", "none"]
