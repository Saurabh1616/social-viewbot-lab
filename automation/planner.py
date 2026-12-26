"""Turn an experiment's settings into a reproducible list of sessions.

Planning is pure and seeded: the same settings and seed give the same plan.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

from automation.profiles import (
    AUTOMATED,
    HUMAN_LIKE,
    LOCALES,
    PROFILES,
    USER_AGENTS,
    VIEWPORTS,
    Profile,
    profiles_of,
)

SCRIPT_VIEWPORT = (1280, 720)
RELOAD_EVERY_S = 1.6
# Room to load the page, used when estimating how long a run takes.
SESSION_OVERHEAD_S = 1.0


@dataclass(frozen=True, slots=True)
class ExperimentSpec:
    platform: str  # reels | video | both
    session_count: int
    concurrency: int
    bot_percent: int
    min_watch_s: float
    max_watch_s: float
    profiles: tuple[str, ...]
    seed: int


@dataclass(frozen=True, slots=True)
class Action:
    """One step of a session, `at` seconds after playback starts."""

    at: float
    kind: str  # move | scroll | key | pause | synthetic_click | reload
    x: int = 0
    y: int = 0
    amount: float = 0.0  # scroll pixels or pause seconds


@dataclass(frozen=True, slots=True)
class SessionPlan:
    index: int
    profile: str
    kind: str
    platform: str
    video_id: str
    arrival_s: float
    watch_s: float
    user_agent: str
    viewport: tuple[int, int]
    locale: str
    actions: tuple[Action, ...] = field(default_factory=tuple)

    @property
    def open_for_s(self) -> float:
        """Watching plus any time spent paused."""
        return self.watch_s + sum(a.amount for a in self.actions if a.kind == "pause")

    def to_json(self) -> dict:
        return {**asdict(self), "viewport": list(self.viewport)}


def _pick_profiles(spec: ExperimentSpec, kind: str) -> list[Profile]:
    chosen = [PROFILES[p] for p in spec.profiles if PROFILES[p].kind == kind]
    return chosen or profiles_of(kind)


def _human_actions(rng: random.Random, profile: Profile, watch_s: float,
                   viewport: tuple[int, int]) -> tuple[Action, ...]:
    count = rng.randint(*profile.actions) if profile.actions[1] else 0
    width, height = viewport
    actions = []
    for _ in range(count):
        at = round(rng.uniform(0.3, max(0.6, watch_s - 0.3)), 2)
        kind = rng.choices(("move", "scroll", "key"), (6, 3, 1))[0]
        actions.append(Action(
            at, kind,
            x=rng.randint(int(width * 0.1), int(width * 0.9)),
            y=rng.randint(int(height * 0.1), int(height * 0.9)),
            amount=rng.choice((-1, 1)) * rng.randint(60, 420) if kind == "scroll" else 0,
        ))
    if watch_s > 3 and rng.random() < profile.pause_chance:
        actions.append(Action(round(rng.uniform(1, watch_s - 1), 2), "pause",
                              amount=round(rng.uniform(0.6, 1.8), 2)))
    return tuple(sorted(actions, key=lambda a: a.at))


def _bot_actions(profile: Profile, watch_s: float) -> tuple[Action, ...]:
    if profile.id == "synthetic_clicker":
        return tuple(Action(round(watch_s * f, 2), "synthetic_click") for f in (0.25, 0.5, 0.75))
    if profile.id == "page_refresher":
        # At least three reloads, however short the configured watch time.
        reloads = max(3, int(watch_s / RELOAD_EVERY_S))
        return tuple(Action(round(RELOAD_EVERY_S * (i + 1), 2), "reload") for i in range(reloads))
    return ()


def build_plan(spec: ExperimentSpec, videos: dict[str, list[str]]) -> list[SessionPlan]:
    """`videos` maps each platform to its video ids."""
    rng = random.Random(spec.seed)
    platforms = ("reels", "video") if spec.platform == "both" else (spec.platform,)
    bots = round(spec.session_count * spec.bot_percent / 100)
    counts = {AUTOMATED: bots, HUMAN_LIKE: spec.session_count - bots}
    span = spec.max_watch_s - spec.min_watch_s
    average = spec.min_watch_s + span / 2 + SESSION_OVERHEAD_S
    window = spec.session_count * average / spec.concurrency

    drafts: list[dict] = []
    for kind, total in counts.items():
        profiles = _pick_profiles(spec, kind)
        for p_index, profile in enumerate(profiles):
            share = total // len(profiles) + (p_index < total % len(profiles))
            step = window / share if share else 0
            phase = rng.uniform(0, step) if share else 0
            script_video = {p: rng.choice(videos[p]) for p in platforms}
            for n in range(share):
                platform = platforms[n % len(platforms)]
                low = spec.min_watch_s + span * profile.watch_low
                high = spec.min_watch_s + span * profile.watch_high
                watch = round(rng.uniform(low, high), 2)
                if kind == HUMAN_LIKE:
                    viewport = rng.choice(VIEWPORTS)
                    drafts.append(dict(
                        arrival_s=rng.uniform(0, window), platform=platform,
                        video_id=rng.choice(videos[platform]), viewport=viewport,
                        user_agent=rng.choice(USER_AGENTS), locale=rng.choice(LOCALES),
                        actions=_human_actions(rng, profile, watch, viewport),
                        profile=profile.id, kind=kind, watch_s=watch,
                    ))
                else:
                    actions = _bot_actions(profile, watch)
                    if profile.id == "page_refresher":
                        watch = round(actions[-1].at + RELOAD_EVERY_S, 2)
                    drafts.append(dict(
                        arrival_s=phase + n * step, platform=platform,
                        video_id=script_video[platform], viewport=SCRIPT_VIEWPORT,
                        user_agent=profile.fixed_user_agent or USER_AGENTS[n % len(USER_AGENTS)],
                        locale="en-US", actions=actions,
                        profile=profile.id, kind=kind, watch_s=watch,
                    ))

    drafts.sort(key=lambda d: d["arrival_s"])
    first = drafts[0]["arrival_s"] if drafts else 0
    return [
        SessionPlan(index=i, **{**d, "arrival_s": round(d["arrival_s"] - first, 2)})
        for i, d in enumerate(drafts)
    ]
