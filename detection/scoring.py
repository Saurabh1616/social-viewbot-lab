"""Combine signals into one explained score.

Signals are combined with a noisy-OR:

    score = 1 - product(1 - weight * strength)

A weight is therefore the score a signal produces on its own at full strength,
and independent signals reinforce each other without exceeding 1. Each signal's
contribution is its share of the log-evidence, so contributions add up to the
score exactly.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from detection.features import SessionFeatures
from detection.signals import SIGNALS, Cohort

HUMAN, REVIEW, SUSPICIOUS = "human", "review", "suspicious"
MAX_WEIGHT = 0.95


@dataclass(frozen=True, slots=True)
class DetectionConfig:
    weights: Mapping[str, float] = field(
        default_factory=lambda: {s.key: s.weight for s in SIGNALS}
    )
    review_threshold: float = 0.35
    suspicious_threshold: float = 0.60

    def __post_init__(self) -> None:
        unknown = set(self.weights) - {s.key for s in SIGNALS}
        if unknown:
            raise ValueError(f"Unknown signals: {', '.join(sorted(unknown))}")
        if any(not 0 <= w <= MAX_WEIGHT for w in self.weights.values()):
            raise ValueError(f"Weights must be between 0 and {MAX_WEIGHT}")
        if not 0 < self.review_threshold < self.suspicious_threshold <= 1:
            raise ValueError("The review threshold must be below the suspicious threshold")

    def verdict(self, score: float) -> str:
        if score >= self.suspicious_threshold:
            return SUSPICIOUS
        return REVIEW if score >= self.review_threshold else HUMAN


DEFAULT_CONFIG = DetectionConfig()


@dataclass(frozen=True, slots=True)
class SignalContribution:
    key: str
    label: str
    strength: float
    weight: float
    contribution: float
    explanation: str


@dataclass(frozen=True, slots=True)
class DetectionResult:
    session_id: str
    score: float
    verdict: str
    signals: tuple[SignalContribution, ...]


def score_session(
    session: SessionFeatures, cohort: Cohort, config: DetectionConfig
) -> DetectionResult:
    fired = []
    for signal in SIGNALS:
        weight = config.weights.get(signal.key, 0.0)
        if weight == 0:
            continue
        finding = signal.detect(session, cohort)
        if finding.strength > 0:
            fired.append((signal, weight, finding, -math.log(1 - weight * finding.strength)))

    evidence = sum(item[3] for item in fired)
    score = 1 - math.exp(-evidence)
    contributions = sorted(
        (
            SignalContribution(
                key=signal.key,
                label=signal.label,
                strength=round(finding.strength, 4),
                weight=weight,
                contribution=round(score * part / evidence, 4),
                explanation=finding.explanation,
            )
            for signal, weight, finding, part in fired
        ),
        key=lambda c: -c.contribution,
    )
    score = round(score, 4)
    return DetectionResult(
        session.session_id, score, config.verdict(score), tuple(contributions)
    )


def score_cohort(
    sessions: Sequence[SessionFeatures],
    config: DetectionConfig = DEFAULT_CONFIG,
    only: Iterable[str] | None = None,
) -> dict[str, DetectionResult]:
    """Score sessions against the batch they arrived in.

    `only` limits which sessions are scored; the whole batch is still context.
    """
    cohort = Cohort(sessions)
    wanted = None if only is None else set(only)
    return {
        s.session_id: score_session(s, cohort, config)
        for s in cohort.sessions
        if wanted is None or s.session_id in wanted
    }
