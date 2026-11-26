"""Predict an SAT score from every answer a student has given, in code (no model, no tokens).

Each answer is treated as evidence about the student's ability in that area, in the style of an item-response model:
a hard question answered right says more than an easy one, and recent answers count more than old ones. Areas are
weighted by how much of the real test they make up, and an area with no answers borrows from the rest of its section
instead of counting as zero. The result is a range, because a few answers cannot pin a score down.

The score scale is a calibration, not College Board's formula: it is meant to be roughly right and honest about how
unsure it is, and it says so.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Callable, Literal

from supertutor.attempts import Attempt
from supertutor.pack import ExamPack

HALF_LIFE_DAYS = 45.0
DAY = 86400.0
DIFFICULTY = {"easy": -1.0, "medium": 0.0, "hard": 1.0}
PRIOR_SD = 1.5            # before any answers, a student could be anywhere
DOMAIN_SD = 1.0           # how far one area may sit from its section
MID, SPREAD = 0.1, 1.05   # the score curve: ability 0 is about a 490 section, and it flattens toward 800
Z80 = 1.28                # an 80% range
STRONG = 2.0              # "strong" ability, used to size how much an area could still add
#: Share of each section's questions, from College Board's published test specifications.
BLUEPRINT = {
    "craft-and-structure": 0.28, "information-and-ideas": 0.26,
    "standard-english-conventions": 0.26, "expression-of-ideas": 0.20,
    "algebra": 0.35, "advanced-math": 0.35, "problem-solving-and-data-analysis": 0.15,
    "geometry-and-trigonometry": 0.15,
}
Confidence = Literal["none", "low", "medium", "high"]


@dataclass(frozen=True)
class Range:
    low: int
    mid: int
    high: int


@dataclass(frozen=True)
class DomainEstimate:
    id: str
    name: str
    section: str
    n: int                 # answers in this area
    expected: float        # chance of getting an average question in this area right
    weight: float          # share of its section on the real test


@dataclass(frozen=True)
class Lever:
    id: str
    name: str
    points: int            # roughly what this area could add to the total if it became a strength


@dataclass(frozen=True)
class Prediction:
    total: Range | None
    rw: Range | None
    math: Range | None
    confidence: Confidence
    n_used: int
    note: str
    domains: tuple[DomainEstimate, ...] = ()
    levers: tuple[Lever, ...] = field(default=())


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _map_ability(evidence: list[tuple[float, float, bool]], prior_mean: float, prior_sd: float) -> tuple[float, float]:
    """Most likely ability given (weight, item difficulty, correct) rows and a prior, with its standard deviation."""
    theta = prior_mean
    for _ in range(25):
        grad = (prior_mean - theta) / prior_sd**2
        info = 1.0 / prior_sd**2
        for w, b, ok in evidence:
            p = _sigmoid(theta - b)
            grad += w * ((1.0 if ok else 0.0) - p)
            info += w * p * (1.0 - p)
        step = grad / info
        theta += max(-1.0, min(1.0, step))
        if abs(step) < 1e-5:
            break
    info = 1.0 / prior_sd**2 + sum(w * _sigmoid(theta - b) * (1.0 - _sigmoid(theta - b)) for w, b, _ in evidence)
    return theta, 1.0 / math.sqrt(info)


def _score(theta: float) -> float:
    """Section score for an ability. Steep through the middle, flat near the top: the last points are the hardest."""
    return 200.0 + 600.0 * _sigmoid((theta - MID) / SPREAD)


def _points_per_step(theta: float) -> float:
    s = _sigmoid((theta - MID) / SPREAD)
    return 600.0 * s * (1.0 - s) / SPREAD


def _round10(x: float) -> int:
    return int(round(x / 10.0)) * 10


def _confidence(effective_n: float) -> Confidence:
    if effective_n <= 0:
        return "none"
    return "low" if effective_n < 40 else "medium" if effective_n < 150 else "high"


def predict(
    attempts: list[Attempt], pack: ExamPack, difficulty_of: Callable[[str], str | None], now: float
) -> Prediction:
    skill_domain = {s.id: s.domain_id for s in pack.skills()}
    evidence: dict[str, list[tuple[float, float, bool]]] = {d.id: [] for d in pack.domains}
    counts = {d.id: 0 for d in pack.domains}
    cache: dict[str, float] = {}
    for a in attempts:
        domain = skill_domain.get(a.skill_id)
        if domain is None:
            continue
        b = 0.0
        if a.question_ref:
            if a.question_ref not in cache:
                cache[a.question_ref] = DIFFICULTY.get(difficulty_of(a.question_ref) or "", 0.0)
            b = cache[a.question_ref]
        w = 0.5 ** (max(0.0, now - a.occurred_at) / DAY / HALF_LIFE_DAYS)
        evidence[domain].append((w, b, a.correct))
        counts[domain] += 1

    sections: dict[str, tuple[Range, float, float]] = {}   # section -> range, mid theta, effective n
    estimates: list[DomainEstimate] = []
    thetas: dict[str, float] = {}
    section_theta: dict[str, float] = {}
    for section in ("rw", "math"):
        domains = [d for d in pack.domains if d.section == section]
        pooled = [row for d in domains for row in evidence[d.id]]
        n_eff = sum(w for w, _, _ in pooled)
        if not pooled:
            for d in domains:
                estimates.append(DomainEstimate(d.id, d.name, section, 0, 0.5, BLUEPRINT.get(d.id, 1 / len(domains))))
            continue
        mu, _ = _map_ability(pooled, 0.0, PRIOR_SD)
        theta = var = 0.0
        for d in domains:
            weight = BLUEPRINT.get(d.id, 1 / len(domains))
            t, sd = _map_ability(evidence[d.id], mu, DOMAIN_SD)
            thetas[d.id] = t
            theta += weight * t
            var += (weight * sd) ** 2
            estimates.append(DomainEstimate(d.id, d.name, section, counts[d.id], _sigmoid(t), weight))
        sd_points = math.sqrt(var) * _points_per_step(theta)
        mid = _score(theta)
        low, high = _score(theta - Z80 * math.sqrt(var)), _score(theta + Z80 * math.sqrt(var))
        sections[section] = (Range(_round10(low), _round10(mid), _round10(high)), sd_points, n_eff)
        section_theta[section] = theta

    order = {d.id: i for i, d in enumerate(pack.domains)}
    estimates.sort(key=lambda e: order[e.id])
    used = sum(counts.values())
    rw, math_ = (sections.get("rw"), sections.get("math"))
    total: Range | None = None
    if rw and math_:
        mid = rw[0].mid + math_[0].mid
        half = Z80 * math.hypot(rw[1], math_[1])
        total = Range(max(400, _round10(mid - half)), mid, min(1600, _round10(mid + half)))
    confidence = _confidence(min(rw[2], math_[2])) if rw and math_ else _confidence(max((s[2] for s in sections.values()), default=0))
    if total is None:
        missing = "reading and writing" if rw is None and math_ else "math" if math_ is None and rw else None
        note = (
            f"Not enough yet: answer some {missing} questions to get a total score." if missing
            else "Answer some questions, take the diagnostic, or add results from a practice test to get a prediction."
        )
    else:
        note = (
            "An estimate from your answers so far, not an official score. It gets tighter as you answer more."
            if confidence != "high" else "An estimate from your answers, not an official score."
        )

    levers = []
    for e in estimates:
        if e.id not in thetas:
            continue
        base = section_theta[e.section]
        gain = _score(base + e.weight * max(0.0, STRONG - thetas[e.id])) - _score(base)
        if gain >= 5:
            levers.append(Lever(e.id, e.name, _round10(gain) or 10))
    levers.sort(key=lambda l: -l.points)
    return Prediction(total, rw[0] if rw else None, math_[0] if math_ else None, confidence, used, note,
                      tuple(estimates), tuple(levers[:3]))
