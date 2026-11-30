"""Questions the student flagged to come back to."""

from __future__ import annotations

from pathlib import Path
import time

from supertutor.db import connect


class FlagStore:
    def __init__(self, db_path: Path):
        self._path = db_path
        with connect(db_path) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS flagged (question_id TEXT PRIMARY KEY, flagged_at REAL NOT NULL)")

    def set(self, question_id: str, flagged: bool) -> None:
        with connect(self._path) as conn:
            if flagged:
                conn.execute("INSERT OR IGNORE INTO flagged VALUES (?,?)", (question_id, time.time()))
            else:
                conn.execute("DELETE FROM flagged WHERE question_id=?", (question_id,))

    def ids(self) -> list[str]:
        with connect(self._path) as conn:
            return [r["question_id"] for r in conn.execute("SELECT question_id FROM flagged ORDER BY flagged_at DESC, rowid DESC")]

    def is_flagged(self, question_id: str) -> bool:
        with connect(self._path) as conn:
            return conn.execute("SELECT 1 FROM flagged WHERE question_id=?", (question_id,)).fetchone() is not None
