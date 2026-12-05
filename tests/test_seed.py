"""Preloaded questions: a seed folder is loaded on first launch, once, without touching what the student added."""

import json
from pathlib import Path

from supertutor.bank import BankQuestion, BankStore, Choice
from supertutor.grading import grade
from supertutor.pack import SAT_PACK
from supertutor.seed import apply_seeds, export_seed, seed_dirs
from supertutor.services import build_services

PNG = b"\x89PNG\r\n\x1a\n" + b"seed-image"


def q(qid, skill="linear-functions", **kw):
    return BankQuestion(id=qid, skill_id=skill, kind="mcq", stem_latex=f"Question {qid}", key="B", source="test",
                        choices=[Choice(label=c, text_latex=c) for c in "ABCD"], **kw)


def write_seed(folder: Path, questions, images=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "questions.jsonl").write_text("\n".join(x.model_dump_json() for x in questions) + "\n")
    for name, data in (images or {}).items():
        (folder / "images").mkdir(exist_ok=True)
        (folder / "images" / name).write_bytes(data)


def store(tmp_path):
    return BankStore(tmp_path / "t.db", SAT_PACK)


def test_a_seed_loads_its_questions_and_images(tmp_path):
    write_seed(tmp_path / "seed", [q("a"), q("b", "circles", question_image=True)], {"b.question.png": PNG})
    bank = store(tmp_path)
    assert apply_seeds(bank, [tmp_path / "seed"]) == 2
    assert bank.get("a").stem_latex == "Question a" and bank.get_image("b", "question") == PNG


def test_a_seed_is_applied_once_so_the_student_can_still_grow_the_bank(tmp_path):
    write_seed(tmp_path / "seed", [q("a")])
    bank = store(tmp_path)
    assert apply_seeds(bank, [tmp_path / "seed"]) == 1
    bank.add_many([q("mine")])
    assert apply_seeds(bank, [tmp_path / "seed"]) == 0
    assert sum(bank.counts_by_skill().values()) == 2


def test_a_changed_seed_file_is_applied_again_and_only_adds_new_questions(tmp_path):
    write_seed(tmp_path / "seed", [q("a")])
    bank = store(tmp_path)
    apply_seeds(bank, [tmp_path / "seed"])
    write_seed(tmp_path / "seed", [q("a"), q("c")])
    assert apply_seeds(bank, [tmp_path / "seed"]) == 1
    assert sum(bank.counts_by_skill().values()) == 2


def test_missing_or_empty_folders_are_fine(tmp_path):
    assert apply_seeds(store(tmp_path), [tmp_path / "nope", tmp_path]) == 0


def test_a_bad_line_is_skipped_and_the_rest_still_load(tmp_path):
    folder = tmp_path / "seed"
    folder.mkdir()
    good = q("a").model_dump_json()
    bad_skill = q("x", "not-a-skill").model_dump_json()
    (folder / "questions.jsonl").write_text(f"{good}\nnot json\n{bad_skill}\n{{}}\n")
    assert apply_seeds(store(tmp_path), [folder]) == 1


def test_export_then_apply_round_trips_questions_and_pictures(tmp_path):
    src = BankStore(tmp_path / "src.db", SAT_PACK)
    src.add_with_images([(q("a", question_image=True), {"question": PNG, "rationale": PNG + b"2"}), (q("b"), {})])
    count = export_seed(tmp_path / "src.db", tmp_path / "out")
    assert count == 2 and (tmp_path / "out" / "questions.jsonl").exists()
    dst = BankStore(tmp_path / "dst.db", SAT_PACK)
    assert apply_seeds(dst, [tmp_path / "out"]) == 2
    assert dst.get_image("a", "question") == PNG and dst.get_image("a", "rationale") == PNG + b"2" and dst.get("b").key == "B"


def test_a_seed_loads_figure_and_numbered_equation_pictures_too_not_just_question_and_rationale(tmp_path):
    write_seed(tmp_path / "seed", [q("a")], {"a.figure.png": PNG, "a.eq0.png": PNG + b"0", "a.eq10.png": PNG + b"10"})
    bank = store(tmp_path)
    assert apply_seeds(bank, [tmp_path / "seed"]) == 1
    assert bank.get_image("a", "figure") == PNG
    assert bank.get_image("a", "eq0") == PNG + b"0"
    assert bank.get_image("a", "eq10") == PNG + b"10"


def test_the_students_own_seed_folder_comes_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPERTUTOR_SEED_DIR", str(tmp_path / "mine"))
    assert tmp_path / "mine" in seed_dirs()
    monkeypatch.delenv("SUPERTUTOR_SEED_DIR")
    assert all("mine" not in str(d) for d in seed_dirs())


def test_the_app_loads_its_seed_when_it_starts(tmp_path, monkeypatch):
    write_seed(tmp_path / "seed", [q("a"), q("b")])
    monkeypatch.setenv("SUPERTUTOR_SEED", "on")
    monkeypatch.setenv("SUPERTUTOR_SEED_DIR", str(tmp_path / "seed"))
    services = build_services(tmp_path / "app.db")
    assert services.bank.get("a") is not None and services.bank.get("starter-m1") is not None   # the student's seed and the starter set


def test_the_public_starter_set_is_valid_and_clearly_original():
    starter = Path(__file__).parents[1] / "supertutor" / "seed" / "starter"
    lines = (starter / "questions.jsonl").read_text().splitlines()
    questions = [BankQuestion.model_validate_json(x) for x in lines]
    assert 12 <= len(questions) <= 200 and len({x.id for x in questions}) == len(questions)
    for item in questions:
        SAT_PACK.skill(item.skill_id)
        assert item.generated is True and item.source.startswith("Super Tutor starter")
        assert grade(item, item.key) and sum(grade(item, c.label) for c in item.choices) == 1
        assert item.rationale_text and not item.question_image
