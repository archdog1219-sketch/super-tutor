"""Mixed practice: drill ideas in one math area and one writing area (or all of a section), climbing by difficulty.

There is no skill-by-skill plan here. Each section has a ladder: easy, then medium, then hard. A level is passed
with 4 of the last 5 answers right at that difficulty, counting only questions from the chosen area.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

from supertutor.attempts import Attempt
from supertutor.pack import ExamPack

LEVELS = ("easy", "medium", "hard")
NEEDED = 4
WINDOW = 5
RANDOM = "random"
Section = Literal["math", "rw"]


class BadArea(ValueError):
    pass


@dataclass(frozen=True)
class Level:
    level: str
    status: Literal["done", "current", "todo"]
    recent: tuple[bool, ...]


@dataclass(frozen=True)
class SectionLadder:
    section: str
    area: str
    name: str
    levels: tuple[Level, ...]
    current: str | None  # None once every level is done

    @property
    def mastered(self) -> bool:
        return self.current is None


def scope(pack: ExamPack, section: Section, area: str) -> tuple[list[str], str]:
    """The skill ids a section draws from, and what to call that scope."""
    domains = [d for d in pack.domains if d.section == section]
    if area == RANDOM:
        return [s.id for d in domains for s in d.skills], "All math areas" if section == "math" else "All reading and writing areas"
    chosen = next((d for d in domains if d.id == area), None)
    if chosen is None:
        raise BadArea(area)
    return [s.id for s in chosen.skills], chosen.name


def ladder(
    pack: ExamPack, section: Section, area: str, attempts: list[Attempt], difficulty_of: Callable[[str], str | None]
) -> SectionLadder:
    skills, name = scope(pack, section, area)
    inside = set(skills)
    by_level: dict[str, list[Attempt]] = {level: [] for level in LEVELS}
    for a in sorted(attempts, key=lambda a: a.occurred_at):
        if a.skill_id in inside and a.question_ref:
            level = difficulty_of(a.question_ref)
            if level in by_level:
                by_level[level].append(a)
    levels: list[Level] = []
    current: str | None = None
    for level in LEVELS:
        recent = tuple(a.correct for a in by_level[level][-WINDOW:])
        done = len(recent) >= WINDOW and sum(recent) >= NEEDED
        if done:
            status = "done"
        elif current is None:
            current, status = level, "current"
        else:
            status = "todo"
        levels.append(Level(level, status, recent))
    return SectionLadder(section, area, name, tuple(levels), current)
