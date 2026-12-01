"""A package imported in the code but missing from pyproject only fails in the packaged app. Catch it here."""

import ast
from pathlib import Path
import re
import sys

ROOT = Path(__file__).parents[1]
IMPORT_TO_DIST = {"PIL": "pillow", "multipart": "python-multipart", "starlette": "fastapi", "keyring": "keyring", "youtube_transcript_api": "youtube-transcript-api"}


def declared() -> set[str]:
    text = (ROOT / "pyproject.toml").read_text()
    block = text.split("dependencies = [", 1)[1].split("]", 1)[0] + text.split("keychain = [", 1)[1].split("]", 1)[0]
    return {re.split(r"[<>=\[ ]", d.strip().strip('",'))[0].lower() for d in block.splitlines() if d.strip().startswith('"')}


def imported() -> set[str]:
    names = set()
    for path in (ROOT / "supertutor").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names.add(node.module.split(".")[0])
    return {n for n in names if n not in sys.stdlib_module_names and n not in ("supertutor", "__future__")}


def test_every_third_party_import_is_declared():
    have = declared()
    missing = {n for n in imported() if IMPORT_TO_DIST.get(n, n).lower() not in have}
    assert not missing, f"imported but not in pyproject.toml: {sorted(missing)}"
