import pytest

from supertutor.bank import BankQuestion, Choice
from supertutor.grading import grade


def grid(key: str) -> BankQuestion:
    return BankQuestion(id="g", skill_id="linear-functions", kind="grid_in", stem_latex="$x$", key=key, source="t")


def mcq(key: str) -> BankQuestion:
    return BankQuestion(
        id="m", skill_id="linear-functions", kind="mcq", stem_latex="$x$", key=key, source="t",
        choices=[Choice(label=c, text_latex=c) for c in "ABCD"],
    )


@pytest.mark.parametrize("answer", ["0.5", ".5", "1/2", " 1/2 ", "2/4"])
def test_grid_in_accepts_equivalent_forms_of_one_half(answer):
    assert grade(grid("1/2"), answer) is True


@pytest.mark.parametrize("answer", ["0.51", "1/3", "", "abc"])
def test_grid_in_rejects_wrong_answers(answer):
    assert grade(grid("1/2"), answer) is False


def test_negative_fraction_key_accepts_decimal():
    assert grade(grid("-3/4"), "-0.75") is True


def test_mcq_is_case_insensitive_and_exact():
    assert grade(mcq("B"), "b") is True
    assert grade(mcq("B"), "C") is False
    assert grade(mcq("B"), "") is False


def _grid(key):
    from supertutor.bank import BankQuestion

    return BankQuestion(id="g", skill_id="linear-functions", kind="grid_in", stem_latex="x", key=key, source="t")


def test_grid_in_key_may_list_several_accepted_forms():
    from supertutor.grading import grade

    q = _grid("-13/6; -2.166; -2.167")
    assert grade(q, "-13/6") and grade(q, "-2.167") and grade(q, "−13/6") and not grade(q, "-2")
    assert grade(_grid("15.75, 63/4"), "63/4") and grade(_grid("44 or 36"), "36")


def test_thousands_separators_are_one_number_not_a_list():
    from supertutor.grading import grade

    assert grade(_grid("93,312"), "93312") and grade(_grid("93312"), "93,312") and not grade(_grid("93,312"), "93")


def test_a_long_decimal_that_fills_the_box_is_accepted_cut_short_or_rounded():
    q = grid(".1764, .1765, 3/17")
    assert grade(q, "0.176") and grade(q, ".1765") and grade(q, ".1764")
    assert not grade(q, ".176")    # does not fill the box
    assert not grade(q, "0.177")   # neither cut short nor rounded
    neg = grid("-2/3")
    assert grade(neg, "-.6666") and grade(neg, "-.6667") and grade(neg, "-0.666") and grade(neg, "-0.667")
    assert not grade(neg, "-.666")


def test_halves_round_away_from_zero():
    assert grade(grid("1/16"), "0.063") and grade(grid("5/16"), "0.313") and grade(grid("-1/16"), "-0.063")
    assert grade(grid("1/16"), "0.062")  # cut short is fine too


def test_exponent_and_overlong_answers_are_wrong_at_once():
    import time

    from supertutor.grading import _as_fraction

    start = time.monotonic()
    assert _as_fraction("1e99999999") is None and _as_fraction("9" * 5000) is None
    assert time.monotonic() - start < 0.1 and _as_fraction("3/4") == _as_fraction("0.75")
