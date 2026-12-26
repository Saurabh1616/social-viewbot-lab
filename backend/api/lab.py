"""Detection settings, the log and data management."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import delete, func, select

from backend.api.deps import Db, Log, Manager
from backend.db.models import Experiment, LogEntry, SessionEvent, TrafficSession
from backend.schemas import DetectionSettings
from backend.services import scoring
from backend.services.serialise import log_row
from detection import DEFAULT_CONFIG, SIGNALS, DetectionConfig

router = APIRouter(prefix="/api", tags=["lab"])


def _settings(db: Db) -> dict:
    return {
        **scoring.config_to_json(scoring.load_config(db)),
        "defaults": scoring.config_to_json(DEFAULT_CONFIG),
        "signals": [{"key": s.key, "label": s.label, "description": s.description} for s in SIGNALS],
    }


@router.get("/health")
def health(request: Request, manager: Manager) -> dict:
    settings = request.app.state.settings
    return {"status": "ok", "target": settings.target_url, "database": str(settings.database_file),
            "headless": settings.headless, "experiment_running": manager.is_running()}


@router.get("/settings/detection")
def get_detection(db: Db) -> dict:
    return _settings(db)


@router.put("/settings/detection")
def put_detection(body: DetectionSettings, db: Db, log: Log) -> dict:
    scoring.save_config(db, DetectionConfig(**body.model_dump()))
    db.flush()
    rescored = scoring.rescore_everything(db)
    db.commit()
    log.write("info", "api", f"Detection settings changed. Rescored {rescored} sessions.")
    return {**_settings(db), "rescored": rescored}


@router.delete("/settings/detection")
def reset_detection(db: Db, log: Log) -> dict:
    scoring.reset_config(db)
    db.flush()
    rescored = scoring.rescore_everything(db)
    db.commit()
    log.write("info", "api", f"Detection settings reset. Rescored {rescored} sessions.")
    return {**_settings(db), "rescored": rescored}


@router.get("/logs")
def logs(
    db: Db, level: Literal["info", "warning", "error"] | None = None,
    experiment_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100, offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    query = select(LogEntry)
    if level:
        query = query.where(LogEntry.level == level)
    if experiment_id is not None:
        query = query.where(LogEntry.experiment_id == experiment_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(LogEntry.id.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [log_row(r) for r in rows]}


@router.delete("/data", status_code=204)
def clear_data(db: Db, manager: Manager) -> Response:
    """Remove every experiment, session and log entry. Settings are kept."""
    if manager.is_running():
        raise HTTPException(409, "Stop the running experiment before clearing data")
    for table in (SessionEvent, TrafficSession, Experiment, LogEntry):
        db.execute(delete(table))
    return Response(status_code=204)
