"""Let the server find the student's command-line tools (claude, codex, grok).

An app opened from Finder or the Dock gets only the system folders on PATH, not the ones a terminal adds.
"""

from __future__ import annotations

from collections.abc import MutableMapping
import os
from pathlib import Path
import re


def _nvm_bins(home: Path) -> list[Path]:
    """nvm keeps one folder per Node version; newest first."""
    def version(folder: Path) -> list[int]:
        return [int(n) for n in re.findall(r"\d+", folder.parent.name)]

    return sorted((home / ".nvm" / "versions" / "node").glob("*/bin"), key=version, reverse=True)


def add_user_bin_dirs(env: MutableMapping[str, str] | None = None, home: Path | None = None) -> None:
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    candidates = [
        home / ".local" / "bin",         # Claude Code's own installer
        home / ".claude" / "local",      # older Claude Code installs
        home / ".npm-global" / "bin",
        home / ".grok" / "bin",
        home / ".bun" / "bin",
        home / ".volta" / "bin",
        home / "Library" / "pnpm",
        *_nvm_bins(home),
        Path("/opt/homebrew/bin"),       # also where `node` lives, which npm-installed tools need
        Path("/usr/local/bin"),
    ]
    parts = [p for p in env.get("PATH", "").split(os.pathsep) if p]
    # Added at the end, so anything already on PATH still wins.
    parts += [str(d) for d in candidates if d.is_dir() and str(d) not in parts]
    env["PATH"] = os.pathsep.join(parts)
