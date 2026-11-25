"""Splitting an imported question picture into the question and four answer rows. Synthetic pictures only."""

from __future__ import annotations

import io

from PIL import Image, ImageDraw
import pytest

from supertutor import splitimg
from supertutor.splitimg import _TEMPLATE, crop_part, find_split

W = 960


def picture(choice_lines=(1, 1, 1, 1), *, trailer=None, with_label=True, stem_h=40):
    """A page like a College Board export: stem text, 'Answer', then A-D (wrapped lines indented)."""
    img = Image.new("L", (W, 600), 255)
    d = ImageDraw.Draw(img)
    d.rectangle((19, 5, 900, 5 + stem_h), fill=0)                     # the question
    y = 5 + stem_h + 24
    if with_label:
        img.paste(_TEMPLATE, (19, y))
    y += 30
    rows = {}
    for letter, n in zip("ABCD", choice_lines):
        top = y
        d.rectangle((19, y, 33, y + 12), fill=0)                       # "A."
        d.rectangle((37, y, 300, y + 12), fill=0)                      # text
        for _ in range(n - 1):
            y += 24
            d.rectangle((37, y, 400, y + 12), fill=0)                  # wrapped line, indented
        rows[letter] = (top, y + 13)
        y += 37
    if trailer:
        d.rectangle((19, y, 140, y + 12), fill=0)                      # "Correct Answer: C"
        rows["trailer"] = (y, y + 13)
    return img, rows


def png(img):
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def test_finds_the_question_and_the_four_choices():
    img, rows = picture()
    boxes = find_split(img)
    assert boxes is not None
    assert boxes.stem[1] <= rows["A"][0] - 20 and boxes.stem[0] == 0
    for (top, bottom), letter in zip(boxes.choices, "ABCD"):
        assert top <= rows[letter][0] and bottom >= rows[letter][1]
    assert boxes.choices[0][1] <= boxes.choices[1][0] + 1 and boxes.text_x in (36, 37)


def test_a_wrapped_choice_stays_in_one_piece():
    img, rows = picture((2, 1, 3, 1))
    boxes = find_split(img)
    assert boxes is not None
    assert boxes.choices[0][1] >= rows["A"][1] and boxes.choices[2][1] >= rows["C"][1]
    assert boxes.choices[1][1] <= rows["C"][0]


def test_the_printed_correct_answer_line_is_not_part_of_choice_d():
    img, rows = picture(trailer=True)
    boxes = find_split(img)
    assert boxes is not None
    assert boxes.choices[3][1] <= rows["trailer"][0]
    piece = Image.open(io.BytesIO(crop_part(png(img), "D")))
    assert piece.height < 40


def test_parts_are_tight_with_no_blank_band():
    img, _ = picture()
    for part in splitimg.PARTS:
        piece = Image.open(io.BytesIO(crop_part(png(img), part))).convert("L")
        assert piece.height <= 40 + 2 * 6 + 2
        rows = [y for y in range(piece.height) if min(piece.crop((0, y, piece.width, y + 1)).getdata()) < 170]
        assert rows[0] <= 6 and piece.height - rows[-1] <= 8


def test_choice_pieces_leave_out_the_printed_letter():
    img, _ = picture()
    piece = Image.open(io.BytesIO(crop_part(png(img), "A"))).convert("L")
    assert piece.width <= W - 30  # the 14px "A." marker and its gap were cut off


def test_no_answer_label_means_no_split():
    img, _ = picture(with_label=False)
    assert find_split(img) is None and crop_part(png(img), "stem") is None


def test_fewer_than_four_choices_means_no_split():
    img = Image.new("L", (W, 200), 255)
    d = ImageDraw.Draw(img)
    d.rectangle((19, 5, 900, 40), fill=0)
    img.paste(_TEMPLATE, (19, 70))
    for i in range(3):
        d.rectangle((19, 100 + 37 * i, 33, 112 + 37 * i), fill=0)
        d.rectangle((37, 100 + 37 * i, 200, 112 + 37 * i), fill=0)
    assert find_split(img) is None


def test_a_grid_in_picture_without_choices_is_left_alone():
    img = Image.new("L", (W, 100), 255)
    ImageDraw.Draw(img).rectangle((19, 5, 900, 60), fill=0)
    assert find_split(img) is None


def test_unknown_part_name_is_refused():
    img, _ = picture()
    assert crop_part(png(img), "E") is None


@pytest.mark.parametrize("part", splitimg.PARTS)
def test_every_part_is_a_valid_png(part):
    img, _ = picture()
    assert Image.open(io.BytesIO(crop_part(png(img), part))).format == "PNG"


def test_tidy_picture_drops_the_clipped_sliver_and_blank_band_at_the_bottom():
    img = Image.new("L", (W, 300), 255)
    d = ImageDraw.Draw(img)
    d.rectangle((19, 5, 900, 40), fill=0)       # the question
    d.rectangle((19, 62, 400, 80), fill=0)      # a second paragraph
    d.rectangle((19, 296, 80, 299), fill=0)     # first pixels of the next section, cut off by the page crop
    out = Image.open(io.BytesIO(splitimg.tidy_picture(png(img)))).convert("L")
    assert out.height <= 80 + _PAD_ALLOWANCE and out.height >= 78
    assert min(out.crop((0, out.height - 6, W, out.height)).getdata()) < 170 or out.height <= 90


def test_tidy_picture_leaves_a_clean_picture_alone_apart_from_padding():
    img, _ = picture(trailer=None)
    out = Image.open(io.BytesIO(splitimg.tidy_picture(png(img)))).convert("L")
    assert out.height <= img.height and out.width == W


def test_tidy_picture_survives_junk_bytes():
    assert splitimg.tidy_picture(b"not an image") == b"not an image"


_PAD_ALLOWANCE = 12
