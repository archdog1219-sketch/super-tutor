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
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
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


def _is_equation(line: str) -> bool:
    """A line that is only equation pictures (tokens), or text with an ``=`` in it."""
    return "=" in line or (EQ_START in line and not re.sub(rf"{EQ_START}\d+{EQ_END}|\s", "", line))


def parse_fields(raw_text: str) -> Fields:
    """Parse one record's text. Raises ``ValueError`` with a plain reason when the page is not a question."""
    if len(raw_text) > 60_000:   # a real question page is a few thousand characters; a crafted one would make the parsing quadratic
        raise ValueError("page text too long to be a question")
    text = _text(raw_text).replace("￾", "-")   # the PDF's hyphen in words like "cross-generational"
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
            prev = choices[current].rsplit("\n", 1)[-1]
            # a line that is itself an equation, right after another equation, is the next row of a stacked system; prose wraps with a space
            sep = "\n" if _is_equation(prev) and _is_equation(line) else " "
            choices[current] = (choices[current] + sep + line.strip()).strip()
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


_ROMAN_MULTI = re.compile(r"(?:I{1,3}|IV|VI{0,3})\.\s")
_ROMAN = re.compile(r"(?:I{1,3}|IV|VI{0,3})\.\s")   # "I. The median", "II. ..." - numbered statements


def _split_roman_on_line(line: str) -> list[str]:
    """A single line may contain multiple Roman statements glued together (e.g., 'I. The median II. The mean').
    Split them into separate lines so they become separate paragraphs."""
    parts = _ROMAN_MULTI.split(line)
    if len(parts) <= 1:
        return [line]
    # _ROMAN_MULTI.split keeps the delimiters when using capturing groups; re-split with findall
    matches = list(_ROMAN_MULTI.finditer(line))
    if not matches:
        return [line]
    out = []
    last_end = 0
    for m in matches:
        if m.start() > last_end:
            out.append(line[last_end:m.start()].strip())
        out.append(line[m.start():m.end() - 1].strip())  # the Roman numeral with its dot
        last_end = m.end() - 1
    if last_end < len(line):
        out.append(line[last_end:].strip())
    return [p for p in out if p]


def _paragraphs(lines: list[str], tops: list[float | None]) -> list[str]:
    """Group wrapped lines into paragraphs using the vertical gap before each line."""
    gaps = [tops[i - 1] - tops[i] for i in range(1, len(lines)) if tops[i] is not None and tops[i - 1] is not None]
    # the line spacing inside a paragraph: a low quartile, since in a short text the paragraph gaps can be half of all gaps
    normal = sorted(gaps)[len(gaps) // 4] if gaps else float("inf")
    out: list[list[str]] = [[lines[0]]]
    for i in range(1, len(lines)):
        gap = (tops[i - 1] - tops[i]) if tops[i] is not None and tops[i - 1] is not None else normal
        alone = _EQ_TOKEN.fullmatch(lines[i]) or _EQ_TOKEN.fullmatch(lines[i - 1])   # an equation printed on its own line
        more = lines[i][:1].islower()   # a line that starts in lower case goes on with the sentence above it
        credit = lines[i].startswith("©") or lines[i - 1].startswith("©")   # a passage's copyright line stands on its own
        if (gap > normal * 1.5 and not more) or alone or credit or _ROMAN.match(lines[i]):
            out.append([])
        out[-1].append(lines[i])
    return [" ".join(p).strip() for p in out if p]


# _ROMAN is defined earlier with the end-of-line variant


def split_passage(body: str, tops: list[float | None]) -> tuple[str | None, str]:
    """Separate a reading passage from the question sentence that follows it (the last paragraph)."""
    lines = [ln.strip() for ln in body.split("\n") if ln.strip()]
    if len(lines) != len(tops):
        tops = [None] * len(lines)
    paras = _paragraphs(lines, tops)
    if len(paras) <= 1:
        return None, paras[0] if paras else body.strip()
    last = 1
    while last < len(paras) and _ROMAN.match(paras[-1 - last]) and _ROMAN.match(paras[-1]):
        last += 1   # numbered statements stay together
    return "\n\n".join(paras[:-last]) or None, "\n\n".join(paras[-last:])


# ---- underlined text ----------------------------------------------------------------------------------------------
#
# Many reading questions refer to "the underlined sentence" or "the underlined claim". The PDF draws the underline as a thin line under the
# words, so the text layer alone loses it and the question cannot be answered. We find those lines, work out which characters sit on them, and
# mark the run with sentinel characters that are turned into <u>...</u> once the text has been parsed.

U_START, U_END = "\ue000", "\ue001"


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


# ---- equations kept as small inline pictures ---------------------------------------------------------------------
#
# In a math question the words are real text, but every equation is drawn as vector shapes and the text layer leaves a gap where it goes. So each
# equation is cut out as its own small picture and put back into the sentence at its place, sized to match the words around it. A graph or table
# stays one picture. The result is a question whose words can be highlighted and all share one size, with the equations exactly as printed.

EQ_START, EQ_END = "\ue002", "\ue003"
_EQ_TOKEN = re.compile("\ue002(\\d+)\ue003")
_SENTINELS = re.compile("[\ue000\ue001]|\ue002\\d+\ue003")
EQ_SCALE = 4          # pixels per PDF point for an equation picture
EQ_PAD = 1.5          # points of white around it
MAX_EQUATIONS = 40
EQ_SHOW = 0.84        # the printed equations are drawn larger than the sentence around them; shown at the size of the words


@dataclass
class _Math:
    equations: list[tuple[float, float, float, float]]   # (left, bottom, right, top), in reading order
    figure: tuple[float, float, float, float] | None
    fs: float                                             # the text's font size in points, roughly
    anchors: dict[int, int] = field(default_factory=dict)  # equation number -> where its answer letter ends in the text
    bitmaps: set[int] = field(default_factory=set)         # equation numbers that are bitmaps, whose edges are exact

    def pad(self, n: int) -> float:
        return 0.0 if n in self.bitmaps else EQ_PAD


def _area_chars(p: _Page) -> list[tuple[int, float, float, float, float]]:
    """(index, left, bottom, right, top) of every printed character in the question and its choices."""
    raw, tp = p.raw, p.textpage
    sm = re.search(r"\nQuestion\r?\n", raw)
    start = sm.end() if sm else 0
    em = re.search(r"\n(?:Correct Answer:|Rationale)", raw[start:])
    stop = start + em.start() if em else len(raw)
    out = []
    for i in range(start, stop):
        if raw[i].strip():
            try:
                out.append((i, *tp.get_charbox(i)))
            except pdfium.PdfiumError:
                continue
    return out


def _all_drawn(p: _Page) -> list[tuple[str, list[float]]]:
    y_hi, y_lo = _question_area(p)
    out = []
    for kind, (l, b, r, t) in _page_shapes(p):
        if t <= y_hi + 1 and b >= y_lo - 1:
            out.append((kind, [l, b, r, t]))
    return out


def _union_boxes(boxes: list[list[float]], gap_x: float, gap_y: float, blocked=None) -> list[list[int]]:
    """Group boxes that touch (within the given gaps). ``blocked(a, b)`` can forbid joining two boxes."""
    n = len(boxes)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    order = sorted(range(n), key=lambda i: boxes[i][0])
    reach = 0.0
    for pos, i in enumerate(order):
        bi = boxes[i]
        reach = max(reach, bi[2])
        for j in order[pos + 1:]:
            bj = boxes[j]
            if bj[0] > reach + gap_x:
                break
            if bj[0] > bi[2] + gap_x or bi[1] > bj[3] + gap_y or bj[1] > bi[3] + gap_y:
                continue
            if blocked is None or not blocked(bi, bj):
                parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def _bounds(boxes: list[list[float]]) -> list[float]:
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _answer_pictures(p: _Page, bitmaps: list[list[float]], chars) -> list[tuple[list[float], int]]:
    """Bitmaps that are an answer: right beside an "A." to "D." with no words in between. Each with the position of that dot."""
    answers = re.search(r"\nAnswer\r?\n", p.raw)
    if not answers:
        return []
    found: list[tuple[list[float], int]] = []
    for label in re.finditer(r"\n[A-D](\.)", p.raw[answers.start():]):
        dot = answers.start() + label.start(1)
        try:
            _l, bottom, right, top = p.textpage.get_charbox(dot - 1)
            right = max(right, p.textpage.get_charbox(dot)[2])
        except pdfium.PdfiumError:
            continue
        mid = (bottom + top) / 2
        beside = [b for b in bitmaps if b[1] - 2 <= mid <= b[3] + 2 and b[0] >= right - 1]
        if not beside:
            continue
        picture = min(beside, key=lambda b: b[0])
        if not any(c[1] >= right and c[3] <= picture[0] and c[2] < top and c[4] > bottom for c in chars):
            found.append((picture, dot))
    return found


def _math_layout(p: _Page) -> _Math | None:
    """Find the graph or table of a math question (long ruled lines, or a bitmap) and group everything else into equations.

    The graph is found from its long lines only, so it cannot swallow the equations printed just below it. None when it cannot be done cleanly.
    """
    drawn = _all_drawn(p)
    chars = _area_chars(p)
    if not chars:
        return None
    heights = sorted(c[4] - c[2] for c in chars)
    fs = max(heights[len(heights) // 2] / 1.17, 6.0)
    boxes = [d[1] for d in drawn]

    # 1. the graph or table: long ruled lines that cross (axes, grid, table borders), or a bitmap
    long_ids = [i for i, (kind, b) in enumerate(drawn) if kind == "path" and min(b[2] - b[0], b[3] - b[1]) < 2.5 and max(b[2] - b[0], b[3] - b[1]) >= 25]
    cores: list[list[float]] = []
    for group in _union_boxes([boxes[i] for i in long_ids], 1.5, 1.5):
        parts = [boxes[long_ids[k]] for k in group]
        crosses = any(b[2] - b[0] > b[3] - b[1] for b in parts) and any(b[3] - b[1] > b[2] - b[0] for b in parts)
        if crosses or len(parts) >= 3:
            cores.append(_bounds(parts))

    def standalone(b: list[float], inside=lambda c: False) -> bool:
        """No word of the page sits level with it: it is not part of a sentence or an answer line."""
        return not any(c[2] < b[3] and c[4] > b[1] and not inside(c) for c in chars)

    if not cores:
        # A number line (the axis of a dot plot or box plot): one long line crossed by four or more short ticks, alone on its row.
        thin = [b for kind, b in drawn if kind == "path" and min(b[2] - b[0], b[3] - b[1]) < 2.5]
        for i in long_ids:
            a = boxes[i]
            flat = a[2] - a[0] > a[3] - a[1]
            ticks = [t for t in thin if t is not a and ((t[3] - t[1] > t[2] - t[0]) == flat) and max(t[2] - t[0], t[3] - t[1]) < 25
                     and (a[0] - 1 <= (t[0] + t[2]) / 2 <= a[2] + 1 and t[1] <= a[3] and t[3] >= a[1] if flat
                          else a[1] - 1 <= (t[1] + t[3]) / 2 <= a[3] + 1 and t[0] <= a[2] and t[2] >= a[0])]
            if len(ticks) >= 4 and standalone(a):
                cores.append(_bounds([a, *ticks]))
                break
    # Each bitmap is its own picture: an answer, an equation, or the graph. Joining them would swallow the words in between.
    bitmaps = [b for kind, b in drawn if kind == "image"]
    answers = _answer_pictures(p, bitmaps, chars)
    other = [b for b in bitmaps if all(b is not a for a, _dot in answers)]

    def beside_words(b: list[float]) -> bool:
        reach = fs * 0.7
        return any(c[1] < b[2] + reach and c[3] > b[0] - reach and c[2] < b[3] and c[4] > b[1] for c in chars)

    def large(b: list[float]) -> bool:
        return (b[3] - b[1]) >= 48 or ((b[2] - b[0]) >= 120 and (b[3] - b[1]) >= 36)

    graphs = [b for b in other if large(b) and not beside_words(b)]
    small = [b for b in other if all(b is not g for g in graphs)]
    cores.extend(graphs)
    if len(cores) > 1:
        return None   # several pictures (for example four graphs as the answer choices): keep the whole page as a picture
    figure = [cores[0][0] - 0.6, cores[0][1] - 0.6, cores[0][2] + 0.6, cores[0][3] + 0.6] if cores else None

    def in_figure(b: list[float]) -> bool:
        return bool(figure) and figure[0] <= (b[0] + b[2]) / 2 <= figure[2] and figure[1] <= (b[1] + b[3]) / 2 <= figure[3]

    # 2. everything else is equations: shapes that touch with no printed word between them
    rest = [b for kind, b in drawn if kind != "image" and not in_figure(b)]

    def text_between(a: list[float], b: list[float]) -> bool:
        if max(a[1] - b[3], b[1] - a[3]) > 2.5:   # further apart than shapes in one line of math: only a fraction bar and what is under it
            bar, other = (a, b) if a[3] - a[1] < b[3] - b[1] else (b, a)
            if not (bar[3] - bar[1] < 1.5 and bar[2] - bar[0] < 30 and abs((other[0] + other[2] - bar[0] - bar[2]) / 2) <= max((bar[2] - bar[0]) / 4, 2)):   # not a table's rule; near its middle, not a glyph of the line above an overline
                return True
        lo, hi = (a, b) if a[0] <= b[0] else (b, a)
        left, right = lo[2], hi[0]
        if right - left <= 0.5:
            return False
        y0, y1 = min(a[1], b[1]), max(a[3], b[3])
        return any(left < (c[1] + c[3]) / 2 < right and c[2] < y1 and c[4] > y0 for c in chars)

    def line_of(b: list[float]) -> float | None:
        """The baseline of the line of words level with the middle of a shape, or None (a superscript, a fraction's top)."""
        cy = (b[1] + b[3]) / 2
        level = [c[2] for c in chars if c[2] - 0.5 <= cy <= c[4] + 0.5]
        return statistics.median(level) if level else None

    def by_line(group: list[int]) -> list[list[int]]:
        """Equations on two lines of words ("I." and "II." each with its own) can sit close enough to join: split them again,
        each shape going with the line it is level with, or the nearest one."""
        lines: dict[float, list[int]] = {}
        for k in group:
            y = line_of(rest[k])
            if y is not None:
                lines.setdefault(next((u for u in lines if abs(u - y) < fs), y), []).append(k)
        if len(lines) < 2:
            return [group]
        mid = {u: statistics.mean((rest[k][1] + rest[k][3]) / 2 for k in ks) for u, ks in lines.items()}
        out: dict[float, list[int]] = {}
        for k in group:
            cy = (rest[k][1] + rest[k][3]) / 2
            out.setdefault(min(mid, key=lambda u: abs(mid[u] - cy)), []).append(k)
        return list(out.values())

    def at_words(group: list[int]) -> list[list[float]]:
        """Segment names with a bar over each ("ST, QP") join through the bars, which reach over the comma between them:
        a printed character inside the group splits it there, each shape going to the side its middle is on, and each
        picture stops at that character so it does not show the end of its neighbour."""
        box = _bounds([rest[k] for k in group])
        cuts = sorted((c[1], c[3]) for c in chars if box[0] < (c[1] + c[3]) / 2 < box[2] and c[2] < box[3] and c[4] > box[1])
        if not cuts:
            return [box]
        parts: dict[int, list[int]] = {}
        for k in group:
            parts.setdefault(sum((l + r) / 2 < (rest[k][0] + rest[k][2]) / 2 for l, r in cuts), []).append(k)
        out = []
        for n, ks in sorted(parts.items()):
            b = _bounds([rest[k] for k in ks])
            # EQ_PAD in from the cut: the white margin added when the picture is cut out must not reach back over it
            out.append([max(b[0], cuts[n - 1][1] + EQ_PAD) if n else b[0], b[1], min(b[2], cuts[n][0] - EQ_PAD) if n < len(cuts) else b[2], b[3]])
        return out

    groups = _union_boxes(rest, max(fs * 0.8, 5.0), 3.5, text_between)   # 3.5: a small denominator can sit 3 points under its bar
    inline = [_bounds([rest[k] for k in g]) for g in groups]
    shapes_of = {id(b): g for b, g in zip(inline, groups)}   # split only what is left once the figure has taken its share (a table's cells hold words too)

    # The printed lines of words (before the answers), each as (left, bottom, right, top). A graph's axis titles and tick
    # numbers are often real text, each on a line of its own.
    answers_at = re.search(r"\nAnswer\r?\n", p.raw)
    runs: list[list[float]] = []
    last = None
    for c in chars:
        if answers_at and c[0] >= answers_at.start():
            break
        if last is None or "\n" in p.raw[last:c[0]]:
            runs.append(list(c[1:]))
        else:
            runs[-1] = _bounds([runs[-1], list(c[1:])])
        last = c[0]
    text_left = min(c[1] for c in chars)

    def expand(figure: list[float], inline: list[list[float]]) -> tuple[list[float], list[list[float]]]:
        """A figure's tick labels, axis names, line names and side labels (such as an unlabelled side's "x") sit just
        outside its drawn shape, or a little further off on rows of their own: they belong to the picture unless they are
        part of a sentence. A sentence line starts at the left edge of the text; a label does not."""
        unit = max(fs, 7.0)

        def inside(b) -> bool:
            return figure[0] <= (b[0] + b[2]) / 2 <= figure[2] and figure[1] <= (b[1] + b[3]) / 2 <= figure[3]

        def near(b: list[float], reach: float) -> bool:
            dx = max(figure[0] - b[2], b[0] - figure[2], 0)
            dy = max(figure[1] - b[3], b[1] - figure[3], 0)
            return dx <= reach and dy <= reach

        def grow(b: list[float]) -> None:
            figure[:] = [min(figure[0], b[0]), min(figure[1], b[1]), max(figure[2], b[2]), max(figure[3], b[3])]

        figure = list(figure)
        edge = [b for b in [*(list(c[1:]) for c in chars), *inline] if b[0] <= text_left + 3]   # what starts a sentence line
        labels = [r for r in runs if not any(e[1] < r[3] and e[3] > r[1] for e in edge)]
        for _ in range(12):
            before = list(figure)
            keep = []
            for b in inline:
                # drawn through the figure (the rest of a table whose header row was found first): part of it. A tall
                # equation in the sentence under it may graze its edge; that is not "through".
                common = max(min(b[2], figure[2]) - max(b[0], figure[0]), 0) * max(min(b[3], figure[3]) - max(b[1], figure[1]), 0)
                overlaps = common > 0.5 * min((b[2] - b[0]) * (b[3] - b[1]), (figure[2] - figure[0]) * (figure[3] - figure[1]))
                # words drawn inside its frame (a table's header cells) do not make it part of a sentence
                enclosed = lambda c, b=b: inside(c[1:]) or (b[0] <= (c[1] + c[3]) / 2 <= b[2] and b[1] <= (c[2] + c[4]) / 2 <= b[3])  # noqa: E731
                if overlaps or (near(b, unit * 1.5) and not beside_words(b)) or (near(b, unit * 3) and standalone(b, enclosed)):
                    grow(b)
                else:
                    keep.append(b)
            for r in labels:
                # an axis title sits further off, but level with the figure's side or centred under it
                beside = figure[0] <= (r[0] + r[2]) / 2 <= figure[2] or figure[1] <= (r[1] + r[3]) / 2 <= figure[3]
                if near(r, unit * 2) or (beside and near(r, unit * 4)):
                    grow(r)   # the whole label: a tick number half inside the frame ("15" with its "1" outside) is not cut
            inline = [b for b in keep if not inside(b)]
            if figure == before:
                break
        return figure, inline

    if figure:
        figure, inline = expand(figure, inline)
    big = [b for b in inline if (b[3] - b[1]) >= 48 or ((b[2] - b[0]) >= 120 and (b[3] - b[1]) >= 36)]
    if big:
        if figure or len(big) > 1:
            return None
        figure = [big[0][0] - 0.6, big[0][1] - 0.6, big[0][2] + 0.6, big[0][3] + 0.6]   # a picture with no ruled lines, such as a pie chart
        inline = [b for b in inline if b is not big[0]]
        figure, inline = expand(figure, inline)   # the same figure, found a different way, can still have labels sitting just outside it
    inline = [part for b in inline for line in by_line(shapes_of[id(b)]) for part in at_words(line)]
    inline += [b for b in small if not in_figure(b)] + [a for a, _dot in answers]
    if len(inline) > MAX_EQUATIONS:
        return None
    inline = [b for b in inline if (b[2] - b[0]) >= 1.0 and (b[3] - b[1]) >= 1.0]   # a speck is a mark on the page, not an equation
    inline.sort(key=lambda b: (-round((b[1] + b[3]) / 2 / (fs * 0.9)), b[0]))
    anchors = {n: dot for n, b in enumerate(inline) for a, dot in answers if a is b}
    exact = {n for n, b in enumerate(inline) if any(b is image for image in bitmaps)}
    if figure:
        # A glyph's ink reaches a little past its box: a hair of margin keeps the edge of a label, short of any word outside
        l, b, r, t = figure
        out = [list(c[1:]) for c in chars if not in_figure(c[1:])] + inline
        room = lambda gaps: max(min([1.2, *gaps]) - 0.3, 0)  # noqa: E731
        level, column = [o for o in out if o[1] < t and o[3] > b], [o for o in out if o[0] < r and o[2] > l]
        figure = [l - room([l - o[2] for o in level if o[2] <= l + 0.01]), b - room([b - o[3] for o in column if o[3] <= b + 0.01]),
                  r + room([o[0] - r for o in level if o[0] >= r - 0.01]), t + room([o[1] - t for o in column if o[1] >= t - 0.01])]
    return _Math([tuple(b) for b in inline], tuple(figure) if figure else None, fs, anchors, exact)


def _compose_math_text(p: _Page, m: _Math) -> str:
    """The page's text with a token where each equation belongs and the words inside a graph left out."""
    raw = p.raw
    chars = _area_chars(p)
    if not chars:
        return raw
    start, stop = chars[0][0], chars[-1][0] + 1
    drop = set()
    if m.figure:
        fl, fb, fr, ft = m.figure
        drop = {c[0] for c in chars if fl - 1 <= (c[1] + c[3]) / 2 <= fr + 1 and fb - 1 <= (c[2] + c[4]) / 2 <= ft + 1}
    kept = [c for c in chars if c[0] not in drop]
    shapes = [b for _kind, b in _all_drawn(p)]
    inserts: dict[int, list[str]] = {}
    for n, (l, b, r, t) in enumerate(m.equations):
        if n in m.anchors:   # an answer picture goes straight after its letter, however tall it is
            inserts.setdefault(m.anchors[n] + 1, []).append(f" {EQ_START}{n}{EQ_END}")
            continue
        # A short glyph right beside the equation (a choice letter's period, a comma) can sit entirely below the
        # equation's vertical center when the equation is much taller than a line of text (a stacked fraction, a tall
        # numeral) - so "on this line" is an overlap with the equation's own height, not nearness to its center point.
        # (Only a hair of slack: an equation printed on its own line just above a sentence is not on the sentence's line.)
        line = [c for c in kept if c[4] >= b - 1.5 and c[2] <= t + 1.5]
        # A bar over a segment's name ("AB" with a line on top) reaches past its letters, over the end of the word before
        # or under the comma after it: which side a letter is on, and the space, are decided by the glyphs at its height.
        parts = [s for s in shapes if l - 0.5 <= s[0] and s[2] <= r + 0.5 and b - 0.5 <= s[1] and s[3] <= t + 0.5] or [[l, b, r, t]]

        def level(c):
            return [s for s in parts if s[1] < c[4] and s[3] > c[2]] or parts

        def gap(c, side: int) -> float:
            return min(s[0] - c[3] for s in level(c)) if side < 0 else min(c[1] - s[2] for s in level(c))

        before = [c for c in line if gap(c, -1) >= -1.5]
        after = [c for c in line if gap(c, 1) >= -1.5 and c not in before]

        lead = bool(before) and gap(max(before, key=lambda c: c[3]), -1) > 1.5
        trail = bool(after) and gap(min(after, key=lambda c: c[1]), 1) > 1.5
        token = (" " if lead else "") + f"{EQ_START}{n}{EQ_END}" + (" " if trail else "")
        if before:
            at = max(before, key=lambda c: c[3])[0] + 1
        elif after:
            at = min(after, key=lambda c: c[1])[0]
        else:
            below = [c for c in kept if (c[2] + c[4]) / 2 < b - 1]
            at = min((c[0] for c in below), default=stop)
            token = "\n" + token + "\n"
        inserts.setdefault(at, []).append(token)
    out = [raw[:start]]
    for i in range(start, stop):
        if i in inserts:
            out.extend(inserts[i])
        if i not in drop:
            out.append(raw[i])
    if stop in inserts:
        out.extend(inserts[stop])
    out.append(raw[stop:])
    # the text layer leaves blanks where each equation was drawn; none belongs between an equation and the punctuation after it
    return re.sub(EQ_END + r"[ \t]+(?=[.,;:?!)])", EQ_END, "".join(out))


def _crop_png(p: _Page, box: tuple[float, float, float, float], scale: float, *, transparent: bool,
              pad: float = EQ_PAD) -> tuple[bytes, tuple[float, float, float, float]] | None:
    """The picture of ``box`` (with ``pad`` points around it) and the part of the page it shows, (left, bottom, right, top).

    A transparent picture is trimmed to its ink: the white margin, see-through on the page, would show as a gap before the
    comma or question mark that follows an equation."""
    l, b, r, t = box
    width, height = p.page.get_width(), p.page.get_height()
    l, b, r, t = max(l - pad, 0), max(b - pad, 0), min(r + pad, width), min(t + pad, height)
    if r - l < 1 or t - b < 1:
        return None
    gray = p.page.render(scale=scale, crop=(l, b, width - r, height - t)).to_pil().convert("L")
    out = io.BytesIO()
    if transparent:   # black ink on a see-through background, so it also reads on a dark page
        image = Image.new("RGBA", gray.size, (0, 0, 0, 0))
        image.putalpha(ImageChops.invert(gray))
        ink = image.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
        if ink:
            sx, sy = (r - l) / gray.width, (t - b) / gray.height
            image = image.crop(ink)
            l, b, r, t = l + ink[0] * sx, t - ink[3] * sy, l + ink[2] * sx, t - ink[1] * sy
        image.save(out, format="PNG", optimize=True)
    else:
        gray.save(out, format="PNG", optimize=True)
    return out.getvalue(), (l, b, r, t)


@contextmanager
def _words_hidden(page: pdfium.PdfPage):
    """Render the page without its words. The equations are drawn shapes; the words around them are real text, which
    stays in the sentence. A crop that keeps the words would show the end of the word before, or the comma after, twice."""
    hidden = []
    for obj in page.get_objects(max_depth=8):
        if obj.type == pdfium_c.FPDF_PAGEOBJ_TEXT:
            hidden.append((obj, pdfium_c.FPDFTextObj_GetTextRenderMode(obj.raw)))
            pdfium_c.FPDFTextObj_SetTextRenderMode(obj.raw, pdfium_c.FPDF_TEXTRENDERMODE_INVISIBLE)
    try:
        yield
    finally:
        for obj, mode in hidden:
            pdfium_c.FPDFTextObj_SetTextRenderMode(obj.raw, mode)


def _equation_images(p: _Page, m: _Math) -> tuple[dict[str, bytes], list[tuple[float, float]]]:
    """The picture of each equation, and for each its height and how far it sits above the text's baseline, both in text-sized units (em)."""
    chars = _area_chars(p)
    images: dict[str, bytes] = {}
    meta: list[tuple[float, float]] = []
    with _words_hidden(p.page):
        pngs = [_crop_png(p, box, EQ_SCALE, transparent=True, pad=m.pad(n)) for n, box in enumerate(m.equations)]
    for n, crop in enumerate(pngs):
        if crop is None:
            raise ValueError("could not cut an equation out of the page")
        images[f"eq{n}"], (l, b, r, t) = crop   # the part of the page the trimmed picture shows
        cy = (b + t) / 2
        line_bottoms = sorted(c[2] for c in chars if c[2] - 3 <= cy <= c[4] + 3)
        baseline = line_bottoms[len(line_bottoms) // 2] if line_bottoms else b + 0.25 * (t - b)
        if n in m.anchors:
            baseline = p.textpage.get_charbox(m.anchors[n] - 1)[1]   # level with its answer letter
        meta.append((round(EQ_SHOW * (t - b) / m.fs, 3), round(EQ_SHOW * (b - baseline) / m.fs, 3)))
    return images, meta


def _with_equation_images(text: str, qid: str, meta: list[tuple[float, float]]) -> str:
    """Tokens become markdown pictures; the size and height ride along in the address so the page can match them to the words."""
    def one(m: re.Match) -> str:
        h, v = meta[int(m.group(1))]
        return f"![equation](/api/bank/image/{qid}/eq{m.group(1)}?h={h}&v={v})"
    return _EQ_TOKEN.sub(one, text)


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
    """(top_y, bottom_y) in PDF space of the text and drawings on the page; the whole page when it has no text (picture-only).

    A graph can sit above the first words of a page (an answer choice printed as a graph with its letter under it), and the
    last words in reading order need not be the lowest (a graph's axis labels come after the letter printed under it)."""
    boxes = [box for row in _line_tops(p).values() for box in row]
    if not boxes:
        return p.page.get_height(), 0.0
    top, bottom = max(b[3] for b in boxes) + 2, max(min(b[1] for b in boxes) - 6, 0)
    shapes = [b for _kind, b in _page_shapes(p)]
    if shapes:
        top, bottom = max(top, max(b[3] for b in shapes) + 2), max(min(bottom, min(b[1] for b in shapes) - 2), 0)
    return top, bottom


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


def _aligned_raw(tp) -> str:
    """The page text, one string character per pdf character, so a position in the string is the same position in the page.

    On some pages the plain text comes back a few characters shorter than the page's own character count (hidden marks are dropped),
    which would slide every later character box off its letter. Those pages are read one character at a time instead.
    """
    raw = tp.get_text_range()
    total = tp.count_chars()
    if len(raw) == total:
        return raw
    out = []
    for i in range(total):
        c = tp.get_text_range(i, 1)
        out.append(c[:1] if c else " ")
    return "".join(out)


def _page_shapes(p: _Page):
    """Every picture and path on the page as (kind, (left, bottom, right, top)) in page units.

    Some pages wrap their content in drawing groups that have their own scale (a tenth, for example), so shapes inside report
    bounds in the group's units. Each shape's box is carried out through every group around it.
    """
    wanted = (pdfium_c.FPDF_PAGEOBJ_IMAGE, pdfium_c.FPDF_PAGEOBJ_PATH)
    groups: list = []   # the matrices of the groups around the object being looked at, outermost first
    for obj in p.page.get_objects(max_depth=8):
        del groups[obj.level:]
        if obj.type == pdfium_c.FPDF_PAGEOBJ_FORM:
            groups.append(obj.get_matrix())
            continue
        if obj.type not in wanted:
            continue
        l, b, r, t = obj.get_bounds()
        for m in reversed(groups):
            xs = [m.a * x + m.c * y + m.e for x, y in ((l, b), (r, b), (l, t), (r, t))]
            ys = [m.b * x + m.d * y + m.f for x, y in ((l, b), (r, b), (l, t), (r, t))]
            l, r, b, t = min(xs), max(xs), min(ys), max(ys)
        yield ("image" if obj.type == pdfium_c.FPDF_PAGEOBJ_IMAGE else "path"), (l, b, r, t)


def _drawn_objects(p: _Page) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Pictures and chart/table strokes in the question area. Underline strokes and the little dots in front of notes are not figures."""
    y_hi, y_lo = _question_area(p)
    found = []
    for kind, (left, bottom, right, top) in _page_shapes(p):
        if not (top <= y_hi + 1 and bottom >= y_lo - 1):
            continue
        if kind == "image":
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
    skipped: dict[str, str] = field(default_factory=dict)   # question id -> why it was left out (unusable, or a copy of another)
    copies: dict[str, str] = field(default_factory=dict)    # question id left out -> the question it is a copy of


# where the question ends: "Correct Answer:" can be the first line of a page, with no line break before it
_ANSWER_LINE = r"(?:^|\n)(Correct Answer:|Rationale)\n?"
_MATH_ERROR = re.compile(r"Math (?:output|Processing) error", re.I)
_EQ_LINK = re.compile(r"!\[equation\]\(/api/bank/image/[^/]+/(eq\d+)\?[^)]*\)")


def _fingerprints(q: BankQuestion, images: dict[str, bytes]) -> list[str]:
    """What makes a question the same question: the same printed picture, or the same words, equations, graph and answer."""
    sha = lambda data: hashlib.sha1(data or b"").hexdigest()  # noqa: E731
    out = [f"picture:{sha(images['question'])}"] if images.get("question") else []
    text = " ".join([q.passage_latex or "", q.stem_latex or "", *(c.text_latex for c in q.choices or [])])
    if text.strip():
        text = _EQ_LINK.sub(lambda m: sha(images.get(m.group(1))), " ".join(text.casefold().split()))
        figure = sha(images.get("figure"))
        out.append("text:" + sha(f"{text}|{figure}|{q.key}".encode()))
    return out


def _known_fingerprints(store: BankStore) -> dict[str, str]:
    """Fingerprint -> question id for the College Board questions already in the bank."""
    from supertutor.db import connect

    known: dict[str, str] = {}
    with connect(store._path) as conn:
        images: dict[str, dict[str, bytes]] = {}
        for qid, kind, png in conn.execute("SELECT question_id, kind, png FROM bank_images WHERE kind != 'rationale' AND question_id LIKE 'cb-%'"):
            images.setdefault(qid, {})[kind] = bytes(png)
        for qid, payload in conn.execute("SELECT id, payload_json FROM bank_questions WHERE source LIKE 'collegeboard:%' ORDER BY rowid"):
            for fp in _fingerprints(BankQuestion.model_validate_json(payload), images.get(qid, {})):
                known.setdefault(fp, qid)
    return known


def _build(fields: Fields, pages: list[_Page], source: str, band: tuple[float, float] | None = None, math: "_Math | None" = None) -> tuple[BankQuestion, dict[str, bytes]]:
    skill_id = resolve_skill_id(fields.domain, fields.skill)
    if not skill_id:
        raise ValueError(f"unrecognised skill {fields.skill!r}")
    letter = re.fullmatch(r"[A-D]", fields.correct.strip().upper())
    kind = "mcq" if letter else "grid_in"
    images: dict[str, bytes] = {}
    # A reading question with a graph or table keeps the words as text (so they can be highlighted and all share one size) and only the graph as a picture.
    if math is not None:
        image_mode = False   # a math question whose equations could be cut out one by one: real words, equations as small inline pictures
    else:
        image_mode = fields.section == "math" or (band is None and _has_figure(pages[0]))
    qid = f"cb-{fields.record_id}"
    eq_meta: list[tuple[float, float]] = []
    if math is not None:
        eq_images, eq_meta = _equation_images(pages[0], math)
        images.update(eq_images)
    stem, passage, choices = "", None, None
    if image_mode:
        data = _stack(_pieces(pages, r"\n(Question)\r?\n", _ANSWER_LINE))
        if not data:
            raise ValueError("could not cut the question out of the page")
        images["question"] = data
        if kind == "mcq":
            choices = [Choice(label=c, text_latex="") for c in "ABCD"]
    else:
        raw = pages[0].raw.replace("￾", "-")   # as parse_fields reads it; same length, so positions still match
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
        def show(text: str) -> str:
            return _with_equation_images(_underlined(_md(text)), qid, eq_meta)

        passage = show(passage_text) if passage_text else None
        stem = show(stem_text)
        if kind == "mcq":
            if sorted(fields.choices) != list("ABCD"):
                raise ValueError("expected four answer choices")
            choices = [Choice(label=c, text_latex=show(fields.choices[c]).replace("\n", "  \n")) for c in "ABCD"]   # markdown hard break: stacked system rows
            if not all(c.text_latex.strip() for c in choices):
                raise ValueError("an answer choice came out empty")   # the whole question is kept as a picture instead
    if band is not None and not image_mode:
        figure = _render(pages[0], band[1], band[0])
        if figure is None:
            raise ValueError("could not cut the graph out of the page")
        images["figure"] = _stack([figure]) or b""
    if math is not None:
        if math.figure:
            fig = _crop_png(pages[0], math.figure, 2.6, transparent=False, pad=0.0)   # tight, so no neighbouring words creep into the picture
            if fig is None:
                raise ValueError("could not cut the graph out of the page")
            images["figure"] = fig[0]
        # the whole question as it is printed, kept for the tutor (which reads pictures) and as the fallback
        whole = _stack(_pieces(pages, r"\n(Question)\r?\n", _ANSWER_LINE))
        if whole:
            images["question"] = whole
    rationale_text, rationale_img = None, False
    if image_mode or math is not None:
        data = _stack(_pieces(pages, r"(?:^|\n)(Rationale)\r?\n", None))
        if data:
            images["rationale"], rationale_img = data, True
    else:
        rationale_text = _md(" ".join(fields.rationale.split())) or None
    question = BankQuestion(
        id=qid, skill_id=skill_id, kind=kind, difficulty=fields.difficulty,
        stem_latex=stem, passage_latex=passage, choices=choices, key=fields.correct.strip().upper() if letter
        else fields.correct.strip(), source=source, rationale_text=rationale_text,
        question_image="question" in images and math is None, rationale_image=rationale_img, figure_image="figure" in images,
        equation_images=len(eq_meta),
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
        known = _known_fingerprints(store)   # a later copy of a question already in the bank is left out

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
                math = None
                if re.search(r"SAT\s+Math", first.raw[:400]) and re.search(r"\n(?:Correct Answer:|Rationale)", first.raw):
                    try:
                        math = _math_layout(first)
                    except Exception:  # noqa: BLE001 - an odd page keeps the picture of the whole question
                        math = None
                try:
                    if math is not None:
                        marked = [_compose_math_text(first, math)] + [p.raw for p in record[1:]]
                    else:
                        marked = [_mark_underlines(p, band if p is first else None) for p in record]
                    fields = parse_fields("\n".join(marked))
                    question, images = _build(fields, record, source, band, math)
                except Exception:  # noqa: BLE001 - if the words cannot be separated from the pictures, keep the whole page as a picture
                    if band is None and math is None:
                        raise
                    fields = parse_fields("\n".join(_mark_underlines(p) for p in record))
                    question, images = _build(fields, record, source)
                shown = re.search(r"\nQuestion\r?\n(.*?)\n(?:Correct Answer:|Rationale)", "\n".join(p.raw for p in record), re.S)
                if shown and _MATH_ERROR.search(shown.group(1)):
                    result.skipped[question.id] = "the PDF printed a math error instead of part of the question"
                    raise ValueError("skipped: " + result.skipped[question.id])
                prints = _fingerprints(question, images)
                twin = next((known[fp] for fp in prints if known.get(fp, question.id) != question.id), None)
                if twin:
                    result.skipped[question.id], result.copies[question.id] = f"the same question as {twin}", twin
                    raise ValueError("skipped: " + result.skipped[question.id])
                for fp in prints:
                    known.setdefault(fp, question.id)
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
            raw = _aligned_raw(tp)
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
