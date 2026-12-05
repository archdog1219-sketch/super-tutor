"""Deterministic answer grading; no model is involved."""

from __future__ import annotations

from fractions import Fraction
import re

from supertutor.bank import BankQuestion


def _as_fraction(text: str) -> Fraction | None:
    text = text.strip().replace(" ", "")
    if len(text) > 40 or "e" in text.lower():  # no SAT answer is that long or in exponent form (1e9999999 would take minutes)
        return None
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError):
        return None


_THOUSANDS = re.compile(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?")


def _alternatives(key: str) -> list[str]:
    """A grid-in key may list several accepted forms: ``-13/6; -2.166``, ``15.75, 63/4`` or ``44 or 36``."""
    key = key.replace("\u2212", "-").strip()
    if _THOUSANDS.fullmatch(key):
        return [key.replace(",", "")]
    return [part.strip() for part in re.split(r";|,|\bor\b", key) if part.strip()]


def grade(q: BankQuestion, answer: str) -> bool:
    answer = (answer or "").strip()
    if not answer:
        return False
    if q.kind == "mcq":
        return answer.upper() == q.key.strip().upper()
    answer = answer.replace("\u2212", "-")
    if _THOUSANDS.fullmatch(answer):
        answer = answer.replace(",", "")
    given = _as_fraction(answer)
    for option in _alternatives(q.key):
        wanted = _as_fraction(option)
        if given is not None and wanted is not None:
            if given == wanted:
                return True
        elif answer.casefold() == option.casefold():
            return True
    return given is not None and _fills_the_box(answer, given, q.key)


_DECIMAL = re.compile(r"-?\d*\.(\d+)")


def _fills_the_box(answer: str, given: Fraction, key: str) -> bool:
    """The SAT accepts a long decimal cut short or rounded, as long as it fills the whole answer box
    (5 characters, 6 with a minus sign): 3/17 may be entered as .1764, .1765 or 0.176."""
    m = _DECIMAL.fullmatch(answer)
    if not m or len(answer) != (6 if answer.startswith("-") else 5):
        return False
    places = len(m.group(1))
    step = Fraction(1, 10**places)
    options = _alternatives(key)
    # Round from the exact value (a fraction like 3/17), not from an already-rounded decimal in the key like .1765.
    exact_forms = [o for o in options if "." not in o] or options
    for option in exact_forms:
        exact = _as_fraction(option)
        if exact is None or exact == given:
            continue
        cut = Fraction(int(exact / step)) * step  # toward zero, like truncating digits
        q = exact / step
        rounded = Fraction(int(q + Fraction(1, 2)) if q >= 0 else -int(-q + Fraction(1, 2))) * step  # half away from zero, as people round
        if given in (cut, rounded):
            return True
    return False
