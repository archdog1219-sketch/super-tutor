"""Preloaded questions.

A *seed* is a folder holding ``questions.jsonl`` (one question per line) and, optionally, ``images/<id>.<kind>.png`` for
questions that are pictures. Seeds are loaded when the app starts, once per version of the file, and only ever add
questions: nothing the student added or answered is touched.

Two seeds are looked for: the starter set that ships inside the app (original questions), and a folder named by the
``SUPERTUTOR_SEED_DIR`` environment variable, which is how a student keeps their own question collection in their own build
without it ever being part of the public project.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from supertutor.bank import BankQuestion, BankStore
from supertutor.db import connect

STARTER = Path(__file__).parent / "seed" / "starter"


def seed_dirs() -> list[Path]:
    dirs = [STARTER]
    if (mine := os.environ.get("SUPERTUTOR_SEED_DIR", "").strip()):
        dirs.append(Path(mine).expanduser())
    return dirs


def _fingerprint(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def _index_images(images_dir: Path) -> dict[str, dict[str, Path]]:
    """Every picture in a seed's images folder, grouped by question id. Filenames are "<id>.<kind>.png"; kind is
    whatever follows the id (``question``, ``rationale``, ``figure``, ``eq0``, ``eq1``, ...), not a fixed list."""
    out: dict[str, dict[str, Path]] = {}
    if not images_dir.is_dir():
        return out
    for picture in images_dir.iterdir():
        if picture.suffix != ".png":
            continue
        qid, _, kind = picture.stem.partition(".")
        if kind:
            out.setdefault(qid, {})[kind] = picture
    return out


def apply_seeds(store: BankStore, dirs: list[Path] | None = None) -> int:
    """Load every seed that has not been loaded in its current form. Returns how many questions were added."""
    db = store._path  # the same database file the bank lives in
    with connect(db) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS seeds_applied (name TEXT PRIMARY KEY, fingerprint TEXT NOT NULL)")
    added = 0
    for folder in dirs if dirs is not None else seed_dirs():
        source = folder / "questions.jsonl"
        if not source.is_file():
            continue
        digest = _fingerprint(source)
        with connect(db) as conn:
            row = conn.execute("SELECT fingerprint FROM seeds_applied WHERE name=?", (str(folder.resolve()),)).fetchone()
        if row and row["fingerprint"] == digest:
            continue
        images_by_id = _index_images(folder / "images")
        batch: list[tuple[BankQuestion, dict[str, bytes]]] = []
        for line in source.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                question = BankQuestion.model_validate_json(line)
                store.validate(question)
            except ValueError:
                continue  # one bad line must not stop the rest
            images = {kind: picture.read_bytes() for kind, picture in images_by_id.get(question.id, {}).items()}
            batch.append((question, images))
        added += store.add_with_images(batch) if batch else 0
        with connect(db) as conn:
            conn.execute("INSERT OR REPLACE INTO seeds_applied VALUES (?,?)", (str(folder.resolve()), digest))
    return added


def export_seed(db_path: Path, out_dir: Path) -> int:
    """Write every question (and picture) in a bank database as a seed folder. Returns the number of questions."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "images").mkdir(exist_ok=True)
    with connect(db_path) as conn:
        rows = conn.execute("SELECT payload_json FROM bank_questions ORDER BY id").fetchall()
        pictures = conn.execute("SELECT question_id, kind, png FROM bank_images").fetchall()
    (out_dir / "questions.jsonl").write_text("\n".join(r["payload_json"] for r in rows) + "\n", encoding="utf-8")
    for p in pictures:
        (out_dir / "images" / f"{p['question_id']}.{p['kind']}.png").write_bytes(p["png"])
    return len(rows)
