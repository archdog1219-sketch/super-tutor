"""Problem sets the tutor builds for the student: a name and a list of questions, kept so they can be practised again."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import time

from supertutor.db import connect


class SetStore:
    def __init__(self, db_path: Path):
        self._path = db_path
        with connect(db_path) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS problem_sets (id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at REAL NOT NULL, ids_json TEXT NOT NULL)")

    def create(self, title: str, question_ids: list[str]) -> str:
        now = time.time()
        set_id = "set-" + hashlib.sha1(f"{title}{now}{question_ids}".encode()).hexdigest()[:8]
        with connect(self._path) as conn:
            conn.execute("INSERT INTO problem_sets VALUES (?,?,?,?)", (set_id, title.strip()[:80] or "Practice set", now, json.dumps(question_ids)))
        return set_id

    def get(self, set_id: str) -> dict | None:
        with connect(self._path) as conn:
            row = conn.execute("SELECT id, title, created_at, ids_json FROM problem_sets WHERE id=?", (set_id,)).fetchone()
        return None if row is None else {"id": row["id"], "title": row["title"], "created_at": row["created_at"], "question_ids": json.loads(row["ids_json"])}

    def list(self, limit: int = 30) -> list[dict]:
        with connect(self._path) as conn:
            rows = conn.execute("SELECT id, title, created_at, ids_json FROM problem_sets ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [{"id": r["id"], "title": r["title"], "created_at": r["created_at"], "count": len(json.loads(r["ids_json"]))} for r in rows]
