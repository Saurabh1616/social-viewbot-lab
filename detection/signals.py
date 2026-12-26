"""The seven detection signals.

Each signal looks at one session in the context of its cohort (the batch of
traffic it arrived with) and returns a strength from 0 to 1 plus a sentence
explaining what it saw. Zero strength means the signal did not fire.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cached_property
from statistics import fmean, pstdev

from detection.features import SessionFeatures

# Two sessions "match" when every step and the watch time agree within these.
STEP_TOLERANCE_MS = 350
WATCH_TOLERANCE_MS = 400
MIN_CLUSTER = 3

# Coefficient of variation (stdev / mean) below which timing looks mechanical.
WATCH_CV_LIMIT = 0.15
GAP_CV_LIMIT = 0.35
MIN_GROUP = 4

# Page loads per minute within a single session.
REQUESTS_PER_MIN_LIMIT = 12
REQUESTS_PER_MIN_MAX = 40

MIN_COHORT_FOR_UA = 5
UA_SHARE_LIMIT = 0.25
UA_SHARE_MAX = 0.6

# Too little watch time to expect any interaction.
MIN_WATCH_FOR_INTERACTION_MS = 2500
BLINK_SESSION_MS = 1200


@dataclass(frozen=True, slots=True)
class Finding:
    strength: float
    explanation: str


NOTHING = Finding(0.0, "")


def clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def variation(values: Sequence[float]) -> float:
    mean = fmean(values)
    return pstdev(values) / mean if mean > 0 else 0.0


def spread(cv: float) -> str:
    return "less than 1%" if cv < 0.01 else f"only {cv:.0%}"


class Cohort:
    """A batch of sessions with the groupings the signals share."""

    def __init__(self, sessions: Sequence[SessionFeatures]):
        self.sessions = list(sessions)

    @cached_property
    def by_event_types(self) -> dict[tuple[str, ...], list[SessionFeatures]]:
        groups = defaultdict(list)
        for s in self.sessions:
            groups[s.event_types].append(s)
        return groups

    @cached_property
    def by_fingerprint(self) -> dict[tuple[str, str], list[SessionFeatures]]:
        groups = defaultdict(list)
        for s in self.sessions:
            groups[s.fingerprint].append(s)
        return groups

    @cached_property
    def user_agent_counts(self) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for s in self.sessions:
            counts[s.user_agent] += 1
        return counts


def _matches(a: SessionFeatures, b: SessionFeatures) -> bool:
    return abs(a.watch_ms - b.watch_ms) <= WATCH_TOLERANCE_MS and all(
        abs(ta - tb) <= STEP_TOLERANCE_MS
        for (_, ta), (_, tb) in zip(a.sequence, b.sequence, strict=True)
    )


def identical_pattern(s: SessionFeatures, cohort: Cohort) -> Finding:
    """Same steps, at the same moments, for the same time."""
    if not s.sequence:
        return NOTHING
    twins = sum(
        1 for o in cohort.by_event_types[s.event_types] if o is not s and _matches(s, o)
    )
    if twins + 1 < MIN_CLUSTER:
        return NOTHING
    return Finding(
        clamp(twins / 5),
        f"{twins} other sessions performed the same steps at the same moments "
        f"and watched for the same time (within {WATCH_TOLERANCE_MS / 1000:.1f} s).",
    )


def repeated_behaviour(s: SessionFeatures, cohort: Cohort) -> Finding:
    """One device fingerprint replaying one order of events."""
    repeats = sum(
        1 for o in cohort.by_fingerprint[s.fingerprint] if o.event_types == s.event_types
    )
    if not s.sequence or repeats < MIN_CLUSTER:
        return NOTHING
    order = ", ".join(s.event_types[:5]) + (", …" if len(s.event_types) > 5 else "")
    return Finding(
        clamp((repeats - 1) / 5),
        f"The same browser fingerprint repeated the event order “{order}” in {repeats} sessions.",
    )


def consistent_watch_time(s: SessionFeatures, cohort: Cohort) -> Finding:
    """Watch times from one fingerprint that barely vary."""
    group = [o.watch_ms for o in cohort.by_fingerprint[s.fingerprint] if o.watch_ms > 0]
    if s.watch_ms <= 0 or len(group) < MIN_GROUP:
        return NOTHING
    cv = variation(group)
    strength = clamp((WATCH_CV_LIMIT - cv) / (WATCH_CV_LIMIT * 0.6))
    if strength == 0:
        return NOTHING
    return Finding(
        strength,
        f"{len(group)} sessions from this fingerprint watched {fmean(group) / 1000:.1f} s "
        f"on average and varied by {spread(cv)}.",
    )


def request_frequency(s: SessionFeatures, cohort: Cohort) -> Finding:
    """Reloading the page faster than anyone would by hand."""
    if s.page_loads < 3:
        return NOTHING
    per_minute = s.page_loads / max(s.duration_ms, 1000) * 60_000
    strength = clamp(
        (per_minute - REQUESTS_PER_MIN_LIMIT) / (REQUESTS_PER_MIN_MAX - REQUESTS_PER_MIN_LIMIT)
    )
    if strength == 0:
        return NOTHING
    return Finding(
        strength,
        f"The page was requested {s.page_loads} times in {s.duration_ms / 1000:.0f} s, "
        f"a rate of {per_minute:.0f} per minute (limit {REQUESTS_PER_MIN_LIMIT}).",
    )


def missing_interaction(s: SessionFeatures, cohort: Cohort) -> Finding:
    """A video that played with nobody touching the page."""
    if s.watch_ms < MIN_WATCH_FOR_INTERACTION_MS or s.trusted_interactions > 0:
        return NOTHING
    if s.synthetic_interactions > 0:
        return Finding(
            1.0,
            f"All {s.synthetic_interactions} interactions were dispatched by script; "
            "the browser recorded no real input.",
        )
    return Finding(
        1.0,
        f"The video played for {s.watch_ms / 1000:.1f} s without a pointer, scroll, "
        "click or key event.",
    )


def repeated_user_agent(s: SessionFeatures, cohort: Cohort) -> Finding:
    """One user agent behind an outsized share of the batch."""
    if "HeadlessChrome" in s.user_agent:
        return Finding(1.0, "The user agent identifies itself as headless Chrome.")
    total = len(cohort.sessions)
    if total < MIN_COHORT_FOR_UA:
        return NOTHING
    count = cohort.user_agent_counts[s.user_agent]
    share = count / total
    strength = clamp((share - UA_SHARE_LIMIT) / (UA_SHARE_MAX - UA_SHARE_LIMIT))
    if count < MIN_CLUSTER or strength == 0:
        return NOTHING
    return Finding(
        strength,
        f"This user agent accounts for {count} of {total} sessions in the batch ({share:.0%}).",
    )


def abnormal_timing(s: SessionFeatures, cohort: Cohort) -> Finding:
    """Arrivals on a metronome, or visits too short to be a view."""
    starts = sorted(o.started_at for o in cohort.by_fingerprint[s.fingerprint])
    if len(starts) >= MIN_GROUP:
        gaps = [b - a for a, b in zip(starts, starts[1:], strict=False)]
        cv = variation(gaps)
        strength = clamp((GAP_CV_LIMIT - cv) / (GAP_CV_LIMIT * 0.6))
        if strength > 0 and fmean(gaps) > 0:
            return Finding(
                strength,
                f"{len(starts)} sessions from this fingerprint arrived every "
                f"{fmean(gaps):.1f} s, varying by {spread(cv)}.",
            )
    if 0 < s.duration_ms < BLINK_SESSION_MS:
        return Finding(0.6, f"The whole visit lasted {s.duration_ms / 1000:.1f} s.")
    return NOTHING


@dataclass(frozen=True, slots=True)
class Signal:
    key: str
    label: str
    description: str
    weight: float
    detect: Callable[[SessionFeatures, Cohort], Finding]


SIGNALS: tuple[Signal, ...] = (
    Signal("identical_pattern", "Identical viewing pattern",
           "Several sessions perform the same steps at the same moments.", 0.55, identical_pattern),
    Signal("repeated_behaviour", "Repeated session behaviour",
           "One browser fingerprint replays the same order of events.", 0.30, repeated_behaviour),
    Signal("consistent_watch_time", "Unusually consistent watch time",
           "Watch times from one fingerprint barely vary.", 0.40, consistent_watch_time),
    Signal("request_frequency", "Suspicious request frequency",
           "The page is reloaded faster than a person would.", 0.65, request_frequency),
    Signal("missing_interaction", "Missing interaction",
           "The video plays without any real browser input.", 0.45, missing_interaction),
    Signal("repeated_user_agent", "Repeated user agent",
           "One user agent makes up an outsized share of the batch.", 0.30, repeated_user_agent),
    Signal("abnormal_timing", "Abnormal session timing",
           "Sessions arrive at even intervals, or end almost at once.", 0.30, abnormal_timing),
)
