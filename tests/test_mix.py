"""Mixed practice: pick a math area and a writing area (or random), then climb easy -> medium -> hard."""

from __future__ import annotations

from tests.test_api import env, q, _answer_n  # noqa: F401  (env is a fixture)

MATH = "geometry-and-trigonometry"
RW = "craft-and-structure"
GEO = "area-and-volume"
CRAFT = "words-in-context"


def ladder(client, math=MATH, rw=RW):
    return client.get("/api/mix", params={"math": math, "rw": rw}).json()


def section(data, name):
    return next(s for s in data["sections"] if s["section"] == name)


def test_a_fresh_mix_starts_each_section_on_easy(env):
    client, *_ = env
    data = ladder(client)
    assert [s["section"] for s in data["sections"]] == ["math", "rw"]
    math = section(data, "math")
    assert math["name"] == "Geometry and Trigonometry"
    assert [(l["level"], l["status"]) for l in math["levels"]] == [("easy", "current"), ("medium", "todo"), ("hard", "todo")]
    assert math["current"] == "easy" and math["mastered"] is False
    assert (data["needed"], data["window"]) == (4, 5)


def test_random_covers_the_whole_section(env):
    client, *_ = env
    data = ladder(client, math="random", rw="random")
    assert section(data, "math")["name"] == "All math areas"
    assert section(data, "rw")["name"] == "All reading and writing areas"


def test_a_bad_area_is_rejected(env):
    client, *_ = env
    assert client.get("/api/mix", params={"math": "craft-and-structure", "rw": "random"}).status_code == 404   # wrong section
    assert client.get("/api/mix", params={"math": "nope", "rw": "random"}).status_code == 404


def test_four_of_five_right_at_a_level_moves_up_to_the_next(env):
    client, services, _ = env
    services.bank.add_many([q("e1", GEO, "easy"), q("m1", GEO, "medium"), q("h1", GEO, "hard")])
    _answer_n(client, "e1", ["B", "B", "B", "B", "A"])
    math = section(ladder(client), "math")
    assert [l["status"] for l in math["levels"]] == ["done", "current", "todo"]
    assert math["current"] == "medium"
    _answer_n(client, "m1", ["B"] * 5)
    _answer_n(client, "h1", ["B"] * 5)
    math = section(ladder(client), "math")
    assert math["mastered"] is True and math["current"] is None
    assert [l["status"] for l in math["levels"]] == ["done"] * 3


def test_three_of_five_is_not_enough(env):
    client, services, _ = env
    services.bank.add_many([q("e1", GEO, "easy")])
    _answer_n(client, "e1", ["B", "B", "B", "A", "A"])
    easy = section(ladder(client), "math")["levels"][0]
    assert easy["status"] == "current" and (easy["correct"], easy["n"]) == (3, 5)
    assert easy["recent"] == [True, True, True, False, False]


def test_only_answers_in_the_chosen_area_count(env):
    client, services, _ = env
    services.bank.add_many([q("e1", GEO, "easy"), q("x1", "linear-functions", "easy")])
    _answer_n(client, "x1", ["B"] * 5)                          # algebra, not the chosen area
    assert section(ladder(client), "math")["levels"][0]["n"] == 0
    assert section(ladder(client, math="random"), "math")["levels"][0]["n"] == 5


def test_next_serves_the_section_at_the_current_level_inside_the_chosen_area(env):
    client, services, _ = env
    services.bank.add_many([q("e1", GEO, "easy"), q("m1", GEO, "medium"), q("a1", "linear-functions", "easy"),
                            q("w1", CRAFT, "easy")])
    body = {"mix": {"math": MATH, "rw": RW}, "section": "math"}
    for _ in range(12):
        assert client.post("/api/practice/next", json=body).json()["id"] == "e1"      # easy, geometry only
    _answer_n(client, "e1", ["B"] * 5)
    assert client.post("/api/practice/next", json=body).json()["id"] == "m1"          # moved up to medium
    got = client.post("/api/practice/next", json={"mix": {"math": MATH, "rw": RW}, "section": "rw"}).json()
    assert got["id"] == "w1"                                                          # the other section


def test_next_falls_back_when_the_level_has_no_questions(env):
    client, services, _ = env
    services.bank.add_many([q("h1", GEO, "hard")])
    got = client.post("/api/practice/next", json={"mix": {"math": MATH, "rw": "random"}, "section": "math"}).json()
    assert got["id"] == "h1"
