"""Lay a reading question out the way the real test does.

On the SAT a passage is shown on the left and, on the right, the instruction ("Which choice most logically completes the text?") sits right above the
answer choices. A passage taken from a book starts with a short description of it, then a break, then the excerpt itself. The questions in the bank often hold
all of this as one run of text, so these functions pull it apart when a question is shown, without changing what is stored.
"""

from __future__ import annotations

import re

from supertutor.notes import split_facts

_INSTRUCTION = re.compile(
    r"^(?:Which|What|How|Why|Based on|According to|As used in|Given|Choose|The student|Under|Following|Considering|In (?:the|this) (?:text|passage|context)|"
    r"The (?:underlined|text|passage|author|narrator|word)|Text \d)\b",
    re.IGNORECASE,
)
_HEADER = re.compile(r"^The following text is (?:adapted )?from\b", re.IGNORECASE)
_DESCRIPTION = re.compile(
    r"^(?:(?:In|At|During|After|Before|Early in|Later in|Near the (?:start|end) of)\s+(?:the|this|an?)\s+(?:poem|novel|story|play|text|passage|excerpt|essay|speech|letter|scene|chapter|"
    r"memoir|book|short story|diary|autobiography|biography|article|speech)\b"
    r"|(?:The|This)\s+(?:narrator|speaker|author|poet|writer|playwright|character|characters|protagonist|main character|passage|text|poem|story|novel|excerpt|play|"
    r"scene|letter|essay)\b"
    r"|Here,|In this\b)",
)
_MAX_DESCRIPTION = 3


def split_instruction(text: str) -> tuple[str, str | None]:
    """(text before, the instruction) when the text ends with a question instruction, else (text, None)."""
    facts = split_facts(text.strip())
    if len(facts) < 2 or not _INSTRUCTION.match(facts[-1].lstrip("*_ ")):
        return text, None
    # An instruction can run to two sentences ("The student wants to ... Which choice ...?"): take back to the first one that fits.
    at = len(facts) - 1
    while at - 1 >= 1 and _INSTRUCTION.match(facts[at - 1]) and facts[at - 1].strip()[-1:] not in ('"', "”") and len(facts) - at < 2:
        at -= 1
    return " ".join(facts[:at]), " ".join(facts[at:])


def separate_excerpt(text: str) -> str:
    """A book excerpt is shown as its short description, a break, then the excerpt."""
    stripped = text.strip()
    if not _HEADER.match(stripped) or "\n\n" in stripped:
        return text
    facts = split_facts(stripped)
    taken = 1
    while taken < len(facts) and taken - 1 < _MAX_DESCRIPTION and _DESCRIPTION.match(facts[taken]):
        taken += 1
    if taken >= len(facts):
        return text
    return " ".join(facts[:taken]) + "\n\n" + " ".join(facts[taken:])


def label_texts(text: str) -> str:
    """Two-text questions: "Text 1" and "Text 2" each stand on their own line, in bold, with a break before the text."""
    if not re.match(r"^\s*Text 1\b", text):
        return text
    out = re.sub(r"^\s*Text 1:?\s*", "**Text 1**\n\n", text)
    m = re.search(r"\bText 2:?\s+", out)   # no leading \s*: that made a long run of spaces quadratic
    return out if not m else out[:m.start()].rstrip() + "\n\n**Text 2**\n\n" + out[m.end():]
