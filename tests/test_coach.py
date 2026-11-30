"""The tutor chat: it sees the student's real numbers and can change how the study plan works."""

from __future__ import annotations

import json
import time

import pytest

from supertutor.attempts import Attempt
from supertutor.coach import Coach, apply_actions, keyword_actions, parse_reply, snapshot
from supertutor.llm.types import Completion, LlmUnavailable
from supertutor.pack import SAT_PACK
from supertutor.study import DEFAULT_RULES, Prefs, Rules, StudyStore, mastered
from tests.test_api import FakeLLM, env, q  # noqa: F401  (env is a fixture)

NOW = time.time()


def att(skill, correct, seconds=60, ref=None, answer="A", source="practice", i=[0]):
    i[0] += 1
    return Attempt(skill_id=skill, correct=correct, occurred_at=NOW - i[0], source=source, question_ref=ref or f"{skill}-{i[0]}",
                   student_answer=answer, correct_answer="B", time_seconds=seconds, dedupe_seed=f"c{i[0]}")


# ---- the plan's rules ------------------------------------------------------------------------------

def test_the_rules_default_to_four_of_the_last_five_and_are_clamped_to_something_sensible():
    assert DEFAULT_RULES == Rules(right=4, window=5, min_n=5, hard_min=3)
    assert Rules(right=99, window=99, min_n=0, hard_min=99).clamped() == Rules(right=10, window=10, min_n=1, hard_min=10)
    assert Rules(right=0, window=1, min_n=5, hard_min=-4).clamped() == Rules(right=1, window=3, min_n=5, hard_min=0)
    assert Rules.from_dict({"right": "x"}) == DEFAULT_RULES


def test_looser_rules_finish_a_unit_sooner():
    levels = ("medium", "hard", "medium")
    assert not mastered(3, (True, True, True), levels)                                    # default needs 5 answers
    assert mastered(3, (True, True, True), levels, rules=Rules(right=3, window=3, min_n=3, hard_min=2))
    assert not mastered(5, (True, True, True, False, False), ("medium",) * 5, rules=Rules(right=4, window=5, min_n=5, hard_min=3))


def test_the_store_remembers_the_rules_and_uses_them_for_the_unit_in_progress(tmp_path):
    from supertutor.study import order_skills
    from tests.test_study import BANK, skill_map

    s = StudyStore(tmp_path / "s.db")
    s.save_plan(order_skills(SAT_PACK, skill_map(circles=(0.2, 12)), BANK, ai=None), summary="p", ai=False)
    assert s.rules() == DEFAULT_RULES
    assert s.set_rules(Rules(right=3, window=4, min_n=3, hard_min=1)) == Rules(3, 4, 3, 1)
    assert StudyStore(tmp_path / "s.db").rules() == Rules(3, 4, 3, 1)               # survives a restart
    for lvl in ("medium", "medium", "hard"):
        unit = s.record_practice("circles", True, lvl)
    assert unit.stage == "done"                                                      # 3 right in a row on medium and hard is enough now


# ---- what the tutor can see ---------------------------------------------------------------------------

def test_the_snapshot_holds_the_real_numbers_in_a_compact_form(env):
    client, services, _ = env
    services.bank.add_many([q("circles-0", "circles", "hard"), q("percentages-0", "percentages", "easy")])
    rows = [att("circles", False, 150, ref="circles-0") for _ in range(4)] + [att("circles", True, 100) for _ in range(2)] + [att("percentages", True, 30) for _ in range(5)]
    services.attempts.add_many(rows)
    snap = snapshot(services)
    assert snap["answers"] == 11 and snap["accuracy"] == round(7 / 11, 2)
    weak = snap["weakest"][0]
    assert weak["skill"] == "Circles" and weak["accuracy"] < 0.5 and weak["avg_seconds"] > 100
    assert snap["recent_misses"][0]["skill"] == "Circles" and snap["recent_misses"][0]["you_answered"] == "A" and snap["recent_misses"][0]["correct"] == "B"
    assert snap["plan"]["rules"] == DEFAULT_RULES.to_dict() and "prediction" in snap
    assert len(json.dumps(snap)) < 6000                                              # it is sent with every message, so it stays small


def test_the_snapshot_includes_what_the_student_has_been_asking_about(env):
    client, services, _ = env
    services.bank.add_many([q("circles-0", "circles", "easy")])
    client.post("/api/practice/explain", json={"question_id": "circles-0", "answer": "A"})
    snap = snapshot(services)
    assert snap["you_asked_about"][0]["skill"] == "Circles" and snap["you_asked_about"][0]["times"] == 1


# ---- what the tutor may change ---------------------------------------------------------------------------

def test_actions_change_the_rules_within_limits_and_report_what_changed(env):
    client, services, _ = env
    done = apply_actions(services, [{"type": "set_rules", "right": 3, "window": 4, "min_n": 4}])
    assert services.study.rules() == Rules(3, 4, 4, 3)
    assert any("3 of your last 4" in line for line in done)
    apply_actions(services, [{"type": "set_rules", "right": 50}])                    # too much: clamped, not refused
    assert services.study.rules().right <= services.study.rules().window


def test_unknown_or_malformed_actions_do_nothing(env):
    client, services, _ = env
    before = services.study.rules()
    assert apply_actions(services, [{"type": "delete_everything"}, {"type": "set_rules", "right": "lots"}, "nonsense", None]) == []
    assert services.study.rules() == before


def test_the_tutor_can_narrow_the_plan_and_reset_it(env):
    client, services, _ = env
    for skill in (s.id for s in SAT_PACK.skills()):
        services.bank.add_many([q(f"{skill}-0", skill, "hard")])
    services.attempts.add_many([att("circles", i % 4 == 0, i=[i]) for i in range(30)])
    done = apply_actions(services, [{"type": "set_prefs", "difficulty": ["hard"], "max_units": 5}])
    assert services.study.prefs().levels == ("hard",) and services.study.prefs().max_units == 5 and done
    assert services.study.progress()[1] == 5
    apply_actions(services, [{"type": "reset_plan"}])
    assert services.study.prefs() == Prefs() and services.study.rules() == DEFAULT_RULES


def test_replies_are_read_from_json_even_when_the_model_wraps_it():
    reply, actions = parse_reply('Sure!\n```json\n{"reply": "Done.", "actions": [{"type": "set_rules", "right": 3}]}\n```')
    assert reply == "Done." and actions == [{"type": "set_rules", "right": 3}]
    assert parse_reply("just words") == ("just words", [])


def test_the_words_alone_can_speed_a_plan_up_when_the_tutor_is_unreachable():
    assert keyword_actions("I'm short on time, speed up my plan")[0]["type"] == "set_rules"
    assert keyword_actions("what have I been messing up on?") == []


# ---- the conversation ----------------------------------------------------------------------------------------

def test_chatting_gives_an_answer_from_the_numbers_and_applies_the_change(env):
    client, services, holder = env
    services.bank.add_many([q("circles-0", "circles", "hard")])
    services.attempts.add_many([att("circles", False, 150, ref="circles-0") for _ in range(5)])
    seen = {}

    class Spy(FakeLLM):
        async def __call__(self, task, system, messages, **kw):
            seen["system"], seen["user"] = system, messages[-1]["content"]
            return await super().__call__(task, system, messages, **kw)

    holder["llm"] = Spy(json.dumps({"reply": "You keep missing Circles, and it takes you 2:30 each.", "actions": [{"type": "set_rules", "right": 3, "window": 4, "min_n": 4}]}))
    got = client.post("/api/coach/chat", json={"message": "what am I messing up on? also I'm short on time"}).json()
    assert "Circles" in got["reply"] and got["changes"] and services.study.rules() == Rules(3, 4, 4, 3)
    assert "Circles" in seen["user"] and "you_answered" in seen["user"]                 # the model was given the real misses
    assert "never" in seen["system"].lower()                                           # and told what it may not do
    assert client.get("/api/coach").json()["log"][-1]["text"] == got["reply"]


def test_without_a_reachable_tutor_the_numbers_still_answer_the_question(env):
    client, services, holder = env
    services.attempts.add_many([att("circles", False, 150) for _ in range(5)] + [att("percentages", True, 20) for _ in range(5)])
    holder["llm"] = FakeLLM(exc=LlmUnavailable("network", "offline"))
    got = client.post("/api/coach/chat", json={"message": "what have I been getting wrong?"}).json()
    assert "Circles" in got["reply"] and got["changes"] == []


def test_the_chat_needs_a_message_and_a_clear_button_restores_the_default_rules(env):
    client, services, _ = env
    assert client.post("/api/coach/chat", json={"message": ""}).status_code == 422
    services.study.set_rules(Rules(2, 3, 2, 0))
    got = client.post("/api/coach/rules/reset").json()
    assert got["rules"]["default"] is True and services.study.rules() == DEFAULT_RULES


def test_the_exact_request_math_plan_hard_geometry_and_the_questions_that_take_longest_is_carried_out(env):
    client, services, _ = env
    from supertutor.pack import SAT_PACK as pack

    services.bank.add_many([q(f"{sk.id}-q", sk.id) for d in pack.domains for sk in d.skills])
    snap = snapshot(services)
    ids = {a["id"]: a for a in snap["areas"]}
    assert "geometry-and-trigonometry" in ids and any(s["id"] == "circles" for s in ids["geometry-and-trigonometry"]["skills"])   # the tutor can see the ids
    services.attempts.add_many([att("right-triangles-and-trigonometry", True, seconds=209) for _ in range(3)] + [att("area-and-volume", True, seconds=137) for _ in range(3)] + [att("circles", True, seconds=60) for _ in range(3)])
    done = apply_actions(services, [{"type": "set_prefs", "section": "math", "areas": ["geometry-and-trigonometry"], "difficulty": ["hard"], "slow_first": True}])
    assert done and "longest first" in done[0]
    prefs = services.study.prefs()
    assert prefs.section == "math" and prefs.areas == ("geometry-and-trigonometry",) and prefs.levels == ("hard",) and prefs.slow_first
    plan = [u.skill_id for u in services.study.units()]
    assert plan[:3] == ["right-triangles-and-trigonometry", "area-and-volume", "circles"] and set(plan) <= {"right-triangles-and-trigonometry", "area-and-volume", "circles", "lines-angles-and-triangles"}
