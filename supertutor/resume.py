"""Where the student was, down to the exact question and what they had done on it.

Saved on every change, so closing the app abruptly (a crash, a power cut, a force quit) loses at most a few seconds. The state is whatever the
screen needs to put the question back as it was: the answer picked so far, the answers crossed out, the seconds already spent, and the result if
it was already answered. The database write is atomic, so a half-written save cannot happen.
"""

from __future__ import annotations

import json
from pathlib import Path
import time

from supertutor.db import connect

MAX_STATE_BYTES = 40_000


class ResumeStore:
    def __init__(self, db_path: Path):
        self._path = db_path
        with connect(db_path) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS resume (scope TEXT PRIMARY KEY, question_id TEXT NOT NULL, state TEXT NOT NULL, saved_at REAL NOT NULL)")

    def save(self, scope: str, question_id: str, state: dict) -> None:
        raw = json.dumps(state, separators=(",", ":"))
        if len(raw.encode()) > MAX_STATE_BYTES:
            raise ValueError("state too large")
        with connect(self._path) as conn:
            conn.execute("INSERT OR REPLACE INTO resume VALUES (?,?,?,?)", (scope, question_id, raw, time.time()))

    def get(self, scope: str) -> tuple[str, dict] | None:
        with connect(self._path) as conn:
            row = conn.execute("SELECT question_id, state FROM resume WHERE scope=?", (scope,)).fetchone()
        if row is None:
            return None
        try:
            return row["question_id"], json.loads(row["state"])
        except ValueError:
            return None

    def clear(self, scope: str) -> None:
        with connect(self._path) as conn:
            conn.execute("DELETE FROM resume WHERE scope=?", (scope,))
