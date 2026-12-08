"""Writes desktop/stage/legal: our LICENSE and NOTICE, plus the license texts of everything the installers ship.

Run with the Python that freezes the server, after `npm ci` in web/ (and desktop/stage may not exist yet).
"""

from __future__ import annotations

from importlib import metadata
import json
from pathlib import Path
import re
import shutil
import sys
import sysconfig

ROOT = Path(__file__).parents[1]
OUT = ROOT / "desktop" / "stage" / "legal"
LICENSE_FILE = re.compile(r"licen[cs]e|copying|notice", re.I)
CODE = {".py", ".pyc", ".js", ".mjs", ".cjs", ".ts", ".map"}


def python_packages() -> list[tuple[str, str, list[Path]]]:
    """Everything super-tutor needs at run time, found by following declared requirements."""
    todo, seen, found = ["super-tutor"], set(), []
    while todo:
        name = todo.pop()
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:  # only for another platform or Python version
            continue
        todo += [re.match(r"[A-Za-z0-9._-]+", r).group() for r in dist.requires or [] if "extra ==" not in r]
        if key == "super-tutor":
            continue
        meta = dist.metadata
        declared = meta.get("License-Expression") or (meta.get("License") or "see text").split("\n")[0]
        files = [Path(dist.locate_file(f)) for f in dist.files or [] if LICENSE_FILE.search(str(f)) and f.suffix not in CODE]
        found.append((f"{meta['Name']} {dist.version}", declared, files))
    return found


def web_packages() -> list[tuple[str, str, list[Path]]]:
    packages = json.loads((ROOT / "web" / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    found = []
    for where, info in packages.items():
        folder = ROOT / "web" / where
        # sharp and its LGPL binaries are Next's image server: the app is static pages, so they are not shipped.
        if not where or info.get("dev") or "@img/" in where or where.endswith("/sharp") or not folder.is_dir():
            continue
        files = [f for f in folder.iterdir() if f.is_file() and LICENSE_FILE.search(f.name) and f.suffix not in CODE]
        found.append((f"{where.split('node_modules/')[-1]} {info.get('version', '')}", info.get("license", "see text"), files))
    return found


def main() -> None:
    python, web = python_packages(), web_packages()
    runtime = [Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE.txt"]
    cpython = ("Python " + sys.version.split()[0], "PSF-2.0", [p for p in runtime if p.is_file()][:1])
    parts = ["Third-party software included in Super Tutor. Electron and Chromium notices are in separate files.\n"]
    for name, declared, files in [cpython, *sorted(python), *sorted(web)]:
        parts.append(f"\n{'=' * 78}\n{name}  ({declared})\n{'=' * 78}\n")
        parts += [f.read_text(encoding="utf-8", errors="replace") + "\n" for f in files]
        if not files:
            print(f"warning: no license file for {name} ({declared})")

    texts = {name.split()[0].lower(): files for name, _, files in [cpython, *python, *web]}
    missing = [n for n in ("python", "fastapi", "pillow", "pypdfium2", "react", "next", "katex") if not texts.get(n)]
    if missing:
        raise SystemExit(f"No license text found for: {', '.join(missing)}")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "THIRD_PARTY_LICENSES.txt").write_text("".join(parts), encoding="utf-8")
    for name in ("LICENSE", "NOTICE"):
        shutil.copy(ROOT / name, OUT / name)
    print(f"{len(python)} Python and {len(web)} web packages written to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
