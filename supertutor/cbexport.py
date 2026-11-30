"""Import College Board Question Bank PDF exports without a language model.

An export is one question per page group. Each starts with ``Question ID:``, a table giving the domain, skill and
difficulty, then the question, the choices, ``Correct Answer:`` and the official rationale. Everything we need is
printed on the page, so it is read in code:

* reading and writing questions become text (passage, question, choices);
* math questions, and any question with a figure, are cut out of the page as an image, because their equations and
  graphs are not in the text layer;
* the official rationale is kept (as text or as an image) and shown as the free explanation.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import io
from pathlib import Path
import re
import statistics
import threading

from PIL import Image, ImageChops
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from supertutor.bank import BankQuestion, BankStore, Choice
from supertutor.skillnames import resolve_skill_id
from supertutor.pack import SAT_PACK

HEADER = "Assessment Test Domain Skill Difficulty"
SCALE = 1.6
SIDE_MARGIN = 6
_DIFFICULTY = {"easy": "easy", "medium": "medium", "hard": "hard"}
_ESCAPE = re.compile(r"([\\`*_$<>~|#\[\]])")


def _text(page_index_text: str) -> str:
    return page_index_text.replace("\r\n", "\n").replace("\r", "\n")


def _md(text: str) -> str:
    """Make PDF text safe to render as markdown + math (``$``, ``_____`` blanks and ``*`` are all special)."""
    return _ESCAPE.sub(r"\\\1", text)


def is_cb_export(pdf_path: Path) -> bool:
    try:
        doc = pdfium.PdfDocument(str(pdf_path))
    except Exception:  # noqa: BLE001 - unreadable PDFs are handled by the normal importer
        return False
    try:
        if len(doc) == 0:
            return False
        head = _text(doc[0].get_textpage().get_text_range(0, 400))
        return head.lstrip().startswith("Question ID:") and HEADER in head
    finally:
        doc.close()


# ---- text parsing ----------------------------------------------------------------------------------------------


@dataclass
class Fields:
    record_id: str
    section: str  # "rw" | "math"
    domain: str
    skill: str
    difficulty: str | None
    body: str  # question text, still with line breaks
    choices: dict[str, str]
    correct: str
    rationale: str


def _split_domain(rest: str) -> tuple[str, str] | None:
    """``"Algebra Linear equations in one variable"`` -> (domain, skill), by matching the known domain names."""
    norm = lambda s: re.sub(r"[^a-z0-9]+", "", s.casefold())  # noqa: E731
    for domain in sorted(SAT_PACK.domains, key=lambda d: -len(d.name)):
        words = domain.name.split()
        head = rest.split()[: len(words)]
        if norm(" ".join(head)) == norm(domain.name):
            return domain.name, " ".join(rest.split()[len(words):])
    return None


def parse_fields(raw_text: str) -> Fields:
    """Parse one record's text. Raises ``ValueError`` with a plain reason when the page is not a question."""
    text = _text(raw_text)
    m = re.match(r"\s*Question ID:\s*([0-9a-fA-F]+)", text)
    if not m:
        raise ValueError("no question id")
    record_id = m.group(1).lower()
    head = re.search(re.escape(HEADER) + r"\n(.*?)\nQuestion\n", text, re.S)
    if not head:
        raise ValueError("no domain/skill table")
    tokens = " ".join(head.group(1).split())
    tokens = re.sub(r"^SAT\s+", "", tokens)
    if tokens.startswith("Math "):
        section, tokens = "math", tokens[len("Math "):]
    elif tokens.startswith("Reading and Writing "):
        section, tokens = "rw", tokens[len("Reading and Writing "):]
    else:
        raise ValueError(f"unknown test {tokens[:30]!r}")
    difficulty = None
    last = tokens.rsplit(" ", 1)
    if len(last) == 2 and last[1].casefold() in _DIFFICULTY:
        tokens, difficulty = last[0], _DIFFICULTY[last[1].casefold()]
    split = _split_domain(tokens)
    if not split:
        raise ValueError(f"unknown domain in {tokens!r}")
    domain, skill = split
    after = text[head.end() - len("Question\n") :]
    ans = re.search(r"\nCorrect Answer:[ \t]*([^\n]*)", after)
    if ans:
        before, rationale_raw = after[: ans.start()], after[ans.end() :]
        key = ans.group(1).strip().replace("\u2212", "-")
    else:
        # Some pages print no "Correct Answer" line; the rationale states it ("Choice B is correct", "The correct answer is 2.6").
        rat = re.search(r"\nRationale\n", after)
        if not rat:
            raise ValueError("no correct answer or rationale")
        before, rationale_raw = after[: rat.start()], after[rat.start() :]
        key = _key_from_rationale(rationale_raw, "\nAnswer\n" in before)
    body_text = before[len("Question\n") :]
    choices: dict[str, str] = {}
    choice_block = ""
    parts = re.split(r"\nAnswer\n", body_text, maxsplit=1)
    if len(parts) == 2:
        body_text, choice_block = parts
    current = None
    for line in choice_block.split("\n"):
        cm = re.match(r"^([A-D])\.\s?(.*)$", line)
        if cm:
            current = cm.group(1)
            choices[current] = cm.group(2).strip()
        elif current and line.strip():
            choices[current] = (choices[current] + " " + line.strip()).strip()
    rationale = re.sub(r"^\s*Rationale\n", "", rationale_raw.lstrip("\n"))
    return Fields(record_id, section, domain, skill, difficulty, body_text.strip("\n"), choices, key,
                  rationale.strip())


def _key_from_rationale(rationale: str, has_choices: bool) -> str:
    if has_choices:
        m = re.search(r"Choice ([A-D]) is (?:the )?(?:best|correct)", rationale)
        if m:
            return m.group(1)
    else:
        m = re.search(r"correct answer is\s+(-?[\d][\d,]*(?:\.\d+)?(?:/\d+)?)\b", rationale.replace("\u2212", "-"))
        if m:
            return m.group(1).replace(",", "")
    raise ValueError("the answer appears only inside an image, so it cannot be read")


def _paragraphs(lines: list[str], tops: list[float | None]) -> list[str]:
    """Group wrapped lines into paragraphs using the vertical gap before each line."""
    gaps = [tops[i - 1] - tops[i] for i in range(1, len(lines)) if tops[i] is not None and tops[i - 1] is not None]
    if not gaps:
        return [" ".join(lines)]
    normal = statistics.median(gaps)
    out: list[list[str]] = [[lines[0]]]
    for i in range(1, len(lines)):
        gap = (tops[i - 1] - tops[i]) if tops[i] is not None and tops[i - 1] is not None else normal
        if gap > normal * 1.5:
            out.append([])
        out[-1].append(lines[i])
    return [" ".join(p).strip() for p in out if p]


def split_passage(body: str, tops: list[float | None]) -> tuple[str | None, str]:
    """Separate a reading passage from the question sentence that follows it (the last paragraph)."""
    lines = [ln.strip() for ln in body.split("\n") if ln.strip()]
    if len(lines) != len(tops):
        tops = [None] * len(lines)
    paras = _paragraphs(lines, tops)
    if len(paras) <= 1:
        return None, paras[0] if paras else body.strip()
    return "\n\n".join(paras[:-1]), paras[-1]


# ---- underlined text ----------------------------------------------------------------------------------------------
#
# Many reading questions refer to "the underlined sentence" or "the underlined claim". The PDF draws the underline as a thin line under the
# words, so the text layer alone loses it and the question cannot be answered. We find those lines, work out which characters sit on them, and
# mark the run with sentinel characters that are turned into <u>...</u> once the text has been parsed.

U_START, U_END = "\ue000", "\ue001"
_SENTINELS = re.compile("[\ue000\ue001]")


def _thin_lines(page: pdfium.PdfPage) -> list[tuple[float, float, float, float]]:
    """Every thin horizontal stroke on the page as (left, bottom, right, top)."""
    out = []
    try:
        for obj in page.get_objects():
            if obj.type != pdfium_c.FPDF_PAGEOBJ_PATH:
                continue
            left, bottom, right, top = obj.get_bounds()
            if top - bottom < 2.5 and right - left > 3:
                out.append((left, bottom, right, top))
    except Exception:  # noqa: BLE001 - a page whose drawing cannot be read simply has no underlines
        return []
    return out


def _mark_underlines(page: "_Page", band: tuple[float, float] | None = None) -> str:
    """The page's text with each underlined run wrapped in sentinels. Only the question and its choices are marked, not the header table.

    ``band`` is the vertical stretch (bottom, top) of a graph or table that is kept as a picture: the words printed inside it are left out of the text.
    """
    raw, tp = page.raw, page.textpage
    lines = _thin_lines(page.page)
    if not lines and band is None:
        return raw
    first = re.search(r"\nQuestion\r?\n", raw)
    start = first.end() if first else 0
    last = re.search(r"\n(?:Correct Answer:|Rationale)", raw[start:])
    stop = start + last.start() if last else len(raw)
    mask = [False] * len(raw)
    for i in range(start, stop):
        if not raw[i].strip():
            continue
        try:
            left, bottom, right, _top = tp.get_charbox(i)
        except pdfium.PdfiumError:
            continue
        mid = (left + right) / 2
        for l, b, r, t in lines:
            if l - 0.6 <= mid <= r + 0.6 and bottom - 4 <= b and t <= bottom + 2.6:
                mask[i] = True
                break
    for i in range(start + 1, stop - 1):  # a space between two underlined words is underlined too
        if raw[i] == " " and mask[i - 1] and mask[i + 1]:
            mask[i] = True
    drop = [False] * len(raw)
    if band is not None:
        for i in range(start, stop):
            if not raw[i].strip():
                continue
            try:
                _l, bottom, _r, top = tp.get_charbox(i)
            except pdfium.PdfiumError:
                continue
            if band[0] - 1 <= (bottom + top) / 2 <= band[1] + 1:
                drop[i] = True
        for i in range(start, stop):  # the spaces and line breaks around dropped words go too
            if raw[i].isspace() and (i > 0 and drop[i - 1] or i + 1 < len(raw) and drop[i + 1]):
                drop[i] = True
    if not any(mask) and not any(drop):
        return raw
    out: list[str] = []
    open_run = False
    for i, ch in enumerate(raw):
        if drop[i]:
            if open_run:
                out.append(U_END)
                open_run = False
            continue
        if open_run and (not mask[i] or ch in "\r\n"):
            out.append(U_END)
            open_run = False
        if mask[i] and not open_run:
            out.append(U_START)
            open_run = True
        out.append(ch)
    if open_run:
        out.append(U_END)
    return "".join(out)


def _underlined(text: str) -> str:
    """Turn the sentinels into <u> tags, joining runs that were split by a line break."""
    text = re.sub("\ue001(\\s*)\ue000", r"\1", text)
    return text.replace(U_START, "<u>").replace(U_END, "</u>")


# ---- page geometry and images ----------------------------------------------------------------------------------


@dataclass
class _Page:
    index: int
    page: pdfium.PdfPage
    textpage: pdfium.PdfTextPage
    raw: str


def _first_box(tp, raw: str, pattern: str, group: int = 0):
    m = re.search(pattern, raw)
    if not m:
        return None, None
    idx = m.start(group)
    return m, tp.get_charbox(idx)


def _content_bounds(p: _Page) -> tuple[float, float]:
    """(top_y, bottom_y) in PDF space of the text on the page; the whole page when it has no text (picture-only)."""
    raw, tp = p.raw, p.textpage
    page_top = p.page.get_height()
    first = next((i for i, c in enumerate(raw) if not c.isspace()), None)
    last = next((i for i in range(len(raw) - 1, -1, -1) if not raw[i].isspace()), None)
    if first is None or last is None:
        return page_top, 0.0
    try:
        return tp.get_charbox(first)[3] + 2, max(tp.get_charbox(last)[1] - 6, 0)
    except pdfium.PdfiumError:
        return page_top, 0.0


def _render(p: _Page, y_hi: float, y_lo: float) -> Image.Image | None:
    height, width = p.page.get_height(), p.page.get_width()
    y_hi, y_lo = min(y_hi, height), max(y_lo, 0)
    if y_hi - y_lo < 6:
        return None
    image = p.page.render(scale=SCALE, crop=(SIDE_MARGIN, y_lo, SIDE_MARGIN, height - y_hi)).to_pil().convert("L")
    bbox = ImageChops.invert(image).getbbox()
    if not bbox:
        return None
    pad = 8
    return image.crop((0, max(bbox[1] - pad, 0), image.width, min(bbox[3] + pad, image.height)))


def _stack(pieces: list[Image.Image]) -> bytes | None:
    pieces = [p for p in pieces if p is not None]
    if not pieces:
        return None
    canvas = Image.new("L", (max(p.width for p in pieces), sum(p.height for p in pieces)), 255)
    y = 0
    for piece in pieces:
        canvas.paste(piece, (0, y))
        y += piece.height
    out = io.BytesIO()
    canvas.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _pieces(pages: list[_Page], start_pat: str, end_pat: str | None) -> list[Image.Image]:
    """Image pieces for the region from ``start_pat`` (label) to ``end_pat`` (label) or the end of the record."""
    pieces: list[Image.Image] = []
    active = False
    for p in pages:
        top, bottom = _content_bounds(p)
        s_idx = e_idx = None
        if not active:
            sm = re.search(start_pat, p.raw)
            if not sm:
                continue
            active, s_idx = True, sm.start(1)
            y_hi = p.textpage.get_charbox(s_idx)[1] - 3
        else:
            y_hi = top
        finished = False
        y_lo = bottom
        if end_pat:
            em = re.search(end_pat, p.raw[s_idx or 0 :])
            if em:
                e_idx = (s_idx or 0) + em.start(1)
                # Stop above the label with room to spare: the tight box misses the tops of tall letters, which would leak the answer.
                y_lo, finished = p.textpage.get_charbox(e_idx, loose=True)[3] + 3, True
        piece = _render(p, y_hi, y_lo)
        if piece is not None:
            pieces.append(piece)
        if finished:
            break
    return pieces


def _question_area(p: _Page) -> tuple[float, float]:
    """(top, bottom) of the question and its choices on the page."""
    sm = re.search(r"\n(Question)\r?\n", p.raw)
    em = re.search(r"\n(Correct Answer:|Rationale)\n?", p.raw)
    y_hi = p.textpage.get_charbox(sm.start(1))[1] if sm else p.page.get_height()
    y_lo = p.textpage.get_charbox(em.start(1))[3] if em else 0
    return y_hi, y_lo


def _drawn_objects(p: _Page) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Pictures and chart/table strokes in the question area. Underline strokes and the little dots in front of notes are not figures."""
    y_hi, y_lo = _question_area(p)
    found = []
    for obj in p.page.get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE, pdfium_c.FPDF_PAGEOBJ_PATH)):
        left, bottom, right, top = obj.get_bounds()
        if not (top <= y_hi + 1 and bottom >= y_lo - 1):
            continue
        if obj.type == pdfium_c.FPDF_PAGEOBJ_IMAGE:
            found.append(("image", (left, bottom, right, top)))
        elif not ((top - bottom) < 2.5 and (right - left) > 3) and not ((top - bottom) < 5 and (right - left) < 5):
            found.append(("path", (left, bottom, right, top)))
    return found


def _has_figure(p: _Page) -> bool:
    """True when the question area holds an image or a drawn chart/table (many vector shapes)."""
    drawn = _drawn_objects(p)
    return any(kind == "image" for kind, _ in drawn) or len(drawn) >= 6


def _line_tops(p: _Page) -> dict[int, list[tuple[float, float, float, float]]]:
    """The characters of the page grouped by line (their top edge, rounded), each with its box."""
    rows: dict[int, list[tuple[float, float, float, float]]] = {}
    for i, ch in enumerate(p.raw):
        if not ch.strip():
            continue
        try:
            rows.setdefault(round(p.textpage.get_charbox(i)[3]), []).append(p.textpage.get_charbox(i))
        except pdfium.PdfiumError:
            continue
    return rows


def _figure_band(p: _Page) -> tuple[float, float] | None:
    """The vertical stretch (bottom, top) a graph or table fills, with its title above it, or None when there is no clear figure."""
    drawn = _drawn_objects(p)
    if not (any(kind == "image" for kind, _ in drawn) or len(drawn) >= 6):
        return None
    top = max(b[3] for _, b in drawn) + 2
    bottom = min(b[1] for _, b in drawn) - 2
    width = p.page.get_width()
    # A short, centred line just above the graph is its title ("Total Areas of Five Pueblo Nations").
    for row_top, boxes in sorted(_line_tops(p).items()):
        if top - 2 <= row_top <= top + 48 and len(boxes) <= 90:
            lo, hi = min(b[0] for b in boxes), max(b[2] for b in boxes)
            if abs((lo + hi) / 2 - width / 2) < width * 0.12 and (hi - lo) < width * 0.8:
                top = max(top, max(b[3] for b in boxes) + 2)
    return bottom, top


# ---- the import --------------------------------------------------------------------------------------------------


@dataclass
class CbResult:
    added: int = 0
    records: int = 0
    problems: list[str] = field(default_factory=list)
    questions: list[BankQuestion] = field(default_factory=list)


def _build(fields: Fields, pages: list[_Page], source: str, band: tuple[float, float] | None = None) -> tuple[BankQuestion, dict[str, bytes]]:
    skill_id = resolve_skill_id(fields.domain, fields.skill)
    if not skill_id:
        raise ValueError(f"unrecognised skill {fields.skill!r}")
    letter = re.fullmatch(r"[A-D]", fields.correct.strip().upper())
    kind = "mcq" if letter else "grid_in"
    images: dict[str, bytes] = {}
    # A reading question with a graph or table keeps the words as text (so they can be highlighted and all share one size) and only the graph as a picture.
    image_mode = fields.section == "math" or (band is None and _has_figure(pages[0]))
    stem, passage, choices = "", None, None
    if image_mode:
        data = _stack(_pieces(pages, r"\n(Question)\r?\n", r"\n(Correct Answer:|Rationale)\n?"))
        if not data:
            raise ValueError("could not cut the question out of the page")
        images["question"] = data
        if kind == "mcq":
            choices = [Choice(label=c, text_latex="") for c in "ABCD"]
    else:
        raw = pages[0].raw
        tops: list[float | None] = []
        body_lines = [ln for ln in fields.body.split("\n") if ln.strip()]
        # Find each body line's vertical position on the first page so paragraphs can be told apart.
        base = raw.find(_SENTINELS.sub("", body_lines[0])) if body_lines else -1
        cursor = max(base, 0)
        for line in body_lines:
            line = _SENTINELS.sub("", line)
            at = raw.find(line, cursor)
            tops.append(pages[0].textpage.get_charbox(at, loose=True)[3] if at >= 0 else None)
            cursor = at + len(line) if at >= 0 else cursor
        passage_text, stem_text = split_passage(fields.body, tops)
        passage = _underlined(_md(passage_text)) if passage_text else None
        stem = _underlined(_md(stem_text))
        if kind == "mcq":
            if sorted(fields.choices) != list("ABCD"):
                raise ValueError("expected four answer choices")
            choices = [Choice(label=c, text_latex=_underlined(_md(fields.choices[c]))) for c in "ABCD"]
    if band is not None and not image_mode:
        figure = _render(pages[0], band[1], band[0])
        if figure is None:
            raise ValueError("could not cut the graph out of the page")
        images["figure"] = _stack([figure]) or b""
    rationale_text, rationale_img = None, False
    if image_mode:
        data = _stack(_pieces(pages, r"\n(Rationale)\r?\n", None))
        if data:
            images["rationale"], rationale_img = data, True
    else:
        rationale_text = _md(" ".join(fields.rationale.split())) or None
    question = BankQuestion(
        id=f"cb-{fields.record_id}", skill_id=skill_id, kind=kind, difficulty=fields.difficulty,
        stem_latex=stem, passage_latex=passage, choices=choices, key=fields.correct.strip().upper() if letter
        else fields.correct.strip(), source=source, rationale_text=rationale_text,
        question_image="question" in images, rationale_image=rationale_img, figure_image="figure" in images,
    )
    return question, images


def import_cb_export(
    pdf_path: Path,
    store: BankStore,
    *,
    progress: Callable[[int, int, int], None] | None = None,
    cancel: threading.Event | None = None,
) -> CbResult:
    """Read every question in a College Board export into ``store``. ``progress(pages_done, pages, added)``."""
    result = CbResult()
    pdf_path = Path(pdf_path)
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        total = len(doc)
        source = f"collegeboard:{pdf_path.name}"
        pending: list[tuple[BankQuestion, dict[str, bytes]]] = []

        def flush() -> None:
            if pending:
                result.added += store.add_with_images(pending)
                pending.clear()

        def finish(record: list[_Page]) -> None:
            if not record:
                return
            result.records += 1
            try:
                first = record[0]
                band = _figure_band(first) if "Reading and Writing" in first.raw[:400] else None
                try:
                    fields = parse_fields("\n".join(_mark_underlines(p, band if p is first else None) for p in record))
                    question, images = _build(fields, record, source, band)
                except Exception:  # noqa: BLE001 - if the words cannot be separated from the graph, keep the whole page as a picture
                    if band is None:
                        raise
                    fields = parse_fields("\n".join(_mark_underlines(p) for p in record))
                    question, images = _build(fields, record, source)
                pending.append((question, images))
                result.questions.append(question)
            except Exception as exc:  # noqa: BLE001 - one bad page must not stop a 2,000-page import
                head = _text(record[0].raw)[:40].replace("\n", " ")
                result.problems.append(f"page {record[0].index + 1} ({head.strip()}): {exc}")
            if len(pending) >= 40:
                flush()

        record: list[_Page] = []
        for i in range(total):
            if cancel is not None and cancel.is_set():
                break
            page = doc[i]
            tp = page.get_textpage()
            raw = tp.get_text_range()
            starts = _text(raw).lstrip().startswith("Question ID:")
            if starts:
                finish(record)
                record = []
            if record or starts:
                record.append(_Page(i, page, tp, raw))
            if progress and (i % 10 == 0 or i == total - 1):
                progress(i + 1, total, result.added + len(pending))
        if cancel is None or not cancel.is_set():
            finish(record)
        flush()
        if progress:
            progress(total, total, result.added)
        return result
    finally:
        doc.close()
