"""The tutor: sees the question on screen, never gives away an open question, edits the plan, builds sets, and spends few tokens."""

from __future__ import annotations

import json
import time

from supertutor.attempts import Attempt
from supertutor.knowledge import SKILL_NOTES, catalog, note_for
from supertutor.pack import SAT_PACK
from tests.test_api import Spy, env, question  # noqa: F401  (env is a fixture)

Q_NOTE = "Solve $x+1=2$."


def chat(client, message, **extra):
    return client.post("/api/tutor/chat", json={"message": message, **extra})


def ask_prompt(spy, i=-1):
    return spy.calls[i][2][-1]["content"], spy.calls[i][1], spy.calls[i][0]


def answer(services, qid, given, correct, seconds=40):
    services.attempts.add_many([Attempt(skill_id="linear-equations-in-one-variable", correct=correct, occurred_at=time.time(), source="practice", question_ref=qid,
                                        student_answer=given, correct_answer="B", time_seconds=seconds, dedupe_seed=f"{qid}{given}{seconds}")])


def test_every_skill_has_a_note_and_the_catalogue_names_every_skill():
    ids = {s.id for s in SAT_PACK.skills()}
    assert set(SKILL_NOTES) == ids
    assert all(i in catalog() for i in ids)
    assert "Desmos" in note_for("systems-of-two-linear-equations-in-two-variables") and note_for("nope") == ""


def test_an_open_question_is_shown_without_its_answer_and_the_tutor_is_told_to_keep_it_back(env):
    client, services, holder = env
    services.bank.add_many([question()])
    holder["llm"] = spy = Spy(text="That's a one-step equation: undo the +1.")
    r = chat(client, "What is this about?", question_id="q1")
    assert r.status_code == 200 and "undo the +1" in r.json()["reply"]
    prompt, system, task = ask_prompt(spy)
    assert Q_NOTE in prompt and "On the student's screen" in prompt
    assert "correct answer" not in prompt.lower() and "Official explanation" not in prompt          # nothing about the answer is sent
    assert "NOT answered it yet" in system and "open Hint" in system
    assert task.value == "tutor"                                                                       # the cheap, fast model for ordinary chat


def test_a_reply_that_gives_the_answer_of_an_open_question_is_replaced(env):
    client, services, holder = env
    services.bank.add_many([question()])
    for leak in ("The correct answer is B.", "You should choose B."):
        holder["llm"] = Spy(text=leak)
        out = chat(client, "just tell me", question_id="q1").json()["reply"]
        assert leak not in out and "open Hint" in out


def test_after_the_question_is_answered_the_tutor_sees_the_answer_timing_and_official_explanation(env):
    client, services, holder = env
    base = question()
    services.bank.add_many([base.model_copy(update={"rationale_text": "Subtract 1 from both sides."})])
    answer(services, "q1", "A", False, seconds=200)
    holder["llm"] = spy = Spy(text="You rushed the sign.")
    chat(client, "why was I wrong?", question_id="q1", explanation="Because you added.", answered=True)
    prompt, system, _ = ask_prompt(spy)
    assert "correct answer is B" in prompt and "wrong" in prompt and "3:20" in prompt
    assert "Subtract 1 from both sides." in prompt and "Because you added." in prompt
    assert "may discuss its answer" in system and "NOT answered" not in system


def test_ordinary_chat_is_cheap_no_study_data_no_catalogue_no_json_format(env):
    client, services, holder = env
    holder["llm"] = spy = Spy(text="A semicolon joins two complete sentences.")
    chat(client, "When do I use a semicolon?")
    prompt, system, task = ask_prompt(spy)
    assert "Study data" not in prompt and "Ids:" not in system and "ONLY JSON" not in system and "```desmos" not in system
    assert len(system.split()) < 135 and task.value == "tutor"   # grew a little: formatting + "stick with the student's chosen method" rules apply to every reply


def test_math_gets_the_desmos_guide_and_the_calculator_contents_and_planning_gets_data_and_ids(env):
    client, services, holder = env
    holder["llm"] = spy = Spy(text="Type both lines.")
    chat(client, "how do I use desmos to find where lines cross?", calculator=["y=2x+1"])
    prompt, system, _ = ask_prompt(spy)
    assert "```desmos" in system and "y=2x+1" in prompt
    holder["llm"] = spy = Spy(text=json.dumps({"reply": "Done.", "actions": []}))
    chat(client, "change my study plan to focus on geometry")
    prompt, system, task = ask_prompt(spy)
    assert "Study data" in prompt and "geometry-and-trigonometry" in system and "ONLY JSON" in system and task.value == "coach"


def test_the_history_is_short_and_trimmed(env):
    client, services, holder = env
    for i in range(10):
        services.coach.add("student", f"q{i} " + "x" * 2000)
        services.coach.add("tutor", f"a{i}")
    holder["llm"] = spy = Spy(text="ok")
    chat(client, "hi")
    msgs = spy.calls[0][2]
    assert len(msgs) <= 7 and all(len(m["content"]) <= 600 + 40 for m in msgs[:-1])


def test_the_tutor_can_change_the_plan_through_checked_actions(env):
    client, services, holder = env
    holder["llm"] = Spy(text=json.dumps({"reply": "I made it quicker.", "actions": [{"type": "set_rules", "right": 3, "window": 4, "min_n": 3, "hard_min": 2}, {"type": "launch_missiles"}]}))
    r = chat(client, "make my study plan faster").json()
    assert r["reply"] == "I made it quicker." and any("3 of the last 4" in c or "3 of" in c for c in r["changes"])
    assert services.study.rules().right == 3


def test_the_tutor_builds_a_set_from_the_bank_for_free_and_it_can_be_practised(env):
    client, services, holder = env
    services.bank.add_many([question("a1").model_copy(update={"difficulty": "hard"}), question("a2").model_copy(update={"difficulty": "hard"}), question("a3", "circles").model_copy(update={"difficulty": "easy"})])
    holder["llm"] = spy = Spy(text=json.dumps({"reply": "Here's your set.", "actions": [{"type": "make_set", "title": "Hard linear", "from": "bank", "count": 2, "skills": ["linear-functions"], "difficulty": ["hard"]}]}))
    r = chat(client, "make me a set of 2 hard linear function questions").json()
    assert len(spy.calls) == 1                                                                         # the bank answered it: no second AI call
    (made,) = r["sets"]
    assert made["title"] == "Hard linear" and made["count"] == 2 and made["desmos"] is False
    got = {client.post("/api/practice/next", json={"set_id": made["id"], "exclude": []}).json()["id"] for _ in range(3)}
    assert got <= {"a1", "a2"}
    assert client.get("/api/sets").json()["sets"][0]["id"] == made["id"] and client.get(f"/api/sets/{made['id']}").json()["count"] == 2
    assert client.post("/api/practice/next", json={"set_id": "set-nope"}).status_code == 404


def test_a_set_with_specific_conditions_is_written_new_and_a_desmos_set_gets_methods(env):
    client, services, holder = env
    holder["llm"] = spy = Spy(text="")
    reply = json.dumps({"reply": "Writing it.", "actions": [{"type": "make_set", "title": "Circles with Desmos", "from": "new", "count": 3, "skills": ["circles"],
                                                              "instructions": "use sector areas with a central angle of 72 degrees", "desmos": True}]})
    q = {"skill_id": "circles", "difficulty": "hard", "stem": "A sector has central angle 72 degrees and radius 5. Area?", "choices": ["5", "$5\\pi$", "10", "25"], "answer": "B", "method": "1. Type the formula."}
    outputs = iter([reply, json.dumps({"questions": [q]})])

    async def scripted(task, system, messages, **kw):
        spy.calls.append((task, system, messages, kw))
        from supertutor.llm.types import Completion
        return Completion(text=next(outputs), model="m", input_tokens=1, output_tokens=1)

    holder["llm"] = scripted
    r = chat(client, "create a desmos set of 3 circle questions about 72 degree sectors").json()
    (made,) = r["sets"]
    assert made["desmos"] is True and made["count"] == 1
    writer_prompt = spy.calls[1][2][-1]["content"]
    assert "72 degrees" in writer_prompt and "circles" in writer_prompt
    qid = services.sets.get(made["id"])["question_ids"][0]
    stored = services.bank.get(qid)
    assert stored.tool == "desmos" and stored.generated and stored.desmos_method


def test_a_conversational_request_for_one_practice_question_also_builds_a_set(env):
    """Phrasings like "pull up a similar question" never match the old plural "practice questions" wording,
    but the student still needs a real, gradable question screen rather than the tutor inventing one in chat."""
    client, services, holder = env
    services.bank.add_many([question("b1").model_copy(update={"difficulty": "easy"})])
    holder["llm"] = spy = Spy(text=json.dumps({"reply": "Here's a similar one.", "actions": [
        {"type": "make_set", "title": "Practice set", "from": "bank", "count": 1, "skills": ["linear-functions"]}]}))
    r = chat(client, "can you pull up a similar question for me so I can check my answer first").json()
    assert "Ids:" in spy.calls[0][1]                                                                      # actions_mode turned on
    (made,) = r["sets"]
    assert made["count"] == 1


def test_bad_input_is_refused(env):
    client, *_ = env
    assert chat(client, "   ").status_code == 422
    assert chat(client, "x" * 2001).status_code == 422
    assert client.get("/api/tutor/log").json()["log"] == []


def test_stating_the_correct_value_of_an_open_question_counts_as_giving_it_away():
    from supertutor.bank import BankQuestion, Choice
    from supertutor.explain import reveals_answer

    q = BankQuestion(id="t", skill_id="lines-angles-and-triangles", kind="mcq", difficulty="easy", source="t",
                     stem_latex="Triangle RST is similar to triangle XYZ. What is the measure of angle Z?",
                     choices=[Choice(label=l, text_latex=t) for l, t in zip("ABCD", ["$45^{\\circ}$", "$90^{\\circ}$", "$120^{\\circ}$", "$135^{\\circ}$"])], key="D")
    assert reveals_answer("S matches Z, and angle S is given as 135°.", q)
    assert not reveals_answer("Compare the choices 45, 90, 120 and 135 degrees.", q)
    assert not reveals_answer("Corresponding angles of similar triangles are equal.", q)


def test_the_official_working_of_a_numeric_starter_question_is_never_shown_before_it_is_answered():
    import json
    from pathlib import Path

    from supertutor.bank import BankQuestion
    from supertutor.explain import reveals_answer

    rows = [json.loads(l) for l in (Path(__file__).parents[1] / "supertutor/seed/starter/questions.jsonl").read_text().splitlines() if l.strip()]
    for row in rows:
        q = BankQuestion(**{k: v for k, v in row.items() if k in BankQuestion.model_fields})
        if q.id.startswith("starter-m") and q.id != "starter-m16":  # m16's answer is a sentence: left to the prompt rules
            assert reveals_answer(q.rationale_text or "", q), q.id
        assert reveals_answer(f"{q.key} is correct.", q) and reveals_answer(f"It's {q.key}.", q), q.id
        others = ", ".join(c for c in "ABCD" if c != q.key)
        assert reveals_answer(f"Rule out {others}.", q), q.id


def test_a_fraction_or_a_choice_named_at_the_end_of_a_sentence_still_counts_as_giving_it_away():
    from supertutor.bank import BankQuestion, Choice
    from supertutor.explain import reveals_answer

    q = BankQuestion(id="t", skill_id="probability-and-conditional-probability", kind="mcq", difficulty="easy", source="t",
                     stem_latex="A bag has 3 red and 2 blue marbles. What is the probability of red?",
                     choices=[Choice(label=l, text_latex=t) for l, t in zip("ABCD", ["$\\frac{2}{5}$", "$\\frac{3}{5}$", "$\\frac{1}{5}$", "1"])], key="B")
    for reply in ("The probability is 3/5.", "So it works out to 0.6.", "Stick with B.", "Definitely B", "Choice B it is."):
        assert reveals_answer(reply, q), reply
    assert not reveals_answer("Count the red marbles, then count all the marbles.", q)


def test_the_word_a_is_not_mistaken_for_choice_a():
    from supertutor.bank import BankQuestion, Choice
    from supertutor.explain import reveals_answer

    q = BankQuestion(id="t", skill_id="linear-functions", kind="mcq", difficulty="easy", source="t", stem_latex="Which is a line?",
                     choices=[Choice(label=l, text_latex=t) for l, t in zip("ABCD", ["one", "two", "three", "four"])], key="A")
    for reply in ("It is a good idea to sketch it.", "Pick a point on the line.", "Only a few steps.", "Choose a variable first."):
        assert not reveals_answer(reply, q), reply
    assert reveals_answer("It is A.", q) and reveals_answer("Pick A.", q)


def test_naming_the_right_choice_alongside_another_is_not_giving_it_away():
    from supertutor.bank import BankQuestion, Choice
    from supertutor.explain import reveals_answer

    q = BankQuestion(id="t", skill_id="linear-functions", kind="mcq", difficulty="easy", source="t", stem_latex="Which is a line?",
                     choices=[Choice(label=l, text_latex=t) for l, t in zip("ABCD", ["one", "two", "three", "four"])], key="A")
    for reply in ("Only A and C mention the date.", "Definitely A or C, not the others.", "Stick with A or B?", "Choice A it is not."):
        assert not reveals_answer(reply, q), reply
    assert reveals_answer("Only A survives.", q) and reveals_answer("Stick with A.", q)


def test_naming_the_right_choice_then_dismissing_another_is_still_a_give_away():
    from supertutor.bank import BankQuestion, Choice
    from supertutor.explain import reveals_answer

    q = BankQuestion(id="t", skill_id="linear-functions", kind="mcq", difficulty="easy", source="t", stem_latex="Which is a line?",
                     choices=[Choice(label=l, text_latex=t) for l, t in zip("ABCD", ["one", "two", "three", "four"])], key="C")
    for reply in ("It's C, A was close.", "Definitely C, D is the trap.", "Only C, D fails.", "Lock in C, A loses.", "It's C and B is wrong.", "It's C and (B) is wrong.",
                  "Definitely C and D loses.", "It's C and B isn't it."):
        assert reveals_answer(reply, q), reply
    assert not reveals_answer("Only C and A mention the date.", q)


def test_a_question_tried_before_but_open_again_on_screen_keeps_its_answer_hidden(env):
    client, services, holder = env
    services.bank.add_many([question().model_copy(update={"rationale_text": "Subtract 1 from both sides."})])
    answer(services, "q1", "A", False, seconds=200)  # an earlier sitting
    holder["llm"] = spy = Spy(text="The answer is B.")
    reply = chat(client, "what is it?", question_id="q1")  # the set was opened again: the page says not answered
    prompt, system, _ = ask_prompt(spy)
    assert "correct answer is B" not in prompt and "Subtract 1" not in prompt and "NOT answered" in system
    assert "The answer is B." not in reply.json()["reply"]


def test_the_page_alone_cannot_unlock_the_answer_of_a_question_never_tried(env):
    client, services, holder = env
    services.bank.add_many([question()])
    holder["llm"] = spy = Spy(text="Think about it.")
    chat(client, "what is it?", question_id="q1", answered=True)
    prompt, system, _ = ask_prompt(spy)
    assert "correct answer is" not in prompt and "NOT answered" in system


def test_naming_the_right_choice_by_position_or_as_your_answer_counts():
    from supertutor.bank import BankQuestion, Choice
    from supertutor.explain import reveals_answer

    q = BankQuestion(id="t", skill_id="linear-functions", kind="mcq", difficulty="easy", source="t", stem_latex="Which is a line?",
                     choices=[Choice(label=l, text_latex=t) for l, t in zip("ABCD", ["one", "two", "three", "four"])], key="C")
    assert reveals_answer("Go with the third choice.", q) and reveals_answer("C is your answer.", q) and reveals_answer("C's your answer.", q)
    assert not reveals_answer("Is C your answer? Check.", q)
    assert not reveals_answer("Compare the first choice with the third choice.", q)


def test_possessives_are_not_dismissals_and_curly_apostrophes_are_read():
    from supertutor.bank import BankQuestion, Choice
    from supertutor.explain import reveals_answer

    q = BankQuestion(id="t", skill_id="linear-functions", kind="mcq", difficulty="easy", source="t", stem_latex="Which is a line?",
                     choices=[Choice(label=l, text_latex=t) for l, t in zip("ABCD", ["one", "two", "three", "four"])], key="A")
    for reply in ("Only A and C's graphs cross.", "Only A and B's units match."):
        assert not reveals_answer(reply, q), reply
    assert reveals_answer("It\u2019s A.", q) and reveals_answer("It's A and B's wrong.", q)


def test_a_broken_json_reply_is_never_shown_raw_or_acted_on():
    from supertutor.coach import parse_reply

    assert parse_reply('{"reply": "Good question about slopes') [1] == []
    assert parse_reply('{"reply": "Slopes compare rise to run.", "x": [1') == ("Slopes compare rise to run.", [])
    text, actions = parse_reply('{"reply": "Made you a set!", "actions": [{"type": "make_set"')
    assert actions == [] and "Made you a set" not in text and "nothing was changed" in text
    text, actions = parse_reply('{"actions": [{"type": "make_set", "count": 3}], "rep')
    assert actions == [] and "{" not in text
    assert parse_reply("Plain words.") == ("Plain words.", [])


def test_the_answers_c_and_c_it_is_count():
    from supertutor.bank import BankQuestion, Choice
    from supertutor.explain import reveals_answer

    q = BankQuestion(id="t", skill_id="linear-functions", kind="mcq", difficulty="easy", source="t", stem_latex="Which is a line?",
                     choices=[Choice(label=l, text_latex=t) for l, t in zip("ABCD", ["one", "two", "three", "four"])], key="C")
    assert reveals_answer("The answer's C.", q) and reveals_answer("C it is.", q) and reveals_answer("(C) it is!", q)
    assert not reveals_answer("C it is not.", q) and not reveals_answer("ABC it is a start.", q)


def test_the_model_sending_the_wrong_type_where_a_list_belongs_is_ignored():
    from supertutor.study import Prefs

    p = Prefs.from_dict({"levels": True, "areas": 5, "skills": 1.5, "max_units": "x"})
    assert p.levels == () and p.areas == () and p.skills == () and p.max_units is None
    assert Prefs.from_dict({"levels": "hard"}).levels == ("hard",) and Prefs.from_dict([1, 2]).empty


def test_words_then_json_without_a_reply_key_is_not_shown_raw():
    from supertutor.coach import parse_reply

    for raw in ('I made you a set! {"actions":[{"type":"make_set"', 'Sure, here you go:\n{"actions": [{"type": "make_set"}]}'):
        text, actions = parse_reply(raw)
        assert actions == [] and "{" not in text and "made you a set" not in text.lower()


def test_a_set_asked_for_one_skill_as_a_plain_string_uses_that_skill(env):
    import asyncio

    from supertutor.tutor import Tutor

    client, services, holder = env
    services.bank.add_many([question().model_copy(update={"id": f"s{i}", "skill_id": "linear-functions"}) for i in range(3)])
    made, _ = asyncio.run(Tutor(services)._make_set({"from": "bank", "skills": "linear-functions", "count": 2}))
    assert made and all(services.bank.get(i).skill_id == "linear-functions" for i in services.sets.get(made["id"])["question_ids"])
    refused, note = asyncio.run(Tutor(services)._make_set({"from": "bank", "skills": "no-such-skill"}))
    assert refused is None and "couldn't match" in note


def test_a_refused_set_is_a_problem_not_a_change(env):
    client, services, holder = env
    holder["llm"] = Spy(text=json.dumps({"reply": "On it.", "actions": [{"type": "make_set", "from": "bank", "skills": ["no-such-skill"]}]}))
    got = chat(client, "make me a set of foo problems").json()
    assert got["sets"] == [] and got["changes"] == [] and "couldn't match" in got["problems"][0]
    holder["llm"] = Spy(text=json.dumps({"reply": "", "actions": [{"type": "make_set", "from": "bank", "skills": ["no-such-skill"]}]}))
    got = chat(client, "make me another set of foo problems").json()
    assert "couldn't match" in got["reply"] and got["problems"] == []   # an empty reply becomes the notice, so a reload keeps it


def test_more_common_ways_of_giving_the_choice_away_are_caught_and_point_labels_are_not():
    from supertutor.explain import reveals_answer

    q = question().model_copy(update={"key": "C"})
    for leak in ("It must be C.", "The answer has to be C.", "I'd say C.", "You want C here.", "C should be your pick.", "Choice C works.", "Then C, it is."):
        assert reveals_answer(leak, q), leak
    for fine in ("At point C it is easiest to start from the slope.", "Angle C it is the one opposite the long side, so label it first."):
        assert not reveals_answer(fine, q), fine


def test_a_few_more_give_aways_are_caught():
    from supertutor.explain import reveals_answer

    q = question().model_copy(update={"key": "C"})
    for leak in ("The solution is C.", "Looks like C to me.", "Your best bet is C.", "That points to C.", "I'm leaning C, go ahead.", "Trust me, C."):
        assert reveals_answer(leak, q), leak
    for fine in ("Pick a number and test it.", "Compare A and B first.", "Is C plausible? Check the slope.", "Try the choices from the middle."):
        assert not reveals_answer(fine, q), fine


def test_the_give_away_check_stays_fast_on_long_runs_of_spaces():
    import time

    from supertutor.explain import reveals_answer

    q = question().model_copy(update={"key": "C"})
    for text in ("leaning" + " " * 50000 + "x", "trust me" + " , " * 20000, "it is" + " " * 50000 + "x", "C" + " " * 50000 + "it is"):
        start = time.time()
        reveals_answer(text, q)
        assert time.time() - start < 1.0
