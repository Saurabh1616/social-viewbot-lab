"""Records what happens on the mock platform."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.models import SessionEvent, TrafficSession, utcnow
from backend.schemas import EventBatch, SessionStart
from backend.services.scoring import score_batch_of
from detection.features import INTERACTION_TYPES, build_sequence
from test_environment.catalog import VIDEOS, VIEW_THRESHOLD_MS

MAX_EVENTS_PER_SESSION = 3000
# A manual visitor whose tab vanished without saying goodbye.
STALE_AFTER = timedelta(seconds=30)


class TrackingError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def start_session(db: Session, body: SessionStart, user_agent: str) -> TrafficSession:
    """Open a session, or register a page reload within one."""
    video = VIDEOS.get(body.video_id)
    if not video or video.platform != body.platform:
        raise TrackingError(404, "Unknown video")
    now = utcnow()
    if body.token:
        row = db.get(TrafficSession, body.token)
        if row is None or row.video_id != body.video_id:
            raise TrackingError(404, "Unknown session token")
        if row.status not in {"planned", "active"}:
            raise TrackingError(409, "This session has already ended")
    else:
        row = TrafficSession(platform=body.platform, video_id=body.video_id, session_type="manual",
                             page_loads=0, event_count=0, watch_ms=0, play_count=0,
                             trusted_interactions=0, synthetic_interactions=0)
        db.add(row)
    if row.started_at is None:
        row.started_at = now
        row.user_agent = user_agent[:400]
        row.viewport, row.language = body.viewport, body.language
        row.webdriver, row.page_load_ms = body.webdriver, body.page_load_ms
    row.status = "active"
    row.last_seen_at = now
    row.page_loads += 1
    db.flush()
    return row


def elapsed_ms(row: TrafficSession) -> int:
    return int((utcnow() - row.started_at).total_seconds() * 1000) if row.started_at else 0


def record_events(db: Session, session_id: str, batch: EventBatch) -> TrafficSession:
    row = db.get(TrafficSession, session_id)
    if row is None:
        raise TrackingError(404, "Unknown session")
    if row.status != "active":
        raise TrackingError(409, "This session has already ended")
    row.last_seen_at = utcnow()
    # A tab cannot have watched for longer than it has existed.
    row.watch_ms = max(row.watch_ms, min(batch.watch_ms, elapsed_ms(row) + 1000))
    if row.first_frame_ms is None:
        row.first_frame_ms = batch.first_frame_ms

    for event in batch.events[: max(0, MAX_EVENTS_PER_SESSION - row.event_count)]:
        is_input = event.type in INTERACTION_TYPES
        db.add(SessionEvent(session_id=row.id, type=event.type, t_ms=event.t_ms,
                            position_ms=event.position_ms,
                            trusted=bool(event.trusted) if is_input else None))
        row.event_count += 1
        if is_input and event.trusted:
            row.trusted_interactions += 1
        elif is_input:
            row.synthetic_interactions += 1
    # A play is one page load that got the video running, so pausing does not add plays.
    if batch.first_frame_ms is not None and row.play_count < row.page_loads:
        row.play_count += 1
    if row.watch_ms >= VIEW_THRESHOLD_MS[row.platform]:
        row.counted_view = True
    if batch.ended and row.experiment_id is None:
        finish_session(db, row, "completed")
    return row


def finish_session(db: Session, row: TrafficSession, status: str, error: str | None = None) -> None:
    """Close a session, derive its behaviour sequence and score its batch."""
    row.status = status if row.started_at else ("failed" if status == "failed" else "skipped")
    row.ended_at = (row.last_seen_at if row.experiment_id is None else None) or utcnow()
    row.error = error
    db.flush()
    events = db.execute(
        select(SessionEvent.type, SessionEvent.t_ms).where(SessionEvent.session_id == row.id)
    ).all()
    row.sequence = [list(step) for step in build_sequence((e.type, e.t_ms) for e in events)]
    db.flush()
    score_batch_of(db, row)


def close_stale_manual_sessions(db: Session) -> int:
    rows = db.scalars(select(TrafficSession).where(
        TrafficSession.status == "active", TrafficSession.experiment_id.is_(None),
        TrafficSession.last_seen_at < utcnow() - STALE_AFTER,
    )).all()
    for row in rows:
        finish_session(db, row, "completed")
    return len(rows)


def view_counts(db: Session) -> dict[str, int]:
    counts = db.execute(
        select(TrafficSession.video_id, func.count()).where(TrafficSession.counted_view)
        .group_by(TrafficSession.video_id)
    )
    return {video_id: count for video_id, count in counts}
