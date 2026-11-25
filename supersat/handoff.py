"""Copy/paste prompts that make Claude in Chrome export a student's practice history."""

from __future__ import annotations

from typing import Literal

Source = Literal["compass", "bluebook", "generic"]

_EXAMPLE = """{
  "schema": "sat-history/v1",
  "source": "compass",
  "exported_at": "2026-11-20",
  "attempts": [
    {"test_or_set": "Practice Test 1", "date": "2026-10-01", "section": "math",
     "domain": "Algebra", "skill": "Linear functions", "difficulty": "medium",
     "question_text": null, "student_answer": "B", "correct_answer": "C",
     "correct": false, "time_seconds": 62}
  ]
}"""

_WHERE = {
    "compass": (
        "Compass Prep",
        "I am logged in to my Compass Prep account. Start at the Homework page, then open every "
        "completed question set and every completed practice test (look for score reports and "
        "question-by-question review pages).",
    ),
    "bluebook": (
        "Bluebook",
        "I am logged in to College Board's Bluebook / My Practice. Open each completed practice "
        "test and its question-by-question score report.",
    ),
    "generic": (
        "my SAT prep site",
        "I am logged in to my SAT prep site. Open every completed question set and practice test "
        "and its question-by-question review.",
    ),
}

_TEMPLATE = """You are helping me export my past SAT practice results from {name} so a study app can read them.

{where}

For EVERY question I answered, record one entry. Work through the pages yourself; I will not click anything.

Rules:
- Output ONE JSON object in a ```json code block, and nothing else after it.
- Use exactly this schema, "sat-history/v1". Example with one entry:

```json
{example}
```

- "section" is "rw" (Reading & Writing) or "math". "domain" and "skill" are the SAT domain and skill names shown on the site.
- "correct" is true or false. If a field is not shown on the page, use null. Do not guess.
- Copy question text only if it is shown; keep math as LaTeX in $...$.
- If the list is long, stop after about 60 entries and end your message with the single word CONTINUE. When I reply "continue", output the next batch as a new complete JSON object with the same schema.
"""


def build_handoff_prompt(source: Source) -> str:
    name, where = _WHERE[source]
    return _TEMPLATE.format(name=name, where=where, example=_EXAMPLE)


def build_fix_prompt(errors: list[str]) -> str:
    listed = "\n".join(f"- {e}" for e in errors)
    return (
        "The study app could not read your last JSON. Problems found:\n"
        f"{listed}\n\n"
        "Fix these and send only the corrected JSON (same sat-history/v1 schema) in a ```json code block."
    )
