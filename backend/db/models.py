"""Database tables."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return uuid.uuid4().hex


class UTCDateTime(TypeDecorator):
    """SQLite has no time zones: store UTC, always hand back aware values."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetimes are not allowed")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        return value.replace(tzinfo=UTC) if value else None


class Base(DeclarativeBase):
    type_annotation_map = {datetime: UTCDateTime, dict[str, Any]: JSON, list[Any]: JSON}


class Experiment(Base):
    __tablename__ = "experiments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    platform: Mapped[str] = mapped_column(String(10))
    # queued, running, paused, stopping, completed, stopped, failed, interrupted
    status: Mapped[str] = mapped_column(String(12), default="queued", index=True)
    config: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    active_seconds: Mapped[float] = mapped_column(Float, default=0)
    note: Mapped[str | None] = mapped_column(Text)

    sessions: Mapped[list[TrafficSession]] = relationship(
        back_populates="experiment", cascade="all, delete-orphan", passive_deletes=True
    )


class TrafficSession(Base):
    """One viewing session on the mock platform, simulated or manual."""

    __tablename__ = "sessions"
    __table_args__ = (Index("ix_sessions_started_type", "started_at", "session_type"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    experiment_id: Mapped[int | None] = mapped_column(
        ForeignKey("experiments.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[str] = mapped_column(String(10))  # reels | video
    video_id: Mapped[str] = mapped_column(String(40), index=True)
    # Ground truth. Never passed to the detector.
    session_type: Mapped[str] = mapped_column(String(12))  # human_like | automated | manual
    profile: Mapped[str | None] = mapped_column(String(40))
    plan: Mapped[dict[str, Any] | None]
    # planned, active, completed, stopped, failed, skipped
    status: Mapped[str] = mapped_column(String(12), default="planned", index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    started_at: Mapped[datetime | None]
    last_seen_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]

    user_agent: Mapped[str] = mapped_column(String(400), default="")
    viewport: Mapped[str] = mapped_column(String(20), default="")
    language: Mapped[str] = mapped_column(String(20), default="")
    webdriver: Mapped[bool] = mapped_column(default=False)

    watch_ms: Mapped[int] = mapped_column(default=0)
    page_loads: Mapped[int] = mapped_column(default=0)
    play_count: Mapped[int] = mapped_column(default=0)
    event_count: Mapped[int] = mapped_column(default=0)
    trusted_interactions: Mapped[int] = mapped_column(default=0)
    synthetic_interactions: Mapped[int] = mapped_column(default=0)
    counted_view: Mapped[bool] = mapped_column(default=False)
    sequence: Mapped[list[Any] | None]
    page_load_ms: Mapped[int | None]
    first_frame_ms: Mapped[int | None]

    score: Mapped[float | None]
    verdict: Mapped[str | None] = mapped_column(String(12), index=True)
    signals: Mapped[list[Any] | None]
    error: Mapped[str | None] = mapped_column(Text)

    experiment: Mapped[Experiment | None] = relationship(back_populates="sessions")
    events: Mapped[list[SessionEvent]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="SessionEvent.t_ms"
    )

    @property
    def duration_ms(self) -> int:
        end = self.ended_at or self.last_seen_at
        if not self.started_at or not end:
            return 0
        return max(0, int((end - self.started_at).total_seconds() * 1000))


class SessionEvent(Base):
    __tablename__ = "session_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(20))
    t_ms: Mapped[int]  # since the session started
    position_ms: Mapped[int] = mapped_column(default=0)
    trusted: Mapped[bool | None]  # None for events that are not input


class LogEntry(Base):
    __tablename__ = "log_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    level: Mapped[str] = mapped_column(String(8))  # info | warning | error
    source: Mapped[str] = mapped_column(String(20))  # engine | browser | api
    message: Mapped[str] = mapped_column(Text)
    experiment_id: Mapped[int | None] = mapped_column(index=True)
    session_id: Mapped[str | None] = mapped_column(String(32))


class StoredSetting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict[str, Any]]
