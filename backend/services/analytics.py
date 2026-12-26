"""Aggregations behind the dashboard. Small enough data to aggregate in Python."""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from statistics import fmean, median, pstdev

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from automation.profiles import AUTOMATED, HUMAN_LIKE, PROFILES
from backend.db.models import SessionEvent, TrafficSession
from backend.schemas import SessionFilter
from detection import SIGNALS

TYPES = (HUMAN_LIKE, AUTOMATED, "manual")
BUCKETS_S = (5, 10, 30, 60, 300, 900, 3600, 6 * 3600, 86400, 7 * 86400, 30 * 86400)
MAX_BUCKETS = 48


def filtered(f: SessionFilter) -> Select[tuple[TrafficSession]]:
    query = select(TrafficSession).where(TrafficSession.started_at.is_not(None))
    if f.platform:
        query = query.where(TrafficSession.platform == f.platform)
    if f.session_type:
        query = query.where(TrafficSession.session_type == f.session_type)
    if f.verdict:
        query = query.where(TrafficSession.verdict == f.verdict)
    if f.date_from:
        query = query.where(TrafficSession.started_at >= f.date_from)
    if f.date_to:
        query = query.where(TrafficSession.started_at <= f.date_to)
    if f.experiment_id is not None:
        query = query.where(TrafficSession.experiment_id == f.experiment_id)
    return query


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def accuracy(rows: Iterable[TrafficSession]) -> dict:
    """Compare verdicts with ground truth. Manual visits have none and are left out."""
    tp = fp = tn = fn = 0
    for r in rows:
        if r.verdict is None or r.session_type == "manual":
            continue
        flagged = r.verdict == "suspicious"
        if r.session_type == AUTOMATED:
            tp, fn = tp + flagged, fn + (not flagged)
        else:
            fp, tn = fp + flagged, tn + (not flagged)
    return {
        "labelled": tp + fp + tn + fn,
        "true_positive": tp, "false_positive": fp, "true_negative": tn, "false_negative": fn,
        "accuracy": _ratio(tp + tn, tp + fp + tn + fn),
        "precision": _ratio(tp, tp + fp), "recall": _ratio(tp, tp + fn),
        "false_positive_rate": _ratio(fp, fp + tn),
    }


def overview(rows: Sequence[TrafficSession]) -> dict:
    counted = [r for r in rows if r.counted_view]
    return {
        "total_sessions": len(rows),
        "total_plays": sum(r.play_count for r in rows),
        "counted_views": len(counted),
        "verified_views": sum(r.verdict != "suspicious" for r in counted),
        "by_type": {t: sum(r.session_type == t for r in rows) for t in TYPES},
        "by_verdict": {v: sum(r.verdict == v for r in rows)
                       for v in ("human", "review", "suspicious")},
        "unscored": sum(r.verdict is None for r in rows),
        "active": sum(r.status == "active" for r in rows),
        "avg_watch_ms": round(fmean(r.watch_ms for r in rows)) if rows else None,
        "detection": accuracy(rows),
    }


def timeseries(rows: Sequence[TrafficSession]) -> dict:
    """Sessions started and sessions open per time bucket, gaps included as zero."""
    if not rows:
        return {"bucket_seconds": None, "points": []}
    starts = [r.started_at.timestamp() for r in rows]
    ends = [max(s, (r.ended_at or r.last_seen_at or r.started_at).timestamp())
            for r, s in zip(rows, starts, strict=True)]
    span = max(ends) - min(starts)
    size = next((b for b in BUCKETS_S if span / b < MAX_BUCKETS), None) or (
        int(span // MAX_BUCKETS // 86400 + 1) * 86400
    )
    first = int(min(starts) // size)
    points = [
        {"t": datetime.fromtimestamp(i * size, UTC).isoformat(), **dict.fromkeys(TYPES, 0),
         "suspicious": 0, "watch_ms": 0, "open": 0}
        for i in range(first, int(max(ends) // size) + 1)
    ]
    for r, start, end in zip(rows, starts, ends, strict=True):
        point = points[int(start // size) - first]
        point[r.session_type] += 1
        point["suspicious"] += r.verdict == "suspicious"
        point["watch_ms"] += r.watch_ms
        for i in range(int(start // size) - first, int(end // size) - first + 1):
            points[i]["open"] += 1
    return {"bucket_seconds": size, "points": points}


def _histogram(rows: Sequence[TrafficSession], edges: Sequence[float], value) -> list[dict]:
    bins = [{"from": a, "to": b, **dict.fromkeys(TYPES, 0)}
            for a, b in zip(edges, edges[1:], strict=False)]
    for r in rows:
        v = value(r)
        if v is not None:
            bins[min(max(bisect_right(edges, v) - 1, 0), len(bins) - 1)][r.session_type] += 1
    return bins


def _summary(rows: Sequence[TrafficSession]) -> dict | None:
    if not rows:
        return None
    watch = [r.watch_ms for r in rows]
    scores = [r.score for r in rows if r.score is not None]
    mean = fmean(watch)
    return {
        "sessions": len(rows),
        "avg_watch_ms": round(mean),
        "median_watch_ms": round(median(watch)),
        "watch_variation": round(pstdev(watch) / mean, 4) if mean else None,
        "avg_interactions": round(fmean(r.trusted_interactions for r in rows), 2),
        "no_interaction_share": _ratio(sum(r.trusted_interactions == 0 for r in rows), len(rows)),
        "avg_page_loads": round(fmean(r.page_loads for r in rows), 2),
        "user_agents": len({r.user_agent for r in rows}),
        "avg_score": round(fmean(scores), 4) if scores else None,
        "suspicious_share": _ratio(sum(r.verdict == "suspicious" for r in rows), len(scores)),
    }


def comparison(rows: Sequence[TrafficSession]) -> dict:
    longest = max((r.watch_ms for r in rows), default=0) / 1000
    step = next(s for s in (1, 2, 5, 10, 30, 60, 600, 86400) if longest / s <= 14)
    edges = [i * step for i in range(max(2, int(longest // step) + 2))]
    return {
        "by_type": {t: _summary([r for r in rows if r.session_type == t]) for t in TYPES},
        "watch_histogram": _histogram(rows, edges, lambda r: r.watch_ms / 1000),
        "score_histogram": _histogram(rows, [i / 10 for i in range(11)], lambda r: r.score),
    }


def signals(rows: Sequence[TrafficSession]) -> dict:
    scored = [r for r in rows if r.score is not None]
    fired: dict[str, dict[str, int]] = defaultdict(lambda: dict.fromkeys(TYPES, 0))
    for r in scored:
        for signal in r.signals or ():
            fired[signal["key"]][r.session_type] += 1
    profiles = []
    for profile in PROFILES.values():
        group = [r for r in scored if r.profile == profile.id]
        if group:
            profiles.append({
                "id": profile.id, "label": profile.label, "kind": profile.kind,
                "sessions": len(group),
                "suspicious": sum(r.verdict == "suspicious" for r in group),
                "review": sum(r.verdict == "review" for r in group),
                "avg_score": round(fmean(r.score for r in group), 4),
            })
    return {
        "scored": len(scored),
        "signals": [{"key": s.key, "label": s.label, "description": s.description,
                     "fired": sum(fired[s.key].values()), "by_type": fired[s.key]} for s in SIGNALS],
        "profiles": profiles,
    }


def _percentile(values: list[int], q: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def performance(rows: Sequence[TrafficSession], active_seconds: float) -> dict:
    loads = [r.page_load_ms for r in rows if r.page_load_ms is not None]
    frames = [r.first_frame_ms for r in rows if r.first_frame_ms is not None]
    done = sum(r.status == "completed" for r in rows)
    tried = sum(r.status in {"completed", "failed"} for r in rows)
    return {
        "page_load_ms_median": _percentile(loads, 0.5), "page_load_ms_p95": _percentile(loads, 0.95),
        "first_frame_ms_median": _percentile(frames, 0.5), "first_frame_ms_p95": _percentile(frames, 0.95),
        "sessions_per_minute": round(done / active_seconds * 60, 1) if active_seconds > 0 else None,
        "error_rate": _ratio(tried - done, tried),
    }


def tracks(db: Session, f: SessionFilter, limit: int) -> list[dict]:
    """The latest sessions with their events, for the session timeline."""
    rows = db.scalars(filtered(f).order_by(TrafficSession.started_at.desc()).limit(limit)).all()
    marks: dict[str, list] = defaultdict(list)
    for sid, kind, t in db.execute(
        select(SessionEvent.session_id, SessionEvent.type, SessionEvent.t_ms)
        .where(SessionEvent.session_id.in_([r.id for r in rows])).order_by(SessionEvent.t_ms)
    ):
        if kind not in {"first_frame", "visible", "hidden"}:
            marks[sid].append([kind, t])
    return [{
        "id": r.id, "session_type": r.session_type, "profile": r.profile, "verdict": r.verdict,
        "score": r.score, "status": r.status, "started_at": r.started_at.isoformat(),
        "duration_ms": r.duration_ms, "watch_ms": r.watch_ms, "events": marks[r.id],
    } for r in rows]
