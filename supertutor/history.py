"""sat-history/v1: the one format every past-practice import is converted to."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import difflib
import hashlib
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from supertutor.attempts import Attempt, AttemptStore, Seconds
from supertutor.pack import SAT_PACK, ExamPack, slug

UNMAPPED = "unmapped"
_OPTIONAL_FIELDS = ("date", "difficulty", "question_text", "student_answer", "correct_answer", "time_seconds")


class HistoryItem(BaseModel):
    test_or_set: str | None = None
    date: str | None = None
    section: Literal["rw", "math"] | None = None
    domain: str | None = None
    skill: str | None = None
    difficulty: str | None = None
    question_text: str | None = None
    student_answer: str | None = None
    correct_answer: str | None = None
    #: ``None`` means the question was left unanswered or unscored; such rows are skipped on import.
    correct: bool | None
    time_seconds: Seconds = None


class HistoryV1(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    schema_: Literal["sat-history/v1"] = Field(alias="schema")
    source: str
    exported_at: str | None = None
    attempts: list[HistoryItem]


class ImportPreview(BaseModel):
    total: int
    tests: int
    misses: int
    unmapped_skills: int
    missing_fields: list[str]
    skipped: int = 0


@dataclass
class ParseResult:
    history: HistoryV1 | None
    preview: ImportPreview | None
    errors: list[str] = field(default_factory=list)


def find_json_object(text: str, start_at: int = 0) -> tuple[int, int] | None:
    """Span (start, end_exclusive) of the first balanced ``{...}`` at or after ``start_at``."""
    start = text.find("{", start_at)
    if start < 0:
        return None
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch in '"”':
                in_str = False
        elif ch in '"“':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return start, i + 1
    return None


def outer_json_object(text: str) -> str | None:
    span = find_json_object(text)
    return text[span[0] : span[1]] if span else None


_SMART_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})


def _decode(raw: str) -> tuple[dict | None, str | None]:
    error = "invalid JSON"
    for attempt in (raw, raw.translate(_SMART_QUOTES)):
        try:
            data = json.loads(attempt)
        except ValueError as exc:
            error = f"invalid JSON: {exc}"
            continue
        return (data, None) if isinstance(data, dict) else (None, "invalid JSON: top level must be an object")
    return None, error


def _load_all(text: str) -> tuple[list[dict], list[str]]:
    """Every complete JSON object in the paste, in order. Claude answers a long history in several batches."""
    spans: list[tuple[int, int]] = []
    pos = 0
    while (span := find_json_object(text, pos)) is not None:
        spans.append(span)
        pos = span[1]
    if not spans:
        return [], ["invalid JSON: no complete JSON object found (was the output cut off?)"]
    batches: list[dict] = []
    errors: list[str] = []
    for n, (a, b) in enumerate(spans, 1):
        data, error = _decode(text[a:b])
        if data is None:
            errors.append(f"batch {n}: {error}" if len(spans) > 1 else str(error))
        else:
            batches.append(data)
    rest = text[pos:]
    if "{" in rest and re.search(r"attempts|sat-history", rest):
        errors.append(f"batch {len(spans) + 1} looks cut off (it never closes); ask Claude to resend it")
    return batches, errors


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", text.casefold()).strip()


# Prep sites split College Board skills more finely; map their names onto the official skill names.
_ALIASES = {
    "graphing nonlinear relationships": "Nonlinear functions",
    "systems of linear and nonlinear equations": "Nonlinear equations in one variable and systems of equations in two variables",
    "systems of linear equations": "Systems of two linear equations in two variables",
    "modeling and graphing linear relationships": "Linear equations in two variables",
}


def resolve_skill_id(domain: str | None, skill: str | None, pack: ExamPack = SAT_PACK) -> str | None:
    if not skill or not _norm(skill):
        return None
    skill = _ALIASES.get(_norm(skill), skill)
    pool = pack.skills()
    if domain:
        in_domain = [s for s in pool if s.domain_id == slug(domain)]
        pool = in_domain or pool
    wanted = _norm(skill)
    names = {_norm(s.name): s.id for s in pool}
    if wanted in names:
        return names[wanted]
    for name, sid in names.items():
        if wanted in name or name in wanted:
            return sid
    close = difflib.get_close_matches(wanted, list(names), n=1, cutoff=0.8)
    return names[close[0]] if close else None


def _check_batch(data: dict, label: str) -> list[str]:
    errors: list[str] = []
    if data.get("schema") != "sat-history/v1":
        errors.append(f"{label}schema must be 'sat-history/v1', got {data.get('schema')!r}")
    if not isinstance(data.get("attempts"), list):
        errors.append(f"{label}attempts must be a list")
        return errors
    for i, raw in enumerate(data["attempts"]):
        try:
            HistoryItem.model_validate(raw)
        except ValidationError as exc:
            for err in exc.errors():
                loc = ".".join(str(p) for p in err["loc"]) or "item"
                errors.append(f"{label}attempts[{i}]: {loc} {err['msg'].lower()}")
    return errors


def parse_history(text: str) -> ParseResult:
    batches, errors = _load_all(text)
    for n, data in enumerate(batches, 1):
        errors += _check_batch(data, f"batch {n}: " if len(batches) > 1 else "")
    if errors or not batches:
        return ParseResult(None, None, errors or ["invalid JSON: nothing to import"])
    merged = {**batches[0], "attempts": [a for b in batches for a in b["attempts"]]}
    try:
        history = HistoryV1.model_validate(merged)
    except ValidationError as exc:
        return ParseResult(None, None, [str(e["msg"]) for e in exc.errors()])
    scored = [it for it in history.attempts if it.correct is not None]
    skipped = len(history.attempts) - len(scored)
    history = history.model_copy(update={"attempts": scored})
    items = scored
    missing = [
        f for f in _OPTIONAL_FIELDS
        if items and sum(getattr(it, f) is None for it in items) * 2 >= len(items)
    ]
    preview = ImportPreview(
        total=len(items),
        tests=len({it.test_or_set for it in items if it.test_or_set}),
        misses=sum(not it.correct for it in items),
        unmapped_skills=sum(resolve_skill_id(it.domain, it.skill) is None for it in items),
        missing_fields=missing,
        skipped=skipped,
    )
    return ParseResult(history, preview, [])


def _timestamp(item: HistoryItem, fallback: str | None) -> float:
    for raw in (item.date, fallback):
        if raw:
            try:
                return datetime.fromisoformat(raw).timestamp()
            except ValueError:
                continue
    return 0.0


def commit_history(history: HistoryV1, store: AttemptStore, pack: ExamPack = SAT_PACK) -> int:
    attempts = []
    seen: dict[str, int] = {}
    for it in history.attempts:
        index = seen[it.test_or_set or ""] = seen.get(it.test_or_set or "", -1) + 1
        ref_basis = it.question_text or f"#{index}"
        ref = f"{it.test_or_set or ''}|{hashlib.sha1(ref_basis.encode()).hexdigest()[:12]}"
        skill_id = resolve_skill_id(it.domain, it.skill, pack) or UNMAPPED
        attempts.append(
            Attempt(
                skill_id=skill_id,
                # Identity comes from the attempt itself, never from when it was exported, so re-importing
                # an updated export (even of undated attempts) cannot double-count.
                dedupe_seed=f"{history.source}|{ref}|{skill_id}|{it.student_answer}|{it.date or ''}",
                correct=bool(it.correct),
                occurred_at=_timestamp(it, history.exported_at),
                source=history.source,
                question_ref=ref,
                student_answer=it.student_answer,
                correct_answer=it.correct_answer,
                time_seconds=it.time_seconds,
            )
        )
    return store.add_many(attempts)
