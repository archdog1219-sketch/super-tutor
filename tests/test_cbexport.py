import io

import pytest

from supertutor.bank import BankStore
from supertutor.cbexport import import_cb_export, is_cb_export, parse_fields, split_passage
from supertutor.pack import SAT_PACK
from tests.pdfutil import make_pdf

RW = (
    "Question ID: a1b2c3d4\nAssessment Test Domain Skill Difficulty\n"
    "SAT Reading and Writing Information and Ideas Inferences Hard\nQuestion\n"
    "A long passage that wraps across\nseveral lines of text.\n______\nWhich choice most logically completes the text?\n"
    "Answer\nA. first choice\nwhich wraps\nB. second choice\nC. third choice\nD. fourth choice\n"
    "Correct Answer: B\nRationale\nChoice B is the best answer because it fits.\n"
)
MATH_GRID = (
    "Question ID: b2c3d4e5\nAssessment Test Domain Skill Difficulty\n"
    "SAT Math Algebra Linear equations in one\nvariable\nHard\nQuestion\nIn the given equation, what is the value?\n"
    "Correct Answer: 417\nRationale\nThe correct answer is 417.\n"
)
NO_ANSWER_LINE = (
    "Question ID: c3d4e5f6\nAssessment Test Domain Skill Difficulty\nSAT Math Algebra Linear functions Medium\nQuestion\n"
    "What is the width?\nRationale\nThe correct answer is 3.8. According to the model, it is so.\n"
)
CHOICE_NO_LINE = (
    "Question ID: 11112222\nAssessment Test Domain Skill Difficulty\nSAT Math Geometry and Trigonometry Circles Easy\n"
    "Question\nWhich is it?\nAnswer\nA.\nB.\nC.\nD.\nRationale\nChoice C is the best answer because of reasons.\n"
)


def test_reading_question_fields_are_read_from_the_page():
    f = parse_fields(RW)
    assert (f.record_id, f.section, f.domain, f.skill, f.difficulty) == (
        "a1b2c3d4", "rw", "Information and Ideas", "Inferences", "hard")
    assert f.correct == "B" and f.choices["A"] == "first choice which wraps" and set(f.choices) == set("ABCD")
    assert f.rationale.startswith("Choice B is the best answer")


def test_stacked_system_rows_in_a_choice_keep_their_line_break_but_prose_still_joins():
    page = RW.split("Answer\n")[0] + (
        "Answer\nA. 2x + 3y = 5\n4x - y = 1\nB. \ue0020\ue003\n\ue0021\ue003\n"
        "C. the number of x values that\nare below 3 when y = 2\nD. fourth\n") + "Correct Answer: B\nRationale\nWhy.\n"
    c = parse_fields(page).choices
    assert c["A"] == "2x + 3y = 5\n4x - y = 1"
    assert c["B"] == "\ue0020\ue003\n\ue0021\ue003"
    assert c["C"] == "the number of x values that are below 3 when y = 2"


def test_math_header_that_wraps_over_lines_is_joined():
    f = parse_fields(MATH_GRID)
    assert (f.section, f.domain, f.skill, f.correct) == ("math", "Algebra", "Linear equations in one variable", "417")


def test_answer_is_taken_from_the_rationale_when_the_page_has_no_answer_line():
    assert parse_fields(NO_ANSWER_LINE).correct == "3.8"
    assert parse_fields(CHOICE_NO_LINE).correct == "C"


def test_an_answer_that_lives_only_in_a_picture_is_a_clear_error():
    page = NO_ANSWER_LINE.replace("The correct answer is 3.8.", "The correct answer is . ")
    with pytest.raises(ValueError, match="only inside an image"):
        parse_fields(page)


def test_a_page_that_is_not_a_question_is_rejected():
    with pytest.raises(ValueError):
        parse_fields("Just some page text")


def test_passage_is_the_text_before_the_last_paragraph():
    body = "line one\nline two\n______\nWhich choice is best?"
    passage, stem = split_passage(body, [100, 85.7, 71.4, 45.2])  # the last gap is a paragraph break
    assert passage == "line one line two ______" and stem == "Which choice is best?"
    assert split_passage("only one\nparagraph", [10, -4.3]) == (None, "only one paragraph")


def test_detects_a_college_board_export(tmp_path):
    assert is_cb_export(make_pdf(tmp_path / "cb.pdf", ["Question ID: abc Assessment Test Domain Skill Difficulty"]))
    assert not is_cb_export(make_pdf(tmp_path / "other.pdf", ["Some other book"]))
    assert not is_cb_export(tmp_path / "missing.pdf")


def test_importing_a_pdf_adds_questions_without_a_model(tmp_path):
    store = BankStore(tmp_path / "sat.db", SAT_PACK)
    pdf = make_pdf(tmp_path / "cb.pdf", ["Question ID: 0a0a0a0a Assessment Test Domain Skill Difficulty SAT Math"])
    result = import_cb_export(pdf, store, progress=lambda *a: None)
    # a malformed page is reported, never fatal
    assert result.added == 0 and result.records == 1 and "page 1" in result.problems[0]


def test_a_picture_only_continuation_page_does_not_break_the_import(tmp_path):
    """A record's second page can hold only an equation (no text); it must be cut, not crash."""
    import pypdfium2 as pdfium

    from supertutor.cbexport import _content_bounds, _Page

    pdf = make_pdf(tmp_path / "blank.pdf", [""])
    doc = pdfium.PdfDocument(str(pdf))
    page = doc[0]
    tp = page.get_textpage()
    top, bottom = _content_bounds(_Page(0, page, tp, tp.get_text_range()))
    assert (top, bottom) == (page.get_height(), 0.0)


# ---- underlined text ---------------------------------------------------------------------------------------------

def _pdf_with_text_and_optional_line(path, line=None):
    stream = "BT /F1 12 Tf 72 700 Td (The author wrote that cats nap. Read the underlined claim here.) Tj ET"
    if line:
        left, bottom, right = line
        stream += f" {left:.2f} {bottom:.2f} {right - left:.2f} 0.7 re f"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))
    return path


def test_a_line_drawn_under_words_marks_exactly_those_words_as_underlined(tmp_path):
    import pypdfium2 as pdfium

    from supertutor.cbexport import _Page, _mark_underlines, _underlined

    plain = pdfium.PdfDocument(str(_pdf_with_text_and_optional_line(tmp_path / "a.pdf")))
    tp = plain[0].get_textpage()
    raw = tp.get_text_range()
    at = raw.index("underlined claim")
    left, bottom = tp.get_charbox(at)[0], tp.get_charbox(at)[1]
    right = tp.get_charbox(at + len("underlined claim") - 1)[2]
    lined = pdfium.PdfDocument(str(_pdf_with_text_and_optional_line(tmp_path / "b.pdf", (left, bottom - 1.5, right))))
    page = lined[0]
    marked = _underlined(_mark_underlines(_Page(0, page, page.get_textpage(), page.get_textpage().get_text_range())))
    assert marked == "The author wrote that cats nap. Read the <u>underlined claim</u> here."
    nothing = plain[0]
    assert _underlined(_mark_underlines(_Page(0, nothing, nothing.get_textpage(), nothing.get_textpage().get_text_range()))) == raw


# ---- a graph beside real text ------------------------------------------------------------------------------------

def _cb_page_with_graph(path, with_graph=True):
    rows = [  # (y, x, text)
        (760, 36, "Question ID: abc12345"), (740, 36, "Assessment Test Domain Skill Difficulty"),
        (725, 36, "SAT Reading and Writing Information and Ideas Command of Evidence Easy"),
        (700, 36, "Question"),
        (672, 215, "Lake areas in square miles"),
        (480, 36, "A student compares two nations. The area of Fenwick Lake is 148.7 square miles."),
        (462, 36, "Which choice most effectively uses data from the table?"),
        (430, 36, "Answer"), (414, 36, "A. 47.3 square miles."), (398, 36, "B. 27.9 square miles."),
        (382, 36, "C. 77.1 square miles."), (366, 36, "D. 595.7 square miles."),
        (340, 36, "Correct Answer: B"), (320, 36, "Rationale"), (304, 36, "Choice B is the correct answer because 27.9 is the area of Orrin Lake."),
    ]
    text = " ".join(f"BT /F1 11 Tf 1 0 0 1 {x} {y} Tm ({t}) Tj ET" for y, x, t in rows)
    graph = ""
    if with_graph:   # a table: nine ruled boxes
        for r in range(3):
            for c in range(3):
                graph += f" {150 + c * 100} {560 + r * 30} 100 30 re S"
    stream = text + graph
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))
    return path


def test_a_reading_question_with_a_graph_keeps_real_text_and_only_the_graph_as_a_picture(tmp_path):
    from supertutor.bank import BankStore
    from supertutor.cbexport import import_cb_export
    from supertutor.pack import SAT_PACK

    store = BankStore(tmp_path / "b.db", SAT_PACK)
    result = import_cb_export(_cb_page_with_graph(tmp_path / "g.pdf"), store)
    assert result.problems == [] and len(result.questions) == 1
    q = result.questions[0]
    assert q.figure_image is True and q.question_image is False
    text = (q.passage_latex or "") + " " + q.stem_latex   # the page has no paragraph gap, so the display splits the instruction off later
    assert "Fenwick Lake is 148.7" in text and text.rstrip().endswith("uses data from the table?")
    assert [c.text_latex for c in q.choices] == ["47.3 square miles.", "27.9 square miles.", "77.1 square miles.", "595.7 square miles."]
    figure = store.get_image(q.id, "figure")
    assert figure and figure[:4] == b"\x89PNG" and store.get_image(q.id, "question") is None
    assert "Lake areas" not in text   # the graph's own title is part of the picture, not the text


def test_without_a_graph_it_stays_a_plain_text_question(tmp_path):
    from supertutor.bank import BankStore
    from supertutor.cbexport import import_cb_export
    from supertutor.pack import SAT_PACK

    store = BankStore(tmp_path / "b.db", SAT_PACK)
    q = import_cb_export(_cb_page_with_graph(tmp_path / "n.pdf", with_graph=False), store).questions[0]
    assert q.figure_image is False and q.question_image is False and "Lake areas" in ((q.passage_latex or "") + q.stem_latex)


# ---- math: real words, equations as small inline pictures --------------------------------------------------------

def _math_pdf(path, boxes=None):
    rows = [
        (760, 36, "Question ID: aa11bb22"), (740, 36, "Assessment Test Domain Skill Difficulty"),
        (725, 36, "SAT Math Algebra Linear equations in one variable Easy"), (700, 36, "Question"),
        # the sentence has wide gaps where the three equations are drawn
        (672, 36, "In the given equation,"), (672, 196, "and"), (672, 246, "are constants. What is the value of"), (672, 470, "?"),
        (640, 36, "Answer"), (624, 36, "A."), (600, 36, "B."), (576, 36, "C."), (552, 36, "D."),
        (520, 36, "Correct Answer: B"), (500, 36, "Rationale"), (484, 36, "Choice B is correct because the equation has many solutions."),
    ]
    stream = " ".join(f"BT /F1 11 Tf 1 0 0 1 {x} {y} Tm ({t}) Tj ET" for y, x, t in rows)
    for l, b, w, h in boxes or []:
        stream += f" {l:.2f} {b:.2f} {w:.2f} {h:.2f} re f"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))
    return path


def test_a_math_question_keeps_its_words_as_text_and_each_equation_as_a_small_picture_in_place(tmp_path):
    from supertutor.bank import BankStore
    from supertutor.cbexport import import_cb_export
    from supertutor.pack import SAT_PACK

    # the three gaps in the sentence, one equation each
    boxes = [(160, 670, 14, 11), (222, 670, 14, 11), (440, 670, 14, 11)]
    # one equation is the answer to each choice
    for y in (624, 600, 576, 552):
        boxes.append((60, y - 2, 40, 12))
    store = BankStore(tmp_path / "b.db", SAT_PACK)
    result = import_cb_export(_math_pdf(tmp_path / "m.pdf", boxes), store)
    assert result.problems == [] and len(result.questions) == 1
    q = result.questions[0]
    assert q.equation_images == 7 and q.question_image is False
    text = q.stem_latex + " " + (q.passage_latex or "")
    assert "In the given equation," in text and "are constants. What is the value of" in text and text.rstrip().rstrip("?").rstrip().endswith(")")
    assert text.count("![equation](/api/bank/image/cb-aa11bb22/eq") == 3
    assert [c.text_latex.count("![equation]") for c in q.choices] == [1, 1, 1, 1] and q.key == "B"
    for n in range(7):
        png = store.get_image(q.id, f"eq{n}")
        assert png and png[:4] == b"\x89PNG"
    assert store.get_image(q.id, "question")      # the whole question is kept for the tutor, which reads pictures


def test_page_text_is_read_one_character_at_a_time_when_the_plain_text_comes_back_short():
    from supertutor.cbexport import _aligned_raw

    class Page:
        chars = list("A. 15\r\nB.")

        def get_text_range(self, index=0, count=-1):
            if index == 0 and count == -1:
                return "A. 15\r\nB."[:-1]          # one character short, as on pages with hidden marks
            return "".join(self.chars[index:index + count])

        def count_chars(self):
            return len(self.chars)

    assert _aligned_raw(Page()) == "A. 15\r\nB."


def _triangle_pdf(path):
    """A geometry figure with no ruled lines (one solid-filled shape, like a real triangle outline) and its side
    label "x" sitting just below it, a few points past the tight touching gap but still clearly part of the figure."""
    rows = [
        (760, 36, "Question ID: dd44ee55"), (740, 36, "Assessment Test Domain Skill Difficulty"),
        (725, 36, "SAT Math Geometry and Trigonometry Right triangles and trigonometry Medium"), (700, 36, "Question"),
        (560, 36, "In the triangle shown, what is the value of"), (560, 300, "?"),
        (530, 36, "Answer"), (514, 36, "A."), (490, 36, "B."), (466, 36, "C."), (442, 36, "D."),
        (410, 36, "Correct Answer: A"), (390, 36, "Rationale"), (374, 36, "Choice A is correct."),
    ]
    stream = " ".join(f"BT /F1 11 Tf 1 0 0 1 {x} {y} Tm ({t}) Tj ET" for y, x, t in rows)
    stream += " 150.00 610.00 100.00 70.00 re f"   # the triangle itself: one solid shape, no thin ruled edges
    stream += " 190.00 598.00 10.00 8.00 re f"     # "x", printed just under the triangle, outside the tight touching gap
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))
    return path


def test_a_figure_with_no_ruled_lines_still_keeps_a_side_label_sitting_just_outside_it(tmp_path):
    import pypdfium2 as pdfium

    from supertutor.cbexport import _Page, _aligned_raw, _math_layout

    doc = pdfium.PdfDocument(_triangle_pdf(tmp_path / "t.pdf"))
    page = doc[0]
    tp = page.get_textpage()
    p = _Page(0, page, tp, _aligned_raw(tp))
    m = _math_layout(p)
    assert m is not None and m.figure is not None
    fl, fb, fr, ft = m.figure
    # the label box (190-200, 598-606) must be inside the figure, not left behind as its own small "equation" picture
    assert fl <= 190 and fr >= 200 and fb <= 598 and ft >= 606
    assert not any(b[0] >= 185 and b[2] <= 205 and b[1] >= 590 and b[3] <= 610 for b in m.equations)


# ---- math pages whose equations are bitmaps ------------------------------------------------------------------------

def _bitmap_math_pdf(path, images, choices=("A.", "B.", "C.", "D.")):
    """A math question where each of ``images`` (left, bottom, width, height) is drawn as its own bitmap."""
    rows = [
        (760, 36, "Question ID: bb22cc33"), (740, 36, "Assessment Test Domain Skill Difficulty"),
        (725, 36, "SAT Math Algebra Linear equations in one variable Easy"), (700, 36, "Question"),
        (672, 36, "If the value shown is"), (672, 190, "percent of the total, which inequality is true?"),
        (640, 36, "Answer"), *[(y, 18, label) for y, label in zip((612, 568, 524, 480), choices)],
        (440, 36, "Correct Answer: B"), (420, 36, "Rationale"), (404, 36, "Choice B is correct."),
    ]
    stream = " ".join(f"BT /F1 11 Tf 1 0 0 1 {x} {y} Tm ({t}) Tj ET" for y, x, t in rows)
    for l, b, w, h in images:
        stream += f" q {w} 0 0 {h} {l} {b} cm /Im1 Do Q"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> /XObject << /Im1 6 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        "<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray /BitsPerComponent 8 /Length 1 >>\nstream\n\x00\nendstream",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))
    return path


def _import_one(tmp_path, pdf):
    store = BankStore(tmp_path / "b.db", SAT_PACK)
    result = import_cb_export(pdf, store)
    assert result.problems == [] and len(result.questions) == 1
    return store, result.questions[0]


# tall bitmaps (like stacked fractions or small tables) beside each answer letter
_ANSWER_BITMAPS = [(30, y - 10, 60, 28) for y in (612, 568, 524, 480)]


def test_answers_drawn_as_bitmaps_go_in_their_own_answer_boxes(tmp_path):
    _store, q = _import_one(tmp_path, _bitmap_math_pdf(tmp_path / "m.pdf", _ANSWER_BITMAPS))
    assert [c.text_latex.count("![equation]") for c in q.choices] == [1, 1, 1, 1]
    assert [c.text_latex.split("/eq")[1].split("?")[0] for c in q.choices] == ["0", "1", "2", "3"]   # top answer is A
    assert q.figure_image is False and "![equation]" not in q.stem_latex


def test_a_bitmap_in_the_sentence_does_not_swallow_the_words_around_it(tmp_path):
    sentence = (150, 668, 34, 16)   # in the gap between "shown is" and "percent"
    _store, q = _import_one(tmp_path, _bitmap_math_pdf(tmp_path / "m.pdf", [sentence, *_ANSWER_BITMAPS]))
    text = (q.passage_latex or "") + " " + q.stem_latex
    assert "If the value shown is" in text and "percent of the total" in text
    assert text.count("![equation]") == 1 and q.figure_image is False


def test_an_answer_box_is_never_left_empty(tmp_path):
    _store, q = _import_one(tmp_path, _bitmap_math_pdf(tmp_path / "m.pdf", _ANSWER_BITMAPS[:3]))   # nothing readable for D
    assert q.question_image is True   # the whole printed question, with its letters, instead of a blank box


def test_a_bitmap_is_cut_out_at_its_own_edges(tmp_path):
    from PIL import Image

    store, q = _import_one(tmp_path, _bitmap_math_pdf(tmp_path / "m.pdf", _ANSWER_BITMAPS))
    picture = Image.open(io.BytesIO(store.get_image(q.id, "eq0")))
    assert picture.size == (60 * 4, 28 * 4)   # no margin, which would pick up the punctuation or picture next to it


def test_an_equation_on_its_own_line_stays_on_its_own_line(tmp_path):
    system = (60, 686, 60, 11)   # above the sentence, with no words beside it
    _store, q = _import_one(tmp_path, _bitmap_math_pdf(tmp_path / "m.pdf", [system, *_ANSWER_BITMAPS]))
    assert q.passage_latex.startswith("![equation]") and q.passage_latex.endswith(")")
    assert q.stem_latex.startswith("If the value shown is")


# ---- equations cut to their own glyphs; figures keep their labels; sentences, copies and broken pages ------------------

def _pages_pdf(path, pages):
    """A PDF of one page per ``(rows, shapes)``: rows are ``(y, x, text)`` in Helvetica 11, shapes extra drawing operators."""
    streams = [" ".join(f"BT /F1 11 Tf 1 0 0 1 {x} {y} Tm ({t}) Tj ET" for y, x, t in rows) + " " + shapes for rows, shapes in pages]
    n = len(streams)
    kids = " ".join(f"{3 + i} 0 R" for i in range(n))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Kids [{kids}] /Count {n} >>"]
    objects += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {3 + n + i} 0 R /Resources << /Font << /F1 {3 + 2 * n} 0 R >> >> >>"
                for i in range(n)]
    objects += [f"<< /Length {len(s)} >>\nstream\n{s}\nendstream" for s in streams]
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for k, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{k} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))
    return path


def _head(qid, skill="Geometry and Trigonometry Lines, angles, and triangles Medium"):
    return [(760, 36, f"Question ID: {qid}"), (740, 36, "Assessment Test Domain Skill Difficulty"), (725, 36, f"SAT Math {skill}"), (700, 36, "Question")]


def _tail(y=600, key="4"):
    return [(y, 36, f"Correct Answer: {key}"), (y - 20, 36, "Rationale"), (y - 36, 36, f"The correct answer is {key}.")]


def test_an_equation_picture_holds_only_the_equation_and_its_punctuation_stays_in_the_words_once(tmp_path):
    """A segment's name with a bar over it: the bar reaches back over the "o" of "to" and on over the comma after it."""
    import pypdfium2 as pdfium
    from PIL import Image

    words = "Line AB is parallel to"
    probe = pdfium.PdfDocument(str(_pages_pdf(tmp_path / "probe.pdf", [([(672, 36, words)], "")])))
    end = probe[0].get_textpage().get_charbox(len(words) - 1)[2]   # the right edge of the "o"
    letters = end + 3                                              # the drawn letters start a word space after "to"
    shapes = f"{end - 1.5:.2f} 681 26 0.5 re f {letters:.2f} 672 20 8 re f"   # the bar starts over the "o", ends over the comma
    rows = [*_head("ee55ff66"), (672, 36, words), (672, round(end + 23.2, 2), ", what is x?"), *_tail()]
    store, q = _import_one(tmp_path, _pages_pdf(tmp_path / "eq.pdf", [(rows, shapes)]))
    assert q.equation_images == 1
    assert "parallel to ![equation](" in q.stem_latex and "), what is x?" in q.stem_latex   # "to" whole, the comma once
    alpha = Image.open(io.BytesIO(store.get_image(q.id, "eq0"))).getchannel("A")
    left, top = end - 1.5, 681.5   # the picture's corner: trimmed to the bar's ink, no see-through margin
    assert alpha.point(lambda v: 255 if v > 8 else 0).getbbox() == (0, 0, alpha.width, alpha.height)
    ink = [x for x in range(alpha.width) for y in range(alpha.height) if alpha.getpixel((x, y)) > 40 and y > (top - 680.5) * 4]
    assert ink and all((letters - 0.5 - left) * 4 <= x <= (letters + 20.5 - left) * 4 for x in ink)   # under the bar: only the letters


def test_a_graphs_axis_titles_and_tick_numbers_printed_as_words_stay_in_the_picture(tmp_path):
    rows = [*_head("aa77bb88", "Problem-Solving and Data Analysis Two-variable data: Models and scatterplots Medium"),
            (672, 36, "Each dot on this plot is the high temperature of one day."),
            (556, 192, "15"),                       # its "1" sits outside the frame of the axes, its "5" inside
            (556, 120, "Temperature"), (466, 290, "Depth"),
            (420, 36, "Which of the following is closest to the slope?"), *_tail(380)]
    axes = "199.6 500 200 0.8 re f 219.6 480 0.8 160 re f"
    store, q = _import_one(tmp_path, _pages_pdf(tmp_path / "g.pdf", [(rows, axes)]))
    text = (q.passage_latex or "") + " " + q.stem_latex
    assert "Each dot on this plot is the high temperature of one day." in text and "closest to the slope?" in text
    for label in ("Temperature", "Depth", "1", "5"):
        assert label not in text.replace("the temperature", "")
    assert q.figure_image and store.get_image(q.id, "figure")


def test_a_dot_plot_drawn_on_a_number_line_is_one_picture(tmp_path):
    ticks = " ".join(f"{x} 555 0.8 10 re f" for x in (210, 250, 290, 330, 370))
    dots = " ".join(f"{x - 1.6} {y} 4 4 re f" for x, n in ((210, 3), (250, 1), (290, 4)) for y in range(568, 568 + 7 * n, 7))
    numbers = " ".join(f"{x - 2} 540 4 7 re f" for x in (210, 250, 290, 330, 370))
    rows = [*_head("cc99dd00", "Problem-Solving and Data Analysis One-variable data: Distributions and measures of center and spread Hard"),
            (480, 36, "The dot plot shows the data. What is the median?"), *_tail(440)]
    shapes = f"200 559.6 180 0.8 re f {ticks} {dots} {numbers} 260 524 60 8 re f"
    _store, q = _import_one(tmp_path, _pages_pdf(tmp_path / "d.pdf", [(rows, shapes)]))
    assert q.figure_image and q.equation_images == 0
    assert q.stem_latex == "The dot plot shows the data. What is the median?"


def test_a_sentence_that_runs_on_to_the_next_line_is_not_split_and_numbered_statements_stay_together():
    body = "The two box plots show the books.\nMore text here. What is the\npositive difference between\nthe two ranges?"
    assert split_passage(body, [100, 86, 50, 36]) == (
        None, "The two box plots show the books. More text here. What is the positive difference between the two ranges?")
    passage, stem = split_passage("Which must be true?\nI. The median\nII. The mean", [100, 80, 66])
    assert passage == "Which must be true?" and stem == "I. The median\n\nII. The mean"


def test_the_pdfs_hyphen_character_becomes_a_hyphen():
    f = parse_fields(RW.replace("A long passage", "A cross￾generational passage"))
    assert "cross-generational" in f.body and "￾" not in f.body


def test_a_question_whose_pdf_printed_a_math_error_is_left_out(tmp_path):
    rows = [*_head("ab12cd34"), (672, 36, "Line Math output error crosses the x-axis. Find x."), *_tail()]
    store = BankStore(tmp_path / "b.db", SAT_PACK)
    result = import_cb_export(_pages_pdf(tmp_path / "e.pdf", [(rows, "")]), store)
    assert result.questions == [] and result.added == 0 and "cb-ab12cd34" in result.skipped
    assert store.get("cb-ab12cd34") is None


def _equation_question(qid, height=9):
    return [*_head(qid), (672, 36, "In the figure, what is the value of"), (672, 300, "?"), *_tail()], f"250 670 12 {height} re f"


def test_a_fraction_whose_small_denominator_sits_three_points_under_its_bar_is_one_picture(tmp_path):
    bar, top, under = "248 670 16 0.4 re f", "252 672 8 6 re f", "252 661 8 5.8 re f"   # 3.2 points between bar and denominator
    page = ([*_head("0f0f0f0f"), (672, 36, "In the figure, what is the value of"), (672, 300, "?"), *_tail()], f"{bar} {top} {under}")
    q = import_cb_export(_pages_pdf(tmp_path / "f.pdf", [page]), BankStore(tmp_path / "b.db", SAT_PACK)).questions[0]
    assert q.equation_images == 1 and q.stem_latex.count("![equation]") == 1


def test_a_later_copy_of_a_question_is_left_out(tmp_path):
    store = BankStore(tmp_path / "b.db", SAT_PACK)
    result = import_cb_export(_pages_pdf(tmp_path / "two.pdf", [_equation_question("11aa22bb"), _equation_question("33cc44dd")]), store)
    assert [q.id for q in result.questions] == ["cb-11aa22bb"] and result.copies == {"cb-33cc44dd": "cb-11aa22bb"}
    # a copy in a later export is caught too; the same export read again is not a copy of itself
    again = import_cb_export(_pages_pdf(tmp_path / "later.pdf", [_equation_question("11aa22bb"), _equation_question("55ee66ff")]), store)
    assert [q.id for q in again.questions] == ["cb-11aa22bb"] and again.copies == {"cb-55ee66ff": "cb-11aa22bb"}
    other = import_cb_export(_pages_pdf(tmp_path / "other.pdf", [_equation_question("77aa88bb", height=3)]), store)
    assert [q.id for q in other.questions] == ["cb-77aa88bb"]   # the same words with a different equation is a different question


def test_repair_leaves_no_answer_pointing_at_equation_pictures_the_question_no_longer_has(tmp_path, monkeypatch):
    """A question once read as words with equation answers, now read as a whole picture: the old answers go with the old count."""
    import runpy
    import sys
    from pathlib import Path

    from supertutor.bank import Choice
    from supertutor.db import connect

    pdf = _bitmap_math_pdf(tmp_path / "m.pdf", _ANSWER_BITMAPS[:3])   # nothing readable for D: read as a whole picture
    fresh = import_cb_export(pdf, BankStore(tmp_path / "fresh.db", SAT_PACK)).questions[0]
    assert fresh.question_image
    old = fresh.model_copy(update={
        "question_image": False, "figure_image": True, "stem_latex": "If the value shown is", "equation_images": 4,
        "choices": [Choice(label=c, text_latex=f"![equation](/api/bank/image/{fresh.id}/eq{n}?h=1&v=0)") for n, c in enumerate("ABCD")]})
    db = tmp_path / "user.db"
    store = BankStore(db, SAT_PACK)
    store.add_with_images([(old, {"figure": b"png", **{f"eq{n}": b"png" for n in range(4)}})])
    script = Path(__file__).resolve().parent.parent / "scripts" / "repair-underlines.py"
    monkeypatch.setattr(sys, "argv", [str(script), "--db", str(db), str(pdf)])
    with pytest.raises(SystemExit):
        runpy.run_path(str(script), run_name="__main__")
    q = store.get(fresh.id)
    refs = q.stem_latex.count("![equation]") + sum(c.text_latex.count("![equation]") for c in q.choices or [])
    assert q.question_image and refs == q.equation_images == 0
    with connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM bank_images WHERE question_id=? AND kind LIKE 'eq%'", (q.id,)).fetchone()[0] == 0


# ---- axis titles, table rows, choice graphs, I./II. equations, short passages, segment names --------------------------

def _first_page(pdf):
    import pypdfium2 as pdfium

    from supertutor.cbexport import _Page, _aligned_raw

    doc = pdfium.PdfDocument(str(pdf))
    return [_Page(i, doc[i], doc[i].get_textpage(), _aligned_raw(doc[i].get_textpage())) for i in range(len(doc))]


def test_axis_titles_printed_further_off_beside_or_under_the_graph_stay_in_the_picture(tmp_path):
    rows = [*_head("a1a2a3a4", "Problem-Solving and Data Analysis Two-variable data: Models and scatterplots Easy"),
            (672, 36, "Each point shows the rain in one month."),
            (556, 140, "Rainfall"),    # about 21 points left of the axes, level with them
            (450, 286, "Month"),       # about 22 points under the axes, centred on them
            (420, 36, "Which month had the most rain?"), *_tail(380)]
    store, q = _import_one(tmp_path, _pages_pdf(tmp_path / "g.pdf", [(rows, "199.6 500 200 0.8 re f 219.6 480 0.8 160 re f")]))
    text = (q.passage_latex or "") + " " + q.stem_latex
    assert "Rainfall" not in text and "Month" not in text
    assert "Each point shows the rain in one month." in text and "Which month had the most rain?" in text
    assert q.figure_image and store.get_image(q.id, "figure")


def test_a_tables_header_and_total_rows_with_words_in_their_cells_stay_in_the_picture(tmp_path):
    from supertutor.cbexport import _math_layout

    cols = (100, 160, 220)
    body = " ".join(f"{x} 500 0.8 60 re f" for x in cols) + " " + " ".join(f"100 {y} 120.8 0.8 re f" for y in (500, 530, 560))
    header = " ".join(f"{x} 560 0.8 20 re f" for x in cols) + " 100 580 120.8 0.8 re f"   # short rules: not found as the table
    total = " ".join(f"{x} 480 0.8 20 re f" for x in cols) + " 100 480 120.8 0.8 re f"
    rows = [*_head("b1b2b3b4", "Problem-Solving and Data Analysis Percentages Easy"),
            (672, 36, "The table shows the hats sold."), (566, 110, "Size"), (566, 170, "Count"),
            (536, 110, "Small"), (506, 110, "Large"), (486, 110, "Total"), (486, 170, "12"),
            (440, 36, "How many hats were sold?"), *_tail(400)]
    pdf = _pages_pdf(tmp_path / "t.pdf", [(rows, f"{body} {header} {total}")])
    m = _math_layout(_first_page(pdf)[0])
    assert m.figure[1] <= 480 and m.figure[3] >= 580.8   # the header row and the bottom rule of the total row are in it
    _store, q = _import_one(tmp_path, pdf)
    text = (q.passage_latex or "") + " " + q.stem_latex
    assert not any(word in text for word in ("Size", "Count", "Total", "12"))
    assert q.figure_image and q.equation_images == 0


def test_a_graph_printed_above_its_answer_letter_on_the_next_page_is_kept(tmp_path):
    from supertutor.cbexport import _content_bounds

    first = ([*_head("c1c2c3c4"), (672, 36, "Which graph fits the data?"), (640, 36, "Answer")], "")
    graphs = ([(590, 36, "A."), (440, 36, "B."), *_tail(400, "A")], "60 600 200 100 re f 60 450 200 100 re f")
    pages = _first_page(_pages_pdf(tmp_path / "c.pdf", [first, graphs]))
    top, _bottom = _content_bounds(pages[1])
    assert top >= 700   # the first graph sits above the page's first words


def test_equations_of_numbered_statements_on_close_lines_are_separate_pictures(tmp_path):
    rows = [*_head("d1d2d3d4", "Advanced Math Nonlinear functions Hard"), (672, 36, "Which of these is true?"),
            (640, 36, "I."), (625, 36, "II."), (600, 36, "Answer"), (585, 36, "A. I only"), (570, 36, "B. II only"),
            (555, 36, "C. I and II"), (540, 36, "D. Neither"), *_tail(510, "A")]
    # each line's equation, and a superscript of the second that sits 1.5 points under the first
    shapes = "50 638 40 9 re f 50 623 30 9 re f 82 633.5 6 3 re f"
    _store, q = _import_one(tmp_path, _pages_pdf(tmp_path / "s.pdf", [(rows, shapes)]))
    text = (q.passage_latex or "") + "\n" + q.stem_latex
    assert q.equation_images == 2
    assert "I. ![equation](" in text and "II. ![equation](" in text


def test_a_short_text_with_a_credit_line_is_split_from_its_question():
    body = ("This text is adapted from an old diary.\nThe writer is at a fair.\nThe stalls are so set out that every\n"
            "visitor finds the way with ease, and\nno one asks for a map.\n©1901 by A Small Press\nAs used in the text, what does the word most nearly mean?")
    passage, stem = split_passage(body, [650, 636, 613, 598, 584, 561, 535])
    assert stem == "As used in the text, what does the word most nearly mean?"
    assert passage.endswith("©1901 by A Small Press") and passage.count("\n\n") == 2
    # printed with no extra space around the credit line: the line itself still ends the passage
    passage, stem = split_passage(body, [650 - 14 * n for n in range(7)])
    assert passage.endswith("©1901 by A Small Press") and stem.startswith("As used in the text")


def test_segment_names_with_bars_reaching_over_the_commas_are_separate_pictures(tmp_path):
    rows = [*_head("e1e2e3e4"), (672, 36, "Sides"), (672, 150, ","), (672, 184, ","), (672, 192, "and"), (672, 238, "are equal."),
            *_tail()]
    letters = "125 672 22 8 re f 157 672 22 8 re f 214 672 18 8 re f"
    bars = "124 682 28 0.6 re f 155 682 31 0.6 re f 213 682 20 0.6 re f"   # the first two end over the comma after them
    _store, q = _import_one(tmp_path, _pages_pdf(tmp_path / "o.pdf", [(rows, f"{letters} {bars}")]))
    assert q.equation_images == 3 and q.stem_latex.count("![equation]") == 3
    assert ", ," not in q.stem_latex and "), ![equation](" in q.stem_latex and "), and ![equation](" in q.stem_latex


def test_repair_brings_in_a_changed_picture_and_fixes_money_written_as_math(tmp_path, monkeypatch):
    import runpy
    import sys
    from pathlib import Path

    from supertutor.bank import BankQuestion, Choice

    rows = [*_head("f1f2f3f4", "Problem-Solving and Data Analysis Two-variable data: Models and scatterplots Easy"),
            (672, 36, "Each point is one day."), (420, 36, "What is the slope?"), *_tail(380)]
    pdf = _pages_pdf(tmp_path / "g.pdf", [(rows, "199.6 500 200 0.8 re f 219.6 480 0.8 160 re f")])
    fresh_store = BankStore(tmp_path / "fresh.db", SAT_PACK)
    fresh = import_cb_export(pdf, fresh_store).questions[0]
    written = BankQuestion(id="tz-0000aaaa", skill_id=fresh.skill_id, kind="mcq", stem_latex=r"A pen costs $\$2$. Which is it?",
                           choices=[Choice(label=c, text_latex=rf"$\${n}$") for n, c in enumerate("ABCD", 1)], key="B",
                           source="tutor-ai", generated=True)
    db = tmp_path / "user.db"
    store = BankStore(db, SAT_PACK)
    store.add_with_images([(fresh, {"figure": b"an older crop"}), (written, {})])   # the same words, an older picture
    script = Path(__file__).resolve().parent.parent / "scripts" / "repair-underlines.py"
    monkeypatch.setattr(sys, "argv", [str(script), "--db", str(db), str(pdf)])
    with pytest.raises(SystemExit):
        runpy.run_path(str(script), run_name="__main__")
    assert store.get_image(fresh.id, "figure") == fresh_store.get_image(fresh.id, "figure")
    fixed = store.get("tz-0000aaaa")
    assert fixed.stem_latex == r"A pen costs \$2. Which is it?" and fixed.choices[1].text_latex == r"\$2"


def test_the_question_picture_stops_at_an_answer_line_that_starts_the_next_page(tmp_path):
    from supertutor.cbexport import _ANSWER_LINE, _pieces

    first = ([*_head("a9b8c7d6"), (672, 36, "Which table fits?"), (640, 36, "Answer"), (620, 36, "A."), (600, 36, "B.")], "")
    after = ([(760, 36, "Correct Answer: B"), (740, 36, "Rationale"), (724, 36, "Choice B is correct.")], "")
    pages = _first_page(_pages_pdf(tmp_path / "p.pdf", [first, after]))
    assert len(_pieces(pages, r"\n(Question)\r?\n", _ANSWER_LINE)) == 1   # nothing of page two


def test_a_page_with_an_absurd_amount_of_text_is_refused_not_parsed():
    import pytest

    from supertutor.cbexport import parse_fields

    with pytest.raises(ValueError, match="too long"):
        parse_fields("Question ID: abc123\n" + "x\n" * 40000)
