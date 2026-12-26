"""What the detector is allowed to know about a session.

There is deliberately no field for the simulator's ground-truth label or
profile name, so the detector cannot cheat.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

# Events that need a person (or something pretending to be one).
INTERACTION_TYPES = frozenset({"pointer", "click", "scroll", "key"})
# Player state changes worth comparing between sessions.
PLAYBACK_TYPES = frozenset({"play", "pause", "seek", "ended"})
# Reported many times during one gesture.
CONTINUOUS_TYPES = frozenset({"pointer", "scroll"})

Sequence = tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class SessionFeatures:
    session_id: str
    platform: str
    video_id: str
    started_at: float  # unix seconds
    duration_ms: int  # wall clock time the page was open
    watch_ms: int  # time the video actually played
    user_agent: str
    viewport: str
    page_loads: int = 1
    trusted_interactions: int = 0
    synthetic_interactions: int = 0
    sequence: Sequence = field(default_factory=tuple)

    @property
    def fingerprint(self) -> tuple[str, str]:
        return (self.user_agent, self.viewport)

    @property
    def event_types(self) -> tuple[str, ...]:
        return tuple(kind for kind, _ in self.sequence)


def build_sequence(events: Iterable[tuple[str, int]]) -> Sequence:
    """Reduce raw (type, t_ms) events to a comparable behaviour sequence.

    Telemetry-only events are dropped, and runs of a continuous gesture are
    collapsed to their first event: one mouse movement is one step, not thirty.
    """
    steps: list[tuple[str, int]] = []
    for kind, t_ms in sorted(events, key=lambda e: e[1]):
        if kind not in INTERACTION_TYPES and kind not in PLAYBACK_TYPES:
            continue
        if kind in CONTINUOUS_TYPES and steps and steps[-1][0] == kind:
            continue
        steps.append((kind, int(t_ms)))
    return tuple(steps)
