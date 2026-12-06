"""HTTP surface of Super Tutor. Thin glue over the study modules; no study logic lives here."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import asyncio
import json
import random
import shutil
import tempfile
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi import Path as PathParam
from pydantic import BaseModel, Field, field_validator

from supertutor import profile as sat_profile
from supertutor.attempts import Attempt, Seconds
from supertutor import desmos as desmosmod
from supertutor import brain as brainmod
from supertutor import youtube as youtubemod
from supertutor.tutor import Tutor
from supertutor.bank import BankQuestion
from supertutor.notes import bulletize_notes
from supertutor.structure import label_texts, separate_excerpt, split_instruction
from supertutor.bankimport import parse_bank_pdf
from supertutor.bankjobs import ImportJob, ImportJobs
from supertutor.cbexport import is_cb_export
from supertutor.diagnostic import build_diagnostic
from supertutor.grading import grade
from supertutor.handoff import build_fix_prompt, build_handoff_prompt
from supertutor.history import commit_history, parse_history
from supertutor import mix as mixmod
from supertutor.mastery import SKILL_NEEDED, SKILL_WINDOW, QuizSpec, compute_roadmap, course_percent, current_area, quiz_needs, quiz_spec, track_domains
from supertutor.predict import predict
from supertutor.quiz import build_quiz, pass_mark
from supertutor.study import (
    LEVELS, MIN_ATTEMPTS_FOR_PLAN, DEFAULT_RULES, NotAllowed, Prefs, Rules, Unit, apply_prefs, build_plan, order_skills,
    read_tips,
)
from supertutor.mistakes import REASONS
from supertutor.coach import Coach, snapshot
from supertutor.timing import average_seconds_by_skill, timing_report
from supertutor.style import STYLES
from supertutor.llm import DeepNotConfirmed, LlmUnavailable
from supertutor.llm.types import Task
from supertutor.llm.secrets import InvalidKey, SecretStore
from supertutor.llm_api import get_secrets, router as llm_router
from supertutor.pack import SAT_PACK
from supertutor.services import SatServices, build_services
from supertutor.splitimg import can_split, crop_part, tidy_picture
from supertutor.skillmap import compute_skill_map, weakest

router = APIRouter()
router.include_router(llm_router)
MAX_PDF_BYTES = 1024 * 1024 * 1024  # question books run to hundreds of MB; streamed to disk, never held in memory
MAX_IMAGE_BYTES = 5 * 1024 * 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


@lru_cache(maxsize=1)
def _default_services() -> SatServices:
    return build_services()


def get_services() -> SatServices:
    return _default_services()


Services = Depends(get_services)


def _error(status: int, code: str, hint: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "hint": hint})


def _model_errors(exc: Exception) -> HTTPException:
    if isinstance(exc, LlmUnavailable):
        return _error(503, exc.reason, exc.hint)
    if isinstance(exc, DeepNotConfirmed):
        return _error(409, "deep_confirmation_required", "This uses your most capable (and most expensive) model. Confirm to continue.")
    raise exc


class PublicQuestion(BaseModel):
    id: str
    skill_id: str
    kind: str
    difficulty: str | None
    stem_latex: str
    passage_latex: str | None = None
    section: str = "math"
    #: True when the question is a picture (equations and figures); fetch it from ``/bank/image/{id}/question``.
    image: bool = False
    #: True when a graph or table picture goes with the text (fetch it from ``/bank/image/{id}/figure``).
    figure: bool = False
    #: True when the picture can be shown as a stem plus four clickable answer rows
    #: (``/bank/image/{id}/question/{stem|A|B|C|D}``); otherwise show the whole picture.
    choice_images: bool = False
    skill_name: str = ""
    domain_name: str = ""
    #: The student flagged this question to come back to.
    flagged: bool = False
    #: The student needed more than three hints on it.
    still_learning: bool = False
    #: ``"desmos"`` when the question is meant to be solved with the Desmos calculator.
    tool: str | None = None
    choices: list[dict] | None


def _domain_name(skill_id: str) -> str:
    domain_id = SAT_PACK.skill(skill_id).domain_id
    return next(d.name for d in SAT_PACK.domains if d.id == domain_id)


def _section(skill_id: str) -> str:
    domain_id = SAT_PACK.skill(skill_id).domain_id
    return next(d.section for d in SAT_PACK.domains if d.id == domain_id)


_SPLIT_CACHE: dict[tuple[str, int], bool] = {}


def _picture_for_tutor(services: SatServices, q: BankQuestion) -> bytes | None:
    """The picture the tutor is shown with a question: the whole question when equations are small pictures in the text, or a graph or table on its own."""
    if q.question_image or q.equation_images:
        return services.bank.get_image(q.id, "question")
    if q.figure_image:
        return services.bank.get_image(q.id, "figure")
    return None


def _has_choice_images(services: SatServices, q: BankQuestion) -> bool:
    if not (q.question_image and q.kind == "mcq"):
        return False
    png = services.bank.get_image(q.id, "question")
    if png is None:
        return False
    key = (q.id, len(png))
    if key not in _SPLIT_CACHE:
        _SPLIT_CACHE[key] = can_split(png)
    return _SPLIT_CACHE[key]


def _layout(q: BankQuestion) -> tuple[str, str | None]:
    """(question instruction, passage) laid out like the real test: the passage on the left, the instruction right above the choices."""
    stem, passage = q.stem_latex, q.passage_latex
    if _section(q.skill_id) != "rw" or q.question_image:
        return stem, passage
    if passage is None:
        body, instruction = split_instruction(stem)
        if instruction:
            stem, passage = instruction, body
    if passage:
        if q.skill_id == "rhetorical-synthesis":
            passage = bulletize_notes(passage)
        passage = label_texts(separate_excerpt(passage))
    return stem, passage


def _public(q: BankQuestion, services: SatServices) -> PublicQuestion:
    stem, passage = _layout(q)
    return PublicQuestion(
        id=q.id, skill_id=q.skill_id, kind=q.kind, difficulty=q.difficulty, stem_latex=stem,
        passage_latex=passage,
        section=_section(q.skill_id),
        image=q.question_image,
        figure=q.figure_image,
        choice_images=_has_choice_images(services, q),
        skill_name=SAT_PACK.skill(q.skill_id).name,
        domain_name=_domain_name(q.skill_id),
        flagged=services.flags.is_flagged(q.id),
        still_learning=services.flags.is_learning(q.id),
        tool=q.tool,
        choices=[c.model_dump() for c in q.choices] if q.choices else None,
    )


# ---- profile ---------------------------------------------------------------

class ProfileUpdate(BaseModel):
    onboarded: bool | None = None
    source: str | None = None
    tutor_style: str | None = None

    @field_validator("tutor_style")
    @classmethod
    def _known_style(cls, v):
        if v is not None and v not in STYLES:
            raise ValueError("unknown tutor style")
        return v


def _profile_payload() -> dict:
    p = sat_profile.load_profile()
    return {
        "onboarded": p.onboarded, "source": p.source, "tutor_style": p.tutor_style,
        "styles": {k: {"label": v["label"], "blurb": v["blurb"]} for k, v in STYLES.items()},
    }


@router.get("/profile")
async def get_profile():
    return _profile_payload()


@router.post("/profile")
async def set_profile(body: ProfileUpdate):
    p = sat_profile.load_profile()
    if body.onboarded is not None:
        p.onboarded = body.onboarded
    if body.source is not None:
        p.source = body.source
    if body.tutor_style is not None:
        p.tutor_style = body.tutor_style
    sat_profile.save_profile(p)
    return _profile_payload()


# ---- history import --------------------------------------------------------

@router.get("/handoff-prompt")
async def handoff_prompt(source: Literal["practice_test", "prep_course", "other"] = Query(...)):
    return {"prompt": build_handoff_prompt(source)}


class TextBody(BaseModel):
    text: str


@router.post("/history/preview")
async def history_preview(body: TextBody):
    result = parse_history(body.text)
    return {
        "ok": result.history is not None,
        "preview": result.preview.model_dump() if result.preview else None,
        "errors": result.errors,
        "fix_prompt": None if result.history is not None else build_fix_prompt(result.errors),
    }


@router.post("/history/commit")
async def history_commit(body: TextBody, services: SatServices = Services):
    result = parse_history(body.text)
    if result.history is None:
        raise _error(422, "invalid_history", "; ".join(result.errors[:3]))
    return {"inserted": commit_history(result.history, services.attempts)}


# ---- bank ------------------------------------------------------------------

@router.post("/bank/import/preview")
async def bank_import_preview(
    file: UploadFile = File(...),
    confirmed_deep: bool = False,
    first_page: int | None = None,
    last_page: int | None = None,
    services: SatServices = Services,
):
    if (first_page is not None and first_page < 1) or (
        first_page and last_page and last_page < first_page
    ):
        raise _error(422, "bad_page_range", "Page numbers start at 1 and the last page can't come before the first.")
    with tempfile.TemporaryDirectory(prefix="sat-bank-") as tmp:
        path = Path(tmp) / Path(file.filename or "bank.pdf").name
        size = 0
        with path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_PDF_BYTES:
                    raise _error(413, "file_too_large", "PDFs up to 1 GB are supported.")
                out.write(chunk)
        try:
            preview = await parse_bank_pdf(
                path, services.llm, confirmed_deep=confirmed_deep, db_path=services.db_path,
                first_page=first_page, last_page=last_page,
            )
        except (LlmUnavailable, DeepNotConfirmed) as exc:
            raise _model_errors(exc) from exc
    return {
        "questions": [q.model_dump() for q in preview.questions],
        "problems": preview.problems,
        "pages_via_vision": preview.pages_via_vision,
    }


IMPORT_JOBS = ImportJobs()


def _job_view(job: ImportJob) -> dict:
    done = job.state == "done"
    return {
        "state": job.state, "done": job.done, "total": job.total, "filename": job.filename,
        "found": job.found, "problems": job.preview.problems, "error": job.error,
        "added": job.added,
        "questions": [q.model_dump() for q in job.preview.questions] if done and job.added is None else None,
    }


@router.post("/bank/import/start")
async def bank_import_start(
    file: UploadFile = File(...), confirmed_deep: bool = False, services: SatServices = Services
):
    """Read a whole PDF in the background. Poll ``/bank/import/jobs/{id}`` for progress."""
    tmp = Path(tempfile.mkdtemp(prefix="sat-bank-"))
    name = Path(file.filename or "bank.pdf").name
    path = tmp / name
    try:
        size = 0
        with path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_PDF_BYTES:
                    raise _error(413, "file_too_large", "PDFs up to 1 GB are supported.")
                out.write(chunk)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    # College Board question-bank exports are read in code (no model, nothing to confirm); anything else needs Opus.
    # Asking is a normal step of this flow, not a failure, so it is a plain answer (an error status would log in the console).
    is_cb = await asyncio.to_thread(is_cb_export, path)
    if not is_cb and not confirmed_deep:
        shutil.rmtree(tmp, ignore_errors=True)
        return {"job_id": None, "needs_confirm": True}
    job = IMPORT_JOBS.start(
        path, services.llm, confirmed_deep=confirmed_deep, db_path=services.db_path, filename=name, cleanup=tmp,
        cb_store=services.bank if is_cb else None,
    )
    return {"job_id": job.id}


def _require_job(job_id: str) -> ImportJob:
    try:
        return IMPORT_JOBS.get(job_id)
    except KeyError:
        raise _error(404, "job_not_found", "That import is no longer running. Start it again.") from None


@router.get("/bank/import/jobs/{job_id}")
async def bank_import_status(job_id: str):
    return _job_view(_require_job(job_id))


@router.post("/bank/import/jobs/{job_id}/cancel")
async def bank_import_cancel(job_id: str):
    _require_job(job_id)
    IMPORT_JOBS.cancel(job_id)
    return _job_view(IMPORT_JOBS.get(job_id))


class CommitQuestions(BaseModel):
    questions: list[BankQuestion]


@router.post("/bank/import/commit")
async def bank_import_commit(body: CommitQuestions, services: SatServices = Services):
    try:
        return {"inserted": services.bank.add_many(body.questions)}
    except ValueError as exc:
        raise _error(422, "invalid_question", str(exc)) from exc


@router.get("/bank/image/{question_id}/question/{part}")
async def bank_question_part(question_id: str, part: Literal["stem", "A", "B", "C", "D"], services: SatServices = Services):
    png = services.bank.get_image(question_id, "question")
    piece = crop_part(png, part) if png else None
    if piece is None:
        raise _error(404, "image_not_found", "That picture can't be split into answer rows.")
    return Response(content=piece, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/bank/image/{question_id}/{kind}")
async def bank_image(question_id: str, kind: Annotated[str, PathParam(pattern=r"^(question|rationale|figure|eq\d{1,3})$")], services: SatServices = Services):
    png = services.bank.get_image(question_id, kind)
    if png is None:
        raise _error(404, "image_not_found", "That picture is not in the bank.")
    if kind == "question":
        png = tidy_picture(png)
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/bank/counts")
async def bank_counts(services: SatServices = Services):
    return services.bank.counts_by_skill()


# ---- skill map, diagnostic, practice ---------------------------------------

def _skill_map(services: SatServices):
    return compute_skill_map(services.attempts.all(), SAT_PACK, time.time())


@router.get("/skillmap")
async def skillmap(services: SatServices = Services):
    states = _skill_map(services)
    domains = {d.id: d.name for d in SAT_PACK.domains}
    return {
        "skills": [
            {"id": s.id, "name": s.name, "domain": domains[s.domain_id], "accuracy": states[s.id].accuracy,
             "confidence": states[s.id].confidence, "n": states[s.id].n}
            for s in SAT_PACK.skills()
        ]
    }


@router.post("/diagnostic")
async def diagnostic(services: SatServices = Services):
    diag = build_diagnostic(services.bank, SAT_PACK, _skill_map(services), n=24)
    return {"questions": [_public(q, services).model_dump() for q in diag.questions], "missing_skills": diag.missing_skills}


class DiagnosticAnswer(BaseModel):
    question_id: str
    answer: str = Field(min_length=1)
    time_seconds: Seconds = None


class DiagnosticSubmit(BaseModel):
    answers: list[DiagnosticAnswer] = Field(min_length=1, max_length=60)


@router.post("/diagnostic/submit")
async def diagnostic_submit(body: DiagnosticSubmit, services: SatServices = Services):
    """Grade a finished diagnostic, save every answer, and report how it went in each area."""
    graded, attempts, areas = [], [], {}
    now = time.time()
    for a in body.answers:
        q = _require_question(services, a.question_id)
        ok = grade(q, a.answer)
        graded.append({"question_id": q.id, "correct": ok, "correct_answer": q.key})
        attempts.append(Attempt(skill_id=q.skill_id, correct=ok, occurred_at=now, source="diagnostic", question_ref=q.id,
                                student_answer=a.answer, correct_answer=q.key, time_seconds=a.time_seconds))
        domain = next(d for d in SAT_PACK.domains if d.id == SAT_PACK.skill(q.skill_id).domain_id)
        row = areas.setdefault(domain.id, {"id": domain.id, "name": domain.name, "section": domain.section, "correct": 0, "n": 0})
        row["n"] += 1
        row["correct"] += int(ok)
    services.attempts.add_many(attempts)
    order = {d.id: i for i, d in enumerate(SAT_PACK.domains)}
    return {
        "correct": sum(g["correct"] for g in graded), "n": len(graded), "results": graded,
        "areas": sorted(areas.values(), key=lambda r: order[r["id"]]),
    }


Track = Literal["math", "rw", "mixed"]


def _roadmap(services: SatServices):
    return compute_roadmap(services.attempts.all(), SAT_PACK, services.mastery.skipped(), services.mastery.passed())


def _track_skills(track: str | None) -> list[str]:
    return [s.id for d in track_domains(SAT_PACK, track or "mixed") for s in d.skills]


@router.get("/mastery")
async def mastery(track: Track = Query(default="mixed"), services: SatServices = Services):
    order = track_domains(SAT_PACK, track)
    areas = {a.domain_id: a for a in _roadmap(services)}
    rows = [areas[d.id] for d in order]
    current = current_area(rows, order)
    quizzed = {a.skill_id for a in services.attempts.all() if a.source == "quiz"}
    return {
        "track": track,
        "current": current.domain_id if current else None,
        "course_percent": course_percent(rows, order),
        "skill_needed": SKILL_NEEDED,
        "skill_window": SKILL_WINDOW,
        "domains": [
            {
                "id": a.domain_id, "name": a.name, "section": a.section, "status": a.status,
                "current_skill": a.current_skill,
                # A quiz was taken in this area: the shelf keeps its locked quizzes in view, with what they wait for.
                "quizzed": any(s.skill_id in quizzed for s in a.skills),
                "items": [
                    {"kind": i.kind, "id": i.id, "name": i.name, "status": i.status,
                     "recent_correct": i.recent_correct, "recent_n": i.recent_n, "recent": list(i.recent), "quiz_id": i.quiz_id,
                     "needs": quiz_needs(SAT_PACK, a, i.quiz_id) if i.quiz_id and i.status == "locked" else []}
                    for i in a.items
                ],
            }
            for a in rows
        ],
    }


def _mix_ladder(services: SatServices, section: str, area: str):
    def difficulty_of(ref: str):
        found = services.bank.get(ref)
        return found.difficulty if found else None

    try:
        return mixmod.ladder(SAT_PACK, section, area, services.attempts.all(), difficulty_of)  # type: ignore[arg-type]
    except mixmod.BadArea:
        raise _error(404, "area_not_found", "That area doesn't belong to this section.") from None


@router.get("/mix")
async def mix(math: str = Query(default="random"), rw: str = Query(default="random"), services: SatServices = Services):
    sections = [_mix_ladder(services, "math", math), _mix_ladder(services, "rw", rw)]
    return {
        "needed": mixmod.NEEDED, "window": mixmod.WINDOW,
        "sections": [
            {
                "section": s.section, "area": s.area, "name": s.name, "current": s.current, "mastered": s.mastered,
                "levels": [
                    {"level": l.level, "status": l.status, "recent": list(l.recent), "n": len(l.recent), "correct": sum(l.recent)}
                    for l in s.levels
                ],
            }
            for s in sections
        ],
    }


class DomainBody(BaseModel):
    domain_id: str


def _require_domain(domain_id: str) -> None:
    if domain_id not in {d.id for d in SAT_PACK.domains}:
        raise _error(404, "domain_not_found", "That area doesn't exist.")


@router.post("/mastery/skip")
async def mastery_skip(body: DomainBody, services: SatServices = Services):
    _require_domain(body.domain_id)
    services.mastery.skip(body.domain_id)
    return {"ok": True}


@router.post("/mastery/unskip")
async def mastery_unskip(body: DomainBody, services: SatServices = Services):
    _require_domain(body.domain_id)
    services.mastery.unskip(body.domain_id)
    return {"ok": True}


class MixChoice(BaseModel):
    math: str = "random"
    rw: str = "random"


class NextBody(BaseModel):
    skill_ids: list[str] = []
    exclude: list[str] = []
    domain_id: str | None = None
    track: Track | None = None
    mix: MixChoice | None = None
    section: Literal["math", "rw"] | None = None
    #: Only questions made for this tool.
    tool: Literal["desmos"] | None = None
    #: Only questions from this problem set (one the tutor built).
    set_id: str | None = None


def _practice_skills(services: SatServices, body: NextBody) -> tuple[list[str], float]:
    """Skills to practice and how hard to lean: the current skill of the chosen (or current) area."""
    hard_share = 0.5
    if body.skill_ids:
        return body.skill_ids, hard_share
    areas = {a.domain_id: a for a in _roadmap(services)}
    area = areas.get(body.domain_id) if body.domain_id else None
    if area is None and body.domain_id is None:
        order = track_domains(SAT_PACK, body.track or "mixed")
        area = current_area([areas[d.id] for d in order], order)
    if area is None:
        return [], hard_share
    skill = next((s for s in area.skills if s.skill_id == area.current_skill), None)
    if skill is not None and skill.recent_correct >= 3:
        hard_share = 0.7  # getting it: lean harder
    if area.current_skill is None:
        hard_share = 0.8  # every skill done: this is test prep
    return ([area.current_skill] if area.current_skill else [s.skill_id for s in area.skills]), hard_share


@router.post("/practice/next")
async def practice_next(body: NextBody, services: SatServices = Services):
    if body.set_id is not None:
        chosen = services.sets.get(body.set_id)
        if chosen is None:
            raise _error(404, "unknown_set", "That set isn't saved any more.")
        answered = {a.question_ref for a in services.attempts.all() if a.question_ref}
        order = [i for i in chosen["question_ids"] if services.bank.get(i) is not None]
        last = set(body.exclude[-1:])  # when everything has been seen, start over, but never with the question just shown
        left = [i for i in order if i not in set(body.exclude) | answered] or [i for i in order if i not in set(body.exclude)] or [i for i in order if i not in last] or order
        if not left:
            raise _error(404, "bank_empty", "That set has no questions left.")
        return _public(services.bank.get(left[0]), services)
    if body.tool is not None:
        answered = {a.question_ref for a in services.attempts.all() if a.question_ref}
        found = services.bank.pick_tool(body.tool, exclude=set(body.exclude) | answered) or services.bank.pick_tool(body.tool, exclude=set(body.exclude)) or services.bank.pick_tool(body.tool, exclude=set(body.exclude[-1:])) or services.bank.pick_tool(body.tool, exclude=set())
        if not found:
            raise _error(404, "bank_empty", "No Desmos questions yet. Use “Make more questions” at the top of this page to write some first.")
        return _public(found[0], services)
    if body.mix is not None and body.section is not None:
        return _next_for_mix(body, services)
    skills, hard_share = _practice_skills(services, body)
    in_track = sorted(_track_skills(body.track))
    skills = skills or weakest({k: v for k, v in _skill_map(services).items() if k in set(in_track)}, 5)
    answered = {a.question_ref for a in services.attempts.all() if a.question_ref}
    target = "hard" if random.random() < hard_share else random.choice(["medium", "easy"])
    levels = [target, *[d for d in ("hard", "medium", "easy") if d != target], None]  # None: any, incl. unrated

    def pick(exclude: set[str]):
        for pool in (skills, in_track):
            for level in levels:
                found = services.bank.pick(pool, exclude=exclude, n=1, difficulty=level)
                if found:
                    return found
        return []

    # Prefer questions never answered; once the bank is used up, recycle rather than report it empty.
    found = pick(set(body.exclude) | answered) or pick(set(body.exclude)) or pick(set(body.exclude[-1:])) or pick(set())
    if not found:
        raise _error(404, "bank_empty", "No questions yet. Upload a question-bank PDF in the Bank tab.")
    return _public(found[0], services)


def _next_for_mix(body: NextBody, services: SatServices):
    """A question from the chosen area of one section, at the level that section's ladder is on."""
    assert body.mix is not None and body.section is not None
    area = body.mix.math if body.section == "math" else body.mix.rw
    ladder = _mix_ladder(services, body.section, area)
    skills, _ = mixmod.scope(SAT_PACK, body.section, area)
    section_skills, _ = mixmod.scope(SAT_PACK, body.section, mixmod.RANDOM)
    target = ladder.current or "hard"                       # mastered: keep the hard ones coming
    nearest = {"easy": ("medium", "hard"), "medium": ("easy", "hard"), "hard": ("medium", "easy")}[target]
    levels = [target, *nearest, None]
    answered = {a.question_ref for a in services.attempts.all() if a.question_ref}

    def pick(exclude: set[str]):
        for pool in (skills, section_skills):
            for level in levels:
                found = services.bank.pick(pool, exclude=exclude, n=1, difficulty=level)
                if found:
                    return found
        return []

    found = pick(set(body.exclude) | answered) or pick(set(body.exclude)) or pick(set(body.exclude[-1:])) or pick(set())
    if not found:
        raise _error(404, "bank_empty", "No questions yet. Upload a question-bank PDF in the Bank tab.")
    return _public(found[0], services)


class QuizStartBody(BaseModel):
    quiz_id: str = Field(max_length=80)


def _quiz_lock(services: SatServices, spec: QuizSpec) ->list[str] | None:
    """None when the quiz can be taken; otherwise the skills it waits for."""
    area = next(a for a in _roadmap(services) if a.domain_id == spec.domain_id)
    item = next(i for i in area.items if i.quiz_id == spec.quiz_id)
    return quiz_needs(SAT_PACK, area, spec.quiz_id) if item.status == "locked" else None


@router.post("/quiz/start")
async def quiz_start(body: QuizStartBody, services: SatServices = Services):
    spec = quiz_spec(SAT_PACK, body.quiz_id)
    if spec is None:
        raise _error(404, "quiz_not_found", "That quiz doesn't exist.")
    needs = _quiz_lock(services, spec)
    if needs is not None:
        raise _error(409, "quiz_locked", f"This quiz opens once these skills are done (4 of their last 5 right): {'; '.join(needs)}.")
    questions = build_quiz(services.bank, spec)
    if not questions:
        raise _error(404, "bank_empty", "There are no questions for this topic yet. Add some in the Question bank.")
    return {
        "quiz_id": spec.quiz_id, "title": spec.title, "n": len(questions),
        "pass_needed": pass_mark(spec, len(questions)),
        "questions": [_public(q, services).model_dump() for q in questions],
    }


class QuizAnswer(BaseModel):
    question_id: str
    answer: str = Field(min_length=1)
    time_seconds: Seconds = None


class QuizSubmitBody(BaseModel):
    quiz_id: str = Field(max_length=80)
    answers: list[QuizAnswer] = Field(min_length=1, max_length=40)


@router.post("/quiz/submit")
async def quiz_submit(body: QuizSubmitBody, services: SatServices = Services):
    spec = quiz_spec(SAT_PACK, body.quiz_id)
    if spec is None:
        raise _error(404, "quiz_not_found", "That quiz doesn't exist.")
    graded, attempts = [], []
    for a in body.answers:
        q = _require_question(services, a.question_id)
        ok = grade(q, a.answer)
        graded.append({"question_id": q.id, "correct": ok, "correct_answer": q.key})
        attempts.append(Attempt(skill_id=q.skill_id, correct=ok, occurred_at=time.time(), source="quiz",
                                question_ref=q.id, student_answer=a.answer, correct_answer=q.key,
                                time_seconds=a.time_seconds))
    if _quiz_lock(services, spec) is not None:  # checked before anything is saved
        raise _error(409, "quiz_locked", "This quiz is locked. Practise its skills first, then take it.")
    services.attempts.add_many(attempts)
    right, needed = sum(g["correct"] for g in graded), pass_mark(spec, len(graded))
    passed = services.mastery.record_quiz(spec.quiz_id, correct=right, n=len(graded), needed=needed)
    needs = _quiz_lock(services, spec)
    return {"quiz_id": spec.quiz_id, "correct": right, "n": len(graded), "needed": needed, "passed": passed,
            "results": graded, "locked": needs is not None, "needs": needs or []}


class AnswerBody(BaseModel):
    question_id: str
    answer: str
    time_seconds: Seconds = None


def _require_question(services: SatServices, qid: str) -> BankQuestion:
    q = services.bank.get(qid)
    if q is None:
        raise _error(404, "question_not_found", "That question is no longer in the bank.")
    return q


@router.post("/practice/answer")
async def practice_answer(body: AnswerBody, services: SatServices = Services):
    q = _require_question(services, body.question_id)
    correct = grade(q, body.answer)
    note = _timing_note(services, q, correct, body.time_seconds, body.answer)
    attempt = Attempt(skill_id=q.skill_id, correct=correct, occurred_at=time.time(), source="practice",
                      question_ref=q.id, student_answer=body.answer, correct_answer=q.key,
                      time_seconds=body.time_seconds)
    services.attempts.add_many([attempt])
    return {
        "timing": note,
        "attempt_id": attempt.dedupe_key,
        "correct": correct, "correct_answer": q.key,
        "rationale_text": q.rationale_text, "rationale_image": q.rationale_image,
        "desmos_method": q.desmos_method,
    }


class MistakeBody(BaseModel):
    attempt_id: str
    reason: str

    @field_validator("reason")
    @classmethod
    def _known_reason(cls, v):
        if v not in REASONS:
            raise ValueError("unknown reason")
        return v


@router.post("/practice/mistake")
async def practice_mistake(body: MistakeBody, services: SatServices = Services):
    try:
        services.mistakes.tag(body.attempt_id, body.reason)
    except KeyError as exc:
        raise _error(404, "attempt_not_found", "That answer isn't in your history.") from exc
    return {"ok": True}


@router.get("/mistakes")
async def mistakes(services: SatServices = Services):
    return {**services.mistakes.summary(), "reasons": REASONS}


class ExplainBody(BaseModel):
    question_id: str
    answer: str = Field(min_length=1)
    deep: bool = False
    confirmed: bool = False


@router.post("/practice/explain")
async def practice_explain(body: ExplainBody, services: SatServices = Services):
    q = _require_question(services, body.question_id)
    services.coach.record_ask("explain", q.id, q.skill_id)
    try:
        picture = _picture_for_tutor(services, q)
        out = await services.explanations.explain(
            q, body.answer, deep=body.deep, confirmed=body.confirmed, images=[picture] if picture else None,
            style=sat_profile.load_profile().tutor_style,
        )
    except (LlmUnavailable, DeepNotConfirmed) as exc:
        raise _model_errors(exc) from exc
    return {"text": out.text, "model": out.model, "cached": out.cached}


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatBody(BaseModel):
    question_id: str
    answer: str = Field(min_length=1)
    explanation: str = Field(max_length=8000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=40)
    message: str = Field(min_length=1, max_length=2000)
    calculator: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("message")
    @classmethod
    def _not_blank(cls, v):
        if not v.strip():
            raise ValueError("message is empty")
        return v.strip()


class HintBody(BaseModel):
    question_id: str
    history: list[ChatTurn] = Field(default_factory=list, max_length=40)
    message: str = Field(min_length=1, max_length=2000)
    picked: str | None = Field(default=None, max_length=8)
    #: What is on the student's Desmos calculator, so the tutor can work with it.
    calculator: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("message")
    @classmethod
    def _not_blank(cls, v):
        if not v.strip():
            raise ValueError("message is empty")
        return v.strip()


#: A question is "still learning" once the student has asked for more than this many hints.
FREE_HINTS = 3


@router.post("/practice/hint")
async def practice_hint(body: HintBody, services: SatServices = Services):
    """A nudge on a question that is still open. After the third hint the question is marked still learning."""
    q = _require_question(services, body.question_id)
    used = sum(1 for t in body.history if t.role == "user") + 1
    services.coach.record_ask("question_hint", q.id, q.skill_id, body.message)
    try:
        picture = _picture_for_tutor(services, q)
        out = await services.explanations.hint(
            q, [t.model_dump() for t in body.history], body.message, picked=body.picked,
            calculator=desmosmod.clean_expressions(body.calculator), math=_section(q.skill_id) == "math",
            images=[picture] if picture else None, style=sat_profile.load_profile().tutor_style,
            extra_notes=services.brain.notes_for(q.skill_id, 1000),
        )
    except (LlmUnavailable, DeepNotConfirmed) as exc:
        raise _model_errors(exc) from exc
    learning = used > FREE_HINTS
    if learning:
        services.flags.mark_learning(q.id)
    return {"text": out.text, "model": out.model, "hints_used": used, "still_learning": learning}


@router.post("/practice/chat")
async def practice_chat(body: ChatBody, services: SatServices = Services):
    q = _require_question(services, body.question_id)
    services.coach.record_ask("question_chat", q.id, q.skill_id, body.message)
    try:
        picture = _picture_for_tutor(services, q)
        out = await services.explanations.chat(
            q, body.answer, body.explanation, [t.model_dump() for t in body.history], body.message,
            calculator=desmosmod.clean_expressions(body.calculator), math=_section(q.skill_id) == "math",
            images=[picture] if picture else None, style=sat_profile.load_profile().tutor_style,
        )
    except (LlmUnavailable, DeepNotConfirmed) as exc:
        raise _model_errors(exc) from exc
    return {"text": out.text, "model": out.model}


# ---- study plan --------------------------------------------------

def _prediction_view(services: SatServices, *, log: bool = False) -> dict:
    now = time.time()
    levels = services.bank.difficulties()
    attempts = services.attempts.all()
    pred = predict(attempts, SAT_PACK, lambda ref: levels.get(ref), now)
    if log and pred.total is not None and pred.rw is not None and pred.math is not None:
        services.study.log_score(pred.total.mid, pred.rw.mid, pred.math.mid, n_used=pred.n_used)

    def rng(r):
        return None if r is None else {"low": r.low, "mid": r.mid, "high": r.high}

    return {
        "total": rng(pred.total), "rw": rng(pred.rw), "math": rng(pred.math), "confidence": pred.confidence,
        "n_used": pred.n_used, "note": pred.note,
        "domains": [{"id": d.id, "name": d.name, "section": d.section, "n": d.n, "expected": round(d.expected, 3), "weight": d.weight} for d in pred.domains],
        "levers": [{"id": l.id, "name": l.name, "points": l.points} for l in pred.levers],
    }


@router.get("/timing")
async def timing(services: SatServices = Services):
    """How long each kind of question takes, against the real test's pace, and where to work on time management."""
    levels = services.bank.difficulties()
    return timing_report(services.attempts.all(), SAT_PACK, lambda ref: levels.get(ref))


class CoachBody(BaseModel):
    message: str = Field(min_length=1, max_length=1000)

    @field_validator("message")
    @classmethod
    def _not_blank(cls, v):
        if not v.strip():
            raise ValueError("blank")
        return v.strip()


def _coach_state(services: SatServices) -> dict:
    rules = services.study.rules()
    return {"log": services.coach.log(), "rules": {**rules.to_dict(), "summary": rules.describe(), "default": rules == DEFAULT_RULES}}


# ---- test day game plan -------------------------------------------------------

GAMEPLAN_SYSTEM = (
    "You are the student's SAT tutor writing their test day game plan. You are given exact numbers from their own practice: for each kind of question, "
    "accuracy and average seconds, the order the question types appear in the test, and what the plan already recommends. Turn it into a short, friendly "
    "plan (under 250 words) in plain language: what to do first in each section and why, what to leave for last and where it sits (use the question "
    "numbers given), and the one time rule for moving on. Use ONLY the numbers given; never invent figures or question positions. No preamble."
)


@router.get("/gameplan")
async def gameplan(services: SatServices = Services):
    from supertutor.gameplan import build_gameplan

    return build_gameplan(services.attempts.all(), SAT_PACK)


@router.post("/gameplan/explain")
async def gameplan_explain(services: SatServices = Services):
    """The tutor puts the game plan into words. If no model is available the exact plan above is still the answer."""
    from supertutor.gameplan import build_gameplan

    plan = build_gameplan(services.attempts.all(), SAT_PACK)
    if not plan["ready"]:
        raise _error(409, "not_enough_data", plan["message"])
    try:
        done = await services.llm(Task.COACH, GAMEPLAN_SYSTEM, [{"role": "user", "content": "My plan data:\n" + json.dumps(plan, separators=(",", ":"))}], confirmed=False)
    except LlmUnavailable as exc:
        raise _model_errors(exc) from exc
    return {"text": done.text.strip()}


@router.get("/coach")
async def coach_state(services: SatServices = Services):
    return _coach_state(services)


@router.post("/coach/chat")
async def coach_chat(body: CoachBody, services: SatServices = Services):
    """Talk to the tutor about your progress. It sees your real stats and can change how the study plan works."""
    out = await Coach(services).chat(body.message)
    return {**out, **_coach_state(services)}


@router.post("/coach/rules/reset")
async def coach_rules_reset(services: SatServices = Services):
    services.study.set_rules(DEFAULT_RULES)
    return _coach_state(services)


@router.get("/predict")
async def predict_score(services: SatServices = Services):
    out = _prediction_view(services, log=True)
    out["history"] = services.study.score_history()
    return out


def _unit_view(unit: Unit, rules: "Rules | None" = None) -> dict:
    rules = rules or DEFAULT_RULES
    skill = SAT_PACK.skill(unit.skill_id)
    return {
        "skill_id": unit.skill_id, "name": skill.name, "domain": _domain_name(unit.skill_id), "section": _section(unit.skill_id),
        "reason": unit.reason, "stage": unit.stage, "fast_track": unit.fast_track, "defers": unit.defers,
        "practice": {"n": unit.practice_n, "right": unit.practice_right, "recent": list(unit.recent), "levels": list(unit.levels),
                     "window": rules.window, "needed": rules.right, "next_level": unit.level},
        "lessons": unit.lessons, "stuck": unit.stuck, "can_defer": unit.stuck,
    }


def _prefs_view(prefs: Prefs) -> dict:
    return {**prefs.to_dict(), "summary": prefs.describe(), "empty": prefs.empty}


def _study_state(services: SatServices) -> dict:
    attempts = len(services.attempts.all())
    units = services.study.units()
    done = sum(1 for u in units if u.stage == "done")
    current = services.study.current()
    return {
        "attempts": attempts, "min_attempts": MIN_ATTEMPTS_FOR_PLAN, "enough_data": attempts >= MIN_ATTEMPTS_FOR_PLAN,
        "has_plan": bool(units), "summary": services.study.summary(), "ai": services.study.built_with_ai(),
        "done": done, "total": len(units), "percent": round(100 * done / len(units)) if units else 0,
        "finished": bool(units) and current is None,
        "current": _unit_view(current, services.study.rules()) if current else None,
        "units": [
            {"skill_id": u.skill_id, "name": SAT_PACK.skill(u.skill_id).name, "domain": _domain_name(u.skill_id),
             "section": _section(u.skill_id), "reason": u.reason, "fast_track": u.fast_track, "defers": u.defers,
             "status": "done" if u.stage == "done" else "current" if current and u.skill_id == current.skill_id else "locked"}
            for u in units
        ],
        "tips": {"prefs": _prefs_view(services.study.prefs()), "log": services.study.tips_log()},
        "rules": {**services.study.rules().to_dict(), "summary": services.study.rules().describe(), "default": services.study.rules() == DEFAULT_RULES},
        "prediction": _prediction_view(services),
    }


def _not_allowed(exc: NotAllowed) -> HTTPException:
    return _error(409, "not_allowed", str(exc))


@router.get("/study")
async def study_state(services: SatServices = Services):
    return _study_state(services)


class StudyPlanBody(BaseModel):
    force: bool = False
    confirmed: bool = False


@router.post("/study/plan")
async def study_plan(body: StudyPlanBody, services: SatServices = Services):
    if len(services.attempts.all()) < MIN_ATTEMPTS_FOR_PLAN:
        raise _error(409, "not_enough_data", "Your tutor needs at least "
                     f"{MIN_ATTEMPTS_FOR_PLAN} answers to build a plan. Take the diagnostic or add results from a practice test first.")
    if services.study.has_plan() and not body.force:
        return _study_state(services)
    try:
        built = await build_plan(SAT_PACK, _skill_map(services), services.bank.counts_by_skill(), llm=services.llm, confirmed=body.confirmed,
                                 seconds=average_seconds_by_skill(services.attempts.all()))
    except DeepNotConfirmed as exc:
        raise _model_errors(exc) from exc
    if not built.units:
        raise _error(404, "bank_empty", "No questions yet. Add some in the Question bank.")
    units = apply_prefs(built.units, SAT_PACK, services.study.prefs(), average_seconds_by_skill(services.attempts.all()))
    if not units:
        raise _error(404, "bank_empty", "Nothing in the question bank matches your instructions. Clear them and try again.")
    services.study.save_plan(units, summary=built.summary, ai=built.ai)
    return _study_state(services)


class UnitBody(BaseModel):
    skill_id: str


def _current_unit(services: SatServices, skill_id: str) -> Unit:
    try:
        return services.study.require_current(skill_id)
    except NotAllowed as exc:
        raise _not_allowed(exc) from exc


@router.post("/study/lesson")
async def study_lesson(body: UnitBody, services: SatServices = Services):
    unit = _current_unit(services, body.skill_id)
    skill = SAT_PACK.skill(unit.skill_id)
    try:
        out = await services.lessons.lesson(skill.id, skill.name, _domain_name(skill.id), style=sat_profile.load_profile().tutor_style)
    except (LlmUnavailable, DeepNotConfirmed) as exc:
        raise _model_errors(exc) from exc
    return {"text": out.text, "model": out.model, "cached": out.cached}


@router.post("/study/lesson/done")
async def study_lesson_done(body: UnitBody, services: SatServices = Services):
    try:
        services.study.finish_lesson(body.skill_id)
    except NotAllowed as exc:
        raise _not_allowed(exc) from exc
    return _study_state(services)


class StudyNextBody(BaseModel):
    skill_id: str
    exclude: list[str] = []


@router.post("/study/next")
async def study_next(body: StudyNextBody, services: SatServices = Services):
    unit = _current_unit(services, body.skill_id)
    if unit.stage != "practice":
        raise _error(409, "not_allowed", "Practice isn't open for this unit right now.")
    # the tutor picks the difficulty (it steps up and down with how you are doing) and honours what the student asked for
    allowed = services.study.prefs().levels
    order = [unit.level, *[d for d in LEVELS if d != unit.level]]
    levels = [d for d in order if not allowed or d in allowed] or order
    answered = {a.question_ref for a in services.attempts.all() if a.question_ref}

    def pick(exclude: set[str], among: list[str | None]):
        for level in among:
            found = services.bank.pick([unit.skill_id], exclude=exclude, n=1, difficulty=level)
            if found:
                return found
        return []

    skip = set(body.exclude)
    last = set(body.exclude[-1:])  # starting over never begins with the question just shown
    found = (pick(skip | answered, levels) or pick(skip, levels) or pick(last, levels) or pick(set(), levels)
             or pick(skip | answered, order) or pick(last, [*order, None]) or pick(set(), [*order, None]))
    if not found:
        raise _error(404, "bank_empty", "There are no questions for this skill yet. Add some in the Question bank.")
    return _public(found[0], services)


class StudyAnswerBody(BaseModel):
    skill_id: str
    question_id: str
    answer: str
    time_seconds: Seconds = None


@router.post("/study/answer")
async def study_answer(body: StudyAnswerBody, services: SatServices = Services):
    unit = _current_unit(services, body.skill_id)
    q = _require_question(services, body.question_id)
    if q.skill_id != unit.skill_id:
        raise _error(400, "wrong_skill", "That question belongs to a different skill.")
    if unit.stage != "practice":
        raise _error(409, "not_allowed", "Guided practice isn't open for this unit right now.")
    correct = grade(q, body.answer)
    note = _timing_note(services, q, correct, body.time_seconds, body.answer)
    attempt = Attempt(skill_id=q.skill_id, correct=correct, occurred_at=time.time(), source="study", question_ref=q.id,
                      student_answer=body.answer, correct_answer=q.key, time_seconds=body.time_seconds)
    services.attempts.add_many([attempt])
    after = services.study.record_practice(unit.skill_id, correct, services.bank.difficulties().get(q.id))
    return {
        "timing": note,
        "attempt_id": attempt.dedupe_key, "correct": correct, "correct_answer": q.key,
        "rationale_text": q.rationale_text, "rationale_image": q.rationale_image, "unit": _unit_view(after, services.study.rules()),
    }


class TipsBody(BaseModel):
    message: str = Field(min_length=1, max_length=600)


@router.post("/study/tips")
async def study_tips(body: TipsBody, services: SatServices = Services):
    """The student tells the tutor how to study ("test soon, only hard problems"); the plan is rebuilt to match."""
    if len(services.attempts.all()) < MIN_ATTEMPTS_FOR_PLAN:
        raise _error(409, "not_enough_data", "Your tutor needs a few results first. Take the diagnostic or add results from a practice test.")
    prefs, reply = await read_tips(body.message.strip(), SAT_PACK, services.study.prefs(), llm=services.llm)
    skill_map, counts = _skill_map(services), services.bank.counts_by_skill()
    units = apply_prefs(order_skills(SAT_PACK, skill_map, counts, None), SAT_PACK, prefs, average_seconds_by_skill(services.attempts.all()))
    if not units:
        reply = "I couldn't find any questions in the bank that match that, so your plan stays as it was."
    else:
        services.study.set_prefs(prefs)
        services.study.save_plan(units, summary=f"Built for you: {prefs.describe()}." if not prefs.empty else "", ai=False)
    services.study.add_tip_exchange(body.message.strip(), reply)
    return _study_state(services)


@router.post("/study/tips/clear")
async def study_tips_clear(services: SatServices = Services):
    services.study.set_prefs(Prefs())
    units = order_skills(SAT_PACK, _skill_map(services), services.bank.counts_by_skill(), None)
    if units:
        services.study.save_plan(units, summary="", ai=False)
    services.study.add_tip_exchange("Clear my instructions", "Back to the normal, full plan.")
    return _study_state(services)


# ---- reviewing what you missed (its own feature, apart from the plan) ---------

@router.get("/review/missed")
async def review_missed(services: SatServices = Services):
    """Every question whose latest answer was wrong, from any practice, with what you answered."""
    latest: dict[str, Attempt] = {}
    for a in services.attempts.all():
        if a.question_ref:
            latest[a.question_ref] = a
    latest = {ref: a for ref, a in latest.items() if not a.correct}
    reviewed = services.study.reviewed()
    items = []
    for ref, a in sorted(latest.items(), key=lambda kv: kv[1].occurred_at):
        q = services.bank.get(ref)
        if q is None:
            continue
        items.append({
            "question": _public(q, services).model_dump(), "your_answer": a.student_answer or "", "correct_answer": q.key,
            "skill_name": SAT_PACK.skill(q.skill_id).name, "reviewed": ref in reviewed,
        })
    return {"items": items, "reviewed": sum(1 for i in items if i["reviewed"]), "total": len(items)}


def _timing_note(services: SatServices, q: BankQuestion, correct: bool, seconds: float | None, answer: str = "") -> dict | None:
    """On time or too long for this kind of question, and a tip for it when it ran over. Counted before this answer is saved.
    None after "I don't know": skipping quickly is not rushing."""
    from supertutor.explain import DONT_KNOW
    from supertutor.pace import par_seconds, question_timing

    if answer == DONT_KNOW:
        return None
    section = _section(q.skill_id)
    par = par_seconds(section, q.difficulty)
    slow_before = sum(1 for a in services.attempts.all() if a.skill_id == q.skill_id and a.time_seconds and a.time_seconds > par)
    return question_timing(seconds=seconds, section=section, difficulty=q.difficulty, skill_id=q.skill_id, correct=correct, prior_slow_on_skill=slow_before)


# ---- picking up exactly where the student left off ---------------------------

class ResumeBody(BaseModel):
    scope: str = Field(min_length=1, max_length=120)
    question_id: str = Field(min_length=1, max_length=200)
    state: dict = {}


@router.put("/resume")
async def resume_save(body: ResumeBody, services: SatServices = Services):
    try:
        services.resume.save(body.scope, body.question_id, body.state)
    except ValueError as exc:
        raise _error(413, "state_too_large", "That is too much to save.") from exc
    return {"ok": True}


@router.get("/resume")
async def resume_get(scope: str = Query(min_length=1, max_length=120), services: SatServices = Services):
    saved = services.resume.get(scope)
    q = services.bank.get(saved[0]) if saved else None
    if not saved or q is None:
        return {"question": None, "state": {}}
    return {"question": _public(q, services).model_dump(), "state": saved[1]}


@router.delete("/resume")
async def resume_clear(scope: str = Query(min_length=1, max_length=120), services: SatServices = Services):
    services.resume.clear(scope)
    return {"ok": True}


class FlagBody(BaseModel):
    question_id: str
    flagged: bool = True


@router.post("/flags")
async def set_flag(body: FlagBody, services: SatServices = Services):
    if services.bank.get(body.question_id) is None:
        raise _error(404, "unknown_question", "That question isn't in your bank.")
    services.flags.set(body.question_id, body.flagged)
    return {"flagged": body.flagged}


@router.get("/flags")
async def list_flags(services: SatServices = Services):
    """Flagged questions, newest first, with the answer so they can be checked."""
    items = []
    seen: set[str] = set()
    for ref in [*services.flags.ids(), *services.flags.learning_ids()]:
        q = services.bank.get(ref)
        if q is None or ref in seen:
            continue
        seen.add(ref)
        items.append({"question": _public(q, services).model_dump(), "correct_answer": q.key, "skill_name": SAT_PACK.skill(q.skill_id).name, "still_learning": services.flags.is_learning(ref)})
    return {"items": items}


class ReviewDone(BaseModel):
    question_id: str


@router.post("/review/done")
async def review_done(body: ReviewDone, services: SatServices = Services):
    services.study.mark_reviewed(body.question_id)
    return {"ok": True}


@router.post("/study/defer")
async def study_defer(body: UnitBody, services: SatServices = Services):
    try:
        services.study.defer(body.skill_id)
    except NotAllowed as exc:
        raise _not_allowed(exc) from exc
    return _study_state(services)


# ---- plan, usage --------------------------------------------------

class PlanBody(BaseModel):
    force: bool = False
    confirmed: bool = False


@router.post("/plan")
async def plan(body: PlanBody, services: SatServices = Services):
    try:
        result = await services.plans.get_or_create(
            _skill_map(services), services.bank.counts_by_skill(), confirmed=body.confirmed, force=body.force
        )
    except (LlmUnavailable, DeepNotConfirmed) as exc:
        raise _model_errors(exc) from exc
    except ValueError as exc:
        raise _error(502, "plan_invalid", str(exc)) from exc
    return result.model_dump()


@router.get("/usage")
async def usage(services: SatServices = Services):
    return services.usage.totals()


# ---- Desmos --------------------------------------------------------------

class DesmosKey(BaseModel):
    key: str


@router.get("/desmos/config")
async def desmos_config(secrets: SecretStore = Depends(get_secrets)):
    """The page key the calculator needs. It is meant to be public in the page, unlike an AI key."""
    return {"key": secrets.get("desmos")}


@router.put("/desmos/key")
async def desmos_set_key(body: DesmosKey, secrets: SecretStore = Depends(get_secrets)):
    try:
        secrets.set("desmos", body.key)
    except InvalidKey as exc:
        raise _error(422, "bad_key", str(exc)) from exc
    return secrets.status("desmos")


@router.delete("/desmos/key")
async def desmos_clear_key(secrets: SecretStore = Depends(get_secrets)):
    secrets.delete("desmos")
    return secrets.status("desmos")


class DesmosSetBody(BaseModel):
    count: int = Field(default=5, ge=1, le=10)
    topic: str | None = Field(default=None, max_length=200)
    difficulty: Literal["easy", "medium", "hard"] | None = None


@router.post("/desmos/set")
async def desmos_make_set(body: DesmosSetBody, services: SatServices = Services):
    """The tutor writes practice questions meant to be solved with Desmos. They are labelled as AI-made."""
    try:
        made = await desmosmod.generate_set(services.llm, count=body.count, topic=body.topic, difficulty=body.difficulty, desmos=True)
    except (LlmUnavailable, DeepNotConfirmed) as exc:
        raise _model_errors(exc) from exc
    if not made:
        raise _error(502, "empty_set", "The tutor didn't come back with usable questions. Try again.")
    added = services.bank.add_many(made)
    return {"added": added, "ids": [q.id for q in made]}


# ---- the tutor -----------------------------------------------------------

class TutorBody(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    #: The question on screen, if any.
    question_id: str | None = Field(default=None, max_length=64)
    #: Whether the student answered it on this screen. A question seen before can be open again (a set redone), so past answers
    #: alone don't count; and the page alone can't unlock the key either: a saved answer must exist too.
    answered: bool = False
    #: The AI explanation already shown for it, so the tutor does not have to write it again.
    explanation: str | None = Field(default=None, max_length=8000)
    calculator: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("message")
    @classmethod
    def _not_blank(cls, v):
        if not v.strip():
            raise ValueError("message is empty")
        return v.strip()


@router.post("/tutor/chat")
async def tutor_chat(body: TutorBody, services: SatServices = Services):
    q = services.bank.get(body.question_id) if body.question_id else None
    try:
        return await Tutor(services).chat(
            body.message, question_id=q.id if q else None, answered=body.answered, explanation=body.explanation,
            calculator=desmosmod.clean_expressions(body.calculator), picture=_picture_for_tutor(services, q) if q else None,
        )
    except (LlmUnavailable, DeepNotConfirmed) as exc:
        raise _model_errors(exc) from exc


@router.get("/tutor/log")
async def tutor_log(services: SatServices = Services):
    return {"log": services.coach.log(60)}


@router.delete("/tutor/log")
async def tutor_clear(services: SatServices = Services):
    services.coach.clear_log()
    return {"log": []}


class BrainNoteBody(BaseModel):
    title: str
    body: str
    skill_ids: list[str] = []
    source: str = "pasted"


class YoutubeBody(BaseModel):
    url: str
    skill_ids: list[str] = []
    title: str | None = None


@router.get("/brain")
async def brain_overview(services: SatServices = Services):
    """Everything the tutor knows: the built-in course notes, notes the student added, and what it remembers about them."""
    return {
        "course": brainmod.course_index(), "mine": services.brain.list(), "memory": brainmod.memory(services, snapshot(services)),
        "skills": [{"id": s.id, "name": s.name} for s in SAT_PACK.skills()],
    }


@router.get("/brain/course/{title}")
async def brain_course_note(title: str):
    from supertutor.vault_notes import NOTES
    if title not in NOTES:
        raise _error(404, "unknown_note", "That course note doesn't exist.")
    return {"title": title, "text": NOTES[title]}


@router.get("/brain/notes/{note_id}")
async def brain_note(note_id: str, services: SatServices = Services):
    found = services.brain.get(note_id)
    if found is None:
        raise _error(404, "unknown_note", "That note isn't saved any more.")
    return found


@router.post("/brain/notes")
async def brain_add(body: BrainNoteBody, services: SatServices = Services):
    try:
        return services.brain.add(body.title, body.body, body.skill_ids, "file" if body.source == "file" else "pasted")
    except brainmod.BrainError as exc:
        raise _error(400, "bad_note", str(exc)) from exc


@router.post("/brain/youtube")
async def brain_youtube(body: YoutubeBody, services: SatServices = Services):
    """Read a video's captions from YouTube and save a short rules note from them."""
    try:
        return await youtubemod.import_video(services, body.url, body.skill_ids, body.title)
    except brainmod.BrainError as exc:
        raise _error(400, "bad_video", str(exc)) from exc
    except (LlmUnavailable, DeepNotConfirmed) as exc:
        raise _model_errors(exc) from exc


@router.delete("/brain/notes/{note_id}")
async def brain_delete(note_id: str, services: SatServices = Services):
    services.brain.delete(note_id)
    return {"ok": True}


@router.get("/sets")
async def list_sets(services: SatServices = Services):
    return {"sets": services.sets.list()}


@router.get("/sets/{set_id}")
async def get_set(set_id: str, services: SatServices = Services):
    found = services.sets.get(set_id)
    if found is None:
        raise _error(404, "unknown_set", "That set isn't saved any more.")
    return {"id": found["id"], "title": found["title"], "count": len(found["question_ids"])}
