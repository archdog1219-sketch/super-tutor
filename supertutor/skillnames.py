"""Matching skill names from other sources (such as College Board exports) to this app's skills."""

from __future__ import annotations

import difflib
import re

from supertutor.pack import SAT_PACK, ExamPack, slug


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", text.casefold()).strip()


# Prep sites split College Board skills more finely; map their names onto the official skill names.
_ALIASES = {
    "graphing nonlinear relationships": "Nonlinear functions",
    "systems of linear and nonlinear equations": "Nonlinear equations in one variable and systems of equations in two variables",
    "systems of linear equations": "Systems of two linear equations in two variables",
    "modeling and graphing linear relationships": "Linear equations in two variables",
}


def resolve_skill_id(domain: str | None, skill: str | None, pack: ExamPack = SAT_PACK) -> str | None:
    if not skill or not _norm(skill):
        return None
    skill = _ALIASES.get(_norm(skill), skill)
    pool = pack.skills()
    if domain:
        in_domain = [s for s in pool if s.domain_id == slug(domain)]
        pool = in_domain or pool
    wanted = _norm(skill)
    names = {_norm(s.name): s.id for s in pool}
    if wanted in names:
        return names[wanted]
    for name, sid in names.items():
        if wanted in name or name in wanted:
            return sid
    close = difflib.get_close_matches(wanted, list(names), n=1, cutoff=0.8)
    return names[close[0]] if close else None


