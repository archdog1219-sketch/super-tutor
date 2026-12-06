"""Rhetorical-synthesis questions give the student's notes as bullet points, one fact each, exactly as on the real test.

The questions in the bank often hold the notes as one run-on paragraph. This splits them back into one bullet per fact when the
question is shown, without touching what is stored.
"""

from __future__ import annotations

import re

# A full stop after these does not end a sentence.
_ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "st", "jr", "sr", "vs", "inc", "ltd", "co", "no", "nos", "fig", "approx", "ca", "c", "etc",
    "u.s", "u.k", "e.g", "i.e", "a.m", "p.m", "gen", "col", "capt", "lt", "sgt", "rev", "hon", "mt", "ft", "dept", "est", "vol", "ed",
}
_BULLET = re.compile(r"^\s*(?:[••●▪*\-–]\s+)")
_HEADER = re.compile(r"notes", re.IGNORECASE)


def _is_boundary(before: str, after: str) -> bool:
    """True when the full stop between ``before`` and ``after`` really ends a sentence."""
    if not after or not (after[0].isupper() or after[0].isdigit() or after[0] in "“\"‘'("):
        return False
    if after[0] == "(" and after[1:2].isdigit():
        return False  # a title followed by its year, such as: O Pioneers! (1913)
    last = before.rstrip(".!?").split()[-1].lower().strip("\"“”‘’'()") if before.rstrip(".!?").split() else ""
    if before.endswith(".") and (last in _ABBREVIATIONS or (len(last) == 1 and last.isalpha())):
        return False
    return True


def split_facts(text: str) -> list[str]:
    facts: list[str] = []
    start = 0
    for m in re.finditer(r"([.!?][”\"’')]*)\s+", text):
        # the test needs only the last word before the stop and the first characters after it (slicing the whole text was quadratic)
        if _is_boundary(text[max(start, m.end(1) - 80) : m.end(1)], text[m.end() : m.end() + 2]):
            facts.append(text[start : m.end(1)].strip())
            start = m.end()
    tail = text[start:].strip()
    if tail:
        facts.append(tail)
    return facts


def bulletize_notes(passage: str | None) -> str | None:
    """The question's notes as a bulleted list under their heading. Anything that is not a notes passage comes back unchanged."""
    if not passage or "\n\n" not in passage.strip():
        return passage
    heading, _, body = passage.strip().partition("\n\n")
    if not _HEADER.search(heading) or len(heading) > 220:
        return passage
    lines = [ln for ln in body.splitlines() if ln.strip()]
    if lines and all(_BULLET.match(ln) for ln in lines):
        facts = [_BULLET.sub("", ln).strip() for ln in lines]
    else:
        facts = split_facts(" ".join(lines))
    if len(facts) < 2:
        return passage
    return heading.strip() + "\n\n" + "\n".join(f"- {f}" for f in facts)
