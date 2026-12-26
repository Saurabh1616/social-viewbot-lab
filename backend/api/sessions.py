from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from backend.api.deps import Db, Filters
from backend.db.models import SessionEvent, TrafficSession
from backend.services.analytics import filtered
from backend.services.reports import sessions_csv
from backend.services.serialise import session_detail, session_row
from backend.services.tracking import view_counts
from test_environment.catalog import VIDEOS

router = APIRouter(prefix="/api", tags=["sessions"])

SORTS = {
    "started_at": TrafficSession.started_at, "score": TrafficSession.score,
    "watch_ms": TrafficSession.watch_ms,
}


@router.get("/videos")
def videos(db: Db) -> list[dict]:
    views = view_counts(db)
    return [{**v.to_json(), "views": views.get(v.id, 0)} for v in VIDEOS.values()]


@router.get("/sessions")
def list_sessions(
    db: Db, filters: Filters,
    limit: Annotated[int, Query(ge=1, le=200)] = 25, offset: Annotated[int, Query(ge=0)] = 0,
    sort: Literal["started_at", "score", "watch_ms"] = "started_at",
    order: Literal["asc", "desc"] = "desc",
) -> dict:
    query = filtered(filters)
    column = SORTS[sort]
    ordering = column.asc() if order == "asc" else column.desc()
    rows = db.scalars(query.order_by(ordering.nulls_last(), TrafficSession.id)
                      .limit(limit).offset(offset)).all()
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    return {"total": total, "items": [session_row(r) for r in rows]}


@router.get("/sessions.csv")
def export_sessions(db: Db, filters: Filters) -> StreamingResponse:
    # Read before responding: the database session closes when this returns.
    rows = db.scalars(filtered(filters).order_by(TrafficSession.started_at)).all()
    scope = f"experiment-{filters.experiment_id}" if filters.experiment_id is not None else "sessions"
    return StreamingResponse(
        sessions_csv(rows), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="viewbot-lab-{scope}.csv"'},
    )


@router.get("/sessions/{session_id}")
def get_session(session_id: str, db: Db) -> dict:
    row = db.get(TrafficSession, session_id)
    if row is None:
        raise HTTPException(404, "Session not found")
    events = db.scalars(select(SessionEvent).where(SessionEvent.session_id == session_id)
                        .order_by(SessionEvent.t_ms, SessionEvent.id)).all()
    return session_detail(row, list(events))
