"""Copy/paste prompts that make any AI chat turn a student's past results into the app's history format."""

from __future__ import annotations

from typing import Literal

Source = Literal["practice_test", "prep_course", "other"]

_EXAMPLE = """{
  "schema": "sat-history/v1",
  "source": "practice_test",
  "exported_at": "2026-11-20",
  "attempts": [
    {"test_or_set": "Practice Test 1", "date": "2026-10-01", "section": "math",
     "domain": "Algebra", "skill": "Linear functions", "difficulty": "medium",
     "question_text": null, "student_answer": "B", "correct_answer": "C",
     "correct": false, "time_seconds": 62}
  ]
}"""

_WHERE = {
    "practice_test": (
        "a practice test (Bluebook, a College Board practice test, or a printed or school test)",
        "I will paste or attach my score report: the question-by-question results, with what I answered, "
        "the correct answer and each question's domain and skill. If the report does not show the domain or "
        "skill, use null for them; do not guess.",
    ),
    "prep_course": (
        "my prep course or practice app (Khan Academy, a tutoring site, a school course, a question bank)",
        "I will paste or attach my completed question sets and practice tests: the question-by-question "
        "review pages, or an export if the site offers one. If you can open my account pages yourself, "
        "open every completed set and test.",
    ),
    "other": (
        "somewhere else",
        "I will paste or attach whatever I have: a spreadsheet, a list of questions I missed, screenshots "
        "or an export.",
    ),
}

_TEMPLATE = """You are helping me export my past SAT practice results so a study app can read them.

The results come from {name}. {where}

For EVERY question I answered, record one entry.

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
    example = _EXAMPLE.replace('"source": "practice_test"', f'"source": "{source}"')
    return _TEMPLATE.format(name=name, where=where, example=example)


def build_fix_prompt(errors: list[str]) -> str:
    listed = "\n".join(f"- {e}" for e in errors)
    return (
        "The study app could not read your last JSON. Problems found:\n"
        f"{listed}\n\n"
        "Fix these and send only the corrected JSON (same sat-history/v1 schema) in a ```json code block."
    )
