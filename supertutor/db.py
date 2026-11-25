from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import sqlite3

from supertutor import paths


def sat_db_path() -> Path:
    return paths.db_path()


@contextmanager
def connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Open, commit on success, and always close."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()
