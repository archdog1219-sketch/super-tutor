"""The exam-pack seam: sections, domains and skills for one exam.

SAT is the first pack; a DECA pack would be a second ``ExamPack`` instance.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    domain_id: str


@dataclass(frozen=True)
class Domain:
    id: str
    name: str
    section: Literal["rw", "math"]
    skills: tuple[Skill, ...]


@dataclass(frozen=True)
class ExamPack:
    id: str
    name: str
    domains: tuple[Domain, ...]

    def skills(self) -> list[Skill]:
        return [skill for domain in self.domains for skill in domain.skills]

    def skill(self, skill_id: str) -> Skill:
        for skill in self.skills():
            if skill.id == skill_id:
                return skill
        raise KeyError(skill_id)


def _domain(name: str, section: Literal["rw", "math"], skills: list[str]) -> Domain:
    domain_id = slug(name)
    return Domain(
        id=domain_id,
        name=name,
        section=section,
        skills=tuple(Skill(id=slug(s), name=s, domain_id=domain_id) for s in skills),
    )


# College Board's published digital-SAT domains and skills.
SAT_PACK = ExamPack(
    id="sat",
    name="Digital SAT",
    domains=(
        _domain("Craft and Structure", "rw",
                ["Words in Context", "Text Structure and Purpose", "Cross-Text Connections"]),
        _domain("Information and Ideas", "rw",
                ["Central Ideas and Details", "Command of Evidence", "Inferences"]),
        _domain("Standard English Conventions", "rw", ["Boundaries", "Form Structure and Sense"]),
        _domain("Expression of Ideas", "rw", ["Rhetorical Synthesis", "Transitions"]),
        _domain("Algebra", "math", [
            "Linear equations in one variable", "Linear functions", "Linear equations in two variables",
            "Systems of two linear equations in two variables",
            "Linear inequalities in one or two variables"]),
        _domain("Advanced Math", "math", [
            "Nonlinear functions",
            "Nonlinear equations in one variable and systems of equations in two variables",
            "Equivalent expressions"]),
        _domain("Problem-Solving and Data Analysis", "math", [
            "Ratios, rates, proportional relationships, and units", "Percentages",
            "One-variable data distributions and measures of center and spread",
            "Two-variable data models and scatterplots", "Probability and conditional probability",
            "Inference from sample statistics and margin of error", "Evaluating statistical claims"]),
        _domain("Geometry and Trigonometry", "math", [
            "Area and volume", "Lines, angles, and triangles", "Right triangles and trigonometry", "Circles"]),
    ),
)
