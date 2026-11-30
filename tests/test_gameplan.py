from supertutor.attempts import Attempt
from supertutor.gameplan import RW_ORDER, build_gameplan
from supertutor.pack import SAT_PACK


def att(skill, secs, ok=True):
    return Attempt(skill_id=skill, correct=ok, occurred_at=1.0, source="practice", question_ref=None, time_seconds=secs)


def many(skill, secs, right, wrong=0):
    return [att(skill, secs, True) for _ in range(right)] + [att(skill, secs, False) for _ in range(wrong)]


def test_no_data_says_what_is_needed_and_builds_nothing_misleading():
    plan = build_gameplan([], SAT_PACK)
    assert plan["ready"] is False and "timer on" in plan["message"] and plan["rw"]["order"][0]["why"].startswith("Not enough")


def test_the_reading_plan_starts_with_the_content_area_that_wins_most_per_minute_and_says_where_it_is():
    rows = (many("boundaries", 40, 9, 1)                # Standard English Conventions: quick and right
            + many("words-in-context", 110, 3, 3)       # Craft and Structure: slow and shaky
            + many("central-ideas-and-details", 70, 5, 1)   # Information and Ideas: fine
            + many("transitions", 50, 4, 2))            # Expression of Ideas
    plan = build_gameplan(rows, SAT_PACK)
    order = plan["rw"]["order"]
    assert order[0]["name"] == "Standard English Conventions" and order[0]["questions"] == "about 16 to 22"
    assert [o["name"] for o in order][-1] == "Craft and Structure" and plan["rw"]["leave_for_last"] == ["Craft and Structure"]
    assert any("Leave Craft and Structure (questions about 1 to 8)" in n for n in plan["rw"]["notes"])
    assert plan["ready"] is True


def test_reading_areas_are_listed_in_the_order_they_appear_on_the_test():
    plan = build_gameplan(many("boundaries", 40, 5), SAT_PACK)
    assert [a["first"] for a in plan["rw"]["areas"]] == [lo for _, lo, _ in RW_ORDER] == sorted(lo for _, lo, _ in RW_ORDER)


def test_math_names_what_to_grab_and_what_to_park_and_a_move_on_time():
    rows = many("percentages", 50, 8, 0) + many("circles", 170, 1, 4)
    plan = build_gameplan(rows, SAT_PACK)
    m = plan["math"]
    assert "Percentages" in m["grab"] and "Circles" in m["park"]
    assert any("Move on at about" in n for n in m["notes"]) and m["move_on_at"] >= 120


def test_time_budget_matches_the_digital_test_and_outliers_do_not_distort():
    plan = build_gameplan(many("boundaries", 99999, 3), SAT_PACK)
    assert plan["budget"]["math"]["per_question"] == 95 and plan["budget"]["rw"]["per_question"] == 71
    assert plan["rw"]["areas"][2]["avg"] == 300
