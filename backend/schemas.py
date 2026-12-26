"""Request and response bodies."""

from __future__ import annotations

import random
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from automation.profiles import AUTOMATED, HUMAN_LIKE, PROFILES
from detection import SIGNALS
from detection.scoring import MAX_WEIGHT

PlatformChoice = Literal["reels", "video", "both"]
Platform = Literal["reels", "video"]
SessionType = Literal["human_like", "automated", "manual"]
Verdict = Literal["human", "review", "suspicious"]

LIMITS = {
    "session_count": (1, 200),
    "concurrency": (1, 8),
    "watch_s": (1, 40),
    "max_duration_s": (10, 1800),
}


class ExperimentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    platform: PlatformChoice = "both"
    session_count: int = Field(24, ge=LIMITS["session_count"][0], le=LIMITS["session_count"][1])
    concurrency: int = Field(4, ge=LIMITS["concurrency"][0], le=LIMITS["concurrency"][1])
    bot_percent: int = Field(50, ge=0, le=100)
    min_watch_s: float = Field(2, ge=LIMITS["watch_s"][0], le=LIMITS["watch_s"][1])
    max_watch_s: float = Field(10, ge=LIMITS["watch_s"][0], le=LIMITS["watch_s"][1])
    max_duration_s: int = Field(300, ge=LIMITS["max_duration_s"][0], le=LIMITS["max_duration_s"][1])
    profiles: list[str] = Field(default_factory=lambda: list(PROFILES))
    seed: int = Field(default_factory=lambda: random.randrange(1, 1_000_000), ge=0, le=2**31 - 1)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Give the experiment a name")
        return value

    @field_validator("profiles")
    @classmethod
    def _profiles(cls, value: list[str]) -> list[str]:
        unknown = set(value) - set(PROFILES)
        if unknown:
            raise ValueError(f"Unknown profiles: {', '.join(sorted(unknown))}")
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def _consistent(self) -> ExperimentIn:
        if self.max_watch_s <= self.min_watch_s:
            raise ValueError("Longest watch time must be greater than the shortest")
        kinds = {PROFILES[p].kind for p in self.profiles}
        if self.bot_percent > 0 and AUTOMATED not in kinds:
            raise ValueError("Select at least one automated profile, or set the automated share to 0%")
        if self.bot_percent < 100 and HUMAN_LIKE not in kinds:
            raise ValueError("Select at least one human-like profile, or set the automated share to 100%")
        return self


class DetectionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    weights: dict[str, Annotated[float, Field(ge=0, le=MAX_WEIGHT)]]
    review_threshold: float = Field(gt=0, lt=1)
    suspicious_threshold: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def _consistent(self) -> DetectionSettings:
        if set(self.weights) != {s.key for s in SIGNALS}:
            raise ValueError("Send exactly one weight for each signal")
        if self.review_threshold >= self.suspicious_threshold:
            raise ValueError("The review threshold must be below the suspicious threshold")
        return self


class SessionStart(BaseModel):
    token: str | None = Field(None, max_length=32)
    platform: Platform
    video_id: str = Field(max_length=40)
    viewport: str = Field("", max_length=20, pattern=r"^(\d{1,5}x\d{1,5})?$")
    language: str = Field("", max_length=20)
    webdriver: bool = False
    page_load_ms: int | None = Field(None, ge=0, le=600_000)


EventType = Literal[
    "play", "pause", "seek", "ended", "first_frame", "visible", "hidden",
    "pointer", "click", "scroll", "key",
]


class EventIn(BaseModel):
    type: EventType
    t_ms: int = Field(ge=0, le=86_400_000)
    position_ms: int = Field(0, ge=0, le=86_400_000)
    trusted: bool | None = None


class EventBatch(BaseModel):
    events: list[EventIn] = Field(default_factory=list, max_length=200)
    watch_ms: int = Field(0, ge=0, le=86_400_000)
    first_frame_ms: int | None = Field(None, ge=0, le=600_000)
    ended: bool = False


class SessionFilter(BaseModel):
    platform: Platform | None = None
    session_type: SessionType | None = None
    verdict: Verdict | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    experiment_id: int | None = None
