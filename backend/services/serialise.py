"""Database rows to JSON."""

from __future__ import annotations

from collections import Counter

from automation.profiles import PROFILES
from backend.db.models import Experiment, LogEntry, SessionEvent, TrafficSession
from test_environment.catalog import VIDEOS


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def session_row(r: TrafficSession) -> dict:
    video = VIDEOS.get(r.video_id)
    profile = PROFILES.get(r.profile or "")
    return {
        "id": r.id, "experiment_id": r.experiment_id, "platform": r.platform,
        "video_id": r.video_id, "video_title": video.title if video else r.video_id,
        "session_type": r.session_type, "profile": r.profile,
        "profile_label": profile.label if profile else None,
        "status": r.status, "started_at": _iso(r.started_at), "ended_at": _iso(r.ended_at),
        "duration_ms": r.duration_ms, "watch_ms": r.watch_ms,
        "page_loads": r.page_loads, "play_count": r.play_count, "event_count": r.event_count,
        "trusted_interactions": r.trusted_interactions,
        "synthetic_interactions": r.synthetic_interactions,
        "counted_view": r.counted_view, "score": r.score, "verdict": r.verdict,
        "top_signal": r.signals[0]["label"] if r.signals else None, "error": r.error,
    }


def session_detail(r: TrafficSession, events: list[SessionEvent]) -> dict:
    return {
        **session_row(r), "user_agent": r.user_agent, "viewport": r.viewport,
        "language": r.language, "webdriver": r.webdriver, "page_load_ms": r.page_load_ms,
        "first_frame_ms": r.first_frame_ms, "signals": r.signals or [],
        "events": [{"type": e.type, "t_ms": e.t_ms, "position_ms": e.position_ms,
                    "trusted": e.trusted} for e in events],
    }


def experiment_row(e: Experiment, statuses: Counter[str]) -> dict:
    return {
        "id": e.id, "name": e.name, "platform": e.platform, "status": e.status,
        "config": e.config, "created_at": _iso(e.created_at), "started_at": _iso(e.started_at),
        "finished_at": _iso(e.finished_at), "active_seconds": round(e.active_seconds, 1),
        "note": e.note, "progress": {
            "total": sum(statuses.values()),
            **{s: statuses[s] for s in
               ("planned", "active", "completed", "stopped", "failed", "skipped")},
        },
    }


def log_row(entry: LogEntry) -> dict:
    return {"id": entry.id, "created_at": _iso(entry.created_at), "level": entry.level,
            "source": entry.source, "message": entry.message,
            "experiment_id": entry.experiment_id, "session_id": entry.session_id}
