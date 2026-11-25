"""Where Super Tutor keeps its data on the student's computer.

Everything lives in one folder: the question bank and history (a SQLite file), settings, and, only when the
operating-system keychain is unavailable, an API-key file readable by the current user alone.
"""

from __future__ import annotations

import os
from pathlib import Path
import sys


def data_dir() -> Path:
    override = os.environ.get("SUPERTUTOR_HOME")
    if override:
        base = Path(override).expanduser()
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "Super Tutor"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Super Tutor"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "super-tutor"
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    return base


def db_path() -> Path:
    return data_dir() / "super-tutor.db"


def settings_file(name: str) -> Path:
    folder = data_dir() / "settings"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder / f"{name}.json"
