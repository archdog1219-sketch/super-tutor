"""Cut an imported question image into the question and its four answer rows.

College Board exports are imported as one picture: the question, the word "Answer", then ``A.`` to ``D.`` lines.
Showing that picture next to a row of A-D buttons made the answers un-clickable and doubled them on screen.
This finds the pieces from the pixels alone (no model, no re-import):

* the bold word "Answer" is matched against a small template, which marks where the choices begin;
* each choice starts on a line whose ink begins at the left margin, and wrapped lines are indented, so lines
  are grouped into choices by that indent;
* anything after choice D (the printed ``Correct Answer:`` line, the first words of the rationale) is dropped,
  which also stops the picture from giving the answer away.

``find_split`` returns None for anything that does not look like four text choices (grid-in questions, choices
that are pictures); the caller then falls back to the whole image.
"""

from __future__ import annotations

from dataclasses import dataclass
import io
from pathlib import Path

from PIL import Image

PARTS = ("stem", "A", "B", "C", "D")
_INK = 170  # darker than this is ink
_LINE_GAP = 3  # blank rows that end a line
_MARGIN_MAX_X = 26  # a choice's marker starts at the left margin; wrapped lines are indented past this
_PAD = 6
_MAX_LABEL_DIFF = 45  # mean grey-level difference from the template, out of 255
_TEMPLATE = Image.open(Path(__file__).parent / "assets" / "answer_label.png").convert("L")


@dataclass(frozen=True)
class SplitBoxes:
    stem: tuple[int, int]
    choices: tuple[tuple[int, int], ...]  # four (top, bottom) pairs, bottom exclusive
    text_x: int  # where the choice text starts, after the printed "A."


def _ink_profile(img: Image.Image, axis: str) -> list[bool]:
    binary = img.point(lambda v: 0 if v < _INK else 255)
    squeezed = binary.resize((1, binary.height) if axis == "y" else (binary.width, 1), Image.BOX)
    return [v < 255 for v in squeezed.get_flattened_data()]


def _lines(img: Image.Image) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    start = last = None
    blank = 0
    for y, has_ink in enumerate(_ink_profile(img, "y")):
        if has_ink:
            if start is None:
                start = y
            last, blank = y, 0
        elif start is not None:
            blank += 1
            if blank >= _LINE_GAP:
                out.append((start, last))
                start = None
    if start is not None:
        out.append((start, last))
    return out


def _x_extent(img: Image.Image, top: int, bottom: int) -> tuple[int, int] | None:
    cols = [x for x, v in enumerate(_ink_profile(img.crop((0, top, img.width, bottom + 1)), "x")) if v]
    return (cols[0], cols[-1]) if cols else None


def _is_answer_label(img: Image.Image, top: int, bottom: int, extent: tuple[int, int]) -> bool:
    w, h = extent[1] - extent[0] + 1, bottom - top + 1
    if abs(w - _TEMPLATE.width) > 3 or abs(h - _TEMPLATE.height) > 3:
        return False
    box = img.crop((extent[0], top, extent[1] + 1, bottom + 1)).resize(_TEMPLATE.size)
    diff = sum(abs(a - b) for a, b in zip(box.get_flattened_data(), _TEMPLATE.get_flattened_data()))
    return diff / (_TEMPLATE.width * _TEMPLATE.height) < _MAX_LABEL_DIFF


def _text_start(img: Image.Image, top: int, bottom: int, x0: int) -> int | None:
    """Column where the text begins after the printed marker ("A." then a gap)."""
    cols = _ink_profile(img.crop((0, top, img.width, bottom + 1)), "x")
    x, seen = x0, False
    while x < len(cols):
        if cols[x]:
            seen = True
        elif seen and not any(cols[x : x + 4]):
            nxt = next((i for i in range(x, len(cols)) if cols[i]), None)
            return nxt
        x += 1
    return None


def find_split(img: Image.Image) -> SplitBoxes | None:
    img = img.convert("L")
    lines = [(t, b, _x_extent(img, t, b)) for t, b in _lines(img)]
    lines = [(t, b, e) for t, b, e in lines if e]
    label = None
    for i in range(len(lines) - 1, -1, -1):
        t, b, e = lines[i]
        if e[0] <= _MARGIN_MAX_X and _is_answer_label(img, t, b, e):
            markers = [j for j in range(i + 1, len(lines)) if lines[j][2][0] <= _MARGIN_MAX_X]
            if len(markers) >= 4:
                label = (i, markers)
                break
    if label is None:
        return None
    i, markers = label
    if i == 0:
        return None  # nothing above the label: no question
    starts = markers[:4]
    after = markers[4] if len(markers) > 4 else None

    def gap_mid(upper: int, lower: int) -> int:
        """Middle of the widest blank gap between lines `upper` and `lower` (by index)."""
        best = (-1, lines[upper][1] + 1)
        for k in range(upper, lower):
            gap = lines[k + 1][0] - lines[k][1]
            if gap > best[0]:
                best = (gap, (lines[k][1] + lines[k + 1][0]) // 2)
        return best[1]

    bounds: list[tuple[int, int]] = []
    for n, m in enumerate(starts):
        top = lines[m][0] if n == 0 else gap_mid(starts[n - 1], m)
        if n + 1 < 4:
            bottom = gap_mid(m, starts[n + 1])
        elif after is not None:
            bottom = gap_mid(m, after)
        else:
            bottom = lines[-1][1] + 1
        bounds.append((top, bottom))
    # the widest-gap rule can attach a trailing line (the printed "Correct Answer:") to D; trim it
    if after is not None:
        d_top, _ = bounds[3]
        bounds[3] = (d_top, lines[after - 1][1] + 1)

    if any(not 8 <= b - t <= 260 for t, b in bounds):
        return None
    xs = [_text_start(img, lines[m][0], lines[m][1], lines[m][2][0]) for m in starts]
    text_x = min((x for x in xs if x is not None and x <= 45), default=_MARGIN_MAX_X + 10)
    stem_bottom = gap_mid(i - 1, i)
    return SplitBoxes(stem=(0, stem_bottom), choices=tuple(bounds), text_x=text_x)


def _trim(part: Image.Image) -> Image.Image:
    """Tight vertical crop with a little padding, so no blank band is left above or below."""
    inverted = part.point(lambda v: 255 - v if v < _INK else 0)
    bbox = inverted.getbbox()
    if not bbox:
        return part
    top, bottom = max(bbox[1] - _PAD, 0), min(bbox[3] + _PAD, part.height)
    return part.crop((0, top, part.width, bottom))


def crop_part(png: bytes, part: str) -> bytes | None:
    """PNG bytes of "stem" or choice "A".."D", or None when the image cannot be split."""
    if part not in PARTS:
        return None
    img = _open(png)
    boxes = find_split(img) if img else None
    if img is None or boxes is None:
        return None
    if part == "stem":
        piece = _trim(img.crop((0, boxes.stem[0], img.width, boxes.stem[1])))
    else:
        top, bottom = boxes.choices["ABCD".index(part)]
        piece = _trim(img.crop((max(boxes.text_x - 4, 0), top, img.width, bottom)))
    out = io.BytesIO()
    piece.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _open(png: bytes) -> Image.Image | None:
    try:
        return Image.open(io.BytesIO(png)).convert("L")
    except (OSError, ValueError):
        return None


def can_split(png: bytes) -> bool:
    img = _open(png)
    return img is not None and find_split(img) is not None


def tidy_picture(png: bytes) -> bytes:
    """The whole picture, minus the clipped first pixels of the next printed section and any blank band below.

    The page crop used at import time sometimes catches the top edge of the following heading; this removes a
    trailing line that touches the bottom edge, then trims blank space. Anything unreadable is returned as is.
    """
    img = _open(png)
    if img is None:
        return png
    lines = _lines(img)
    if len(lines) > 1 and lines[-1][1] >= img.height - 2 and lines[-1][1] - lines[-1][0] < 12:
        img = img.crop((0, 0, img.width, lines[-2][1] + 1))
    out = io.BytesIO()
    _trim(img).save(out, format="PNG", optimize=True)
    return out.getvalue()
