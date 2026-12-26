"""CSV export."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator

from backend.db.models import TrafficSession
from backend.services.serialise import session_row

COLUMNS = (
    "session_id", "experiment_id", "platform", "video_id", "session_type", "profile", "status",
    "started_at", "ended_at", "duration_s", "watch_s", "page_loads", "plays", "events",
    "real_interactions", "scripted_interactions", "counted_view", "page_load_ms",
    "first_frame_ms", "user_agent", "viewport", "score", "verdict", "signals",
)


def _safe(value: object) -> object:
    """Stop spreadsheets from running text as a formula."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return "" if value is None else value


def _values(r: TrafficSession) -> tuple:
    j = session_row(r)
    return (
        r.id, r.experiment_id, r.platform, r.video_id, r.session_type, r.profile, r.status,
        j["started_at"], j["ended_at"], round(r.duration_ms / 1000, 2), round(r.watch_ms / 1000, 2),
        r.page_loads, r.play_count, r.event_count, r.trusted_interactions,
        r.synthetic_interactions, "yes" if r.counted_view else "no", r.page_load_ms,
        r.first_frame_ms, r.user_agent, r.viewport, r.score, r.verdict,
        "; ".join(f"{s['label']} ({s['contribution']:.2f})" for s in r.signals or ()),
    )


def sessions_csv(rows: Iterable[TrafficSession]) -> Iterator[str]:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(COLUMNS)
    for row in rows:
        writer.writerow([_safe(v) for v in _values(row)])
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
    yield buffer.getvalue()
