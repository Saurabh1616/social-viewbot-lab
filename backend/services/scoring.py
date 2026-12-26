"""Connects stored sessions to the detection package."""

from __future__ import annotations

from dataclasses import asdict
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.models import StoredSetting, TrafficSession
from detection import DEFAULT_CONFIG, DetectionConfig, SessionFeatures, score_cohort

SETTINGS_KEY = "detection"
FINISHED = ("completed", "stopped")
# Manual visits have no experiment, so they are batched by arrival time.
MANUAL_WINDOW = timedelta(minutes=10)


def load_config(db: Session) -> DetectionConfig:
    stored = db.get(StoredSetting, SETTINGS_KEY)
    return DetectionConfig(**stored.value) if stored else DEFAULT_CONFIG


def config_to_json(config: DetectionConfig) -> dict:
    return {"weights": dict(config.weights), "review_threshold": config.review_threshold,
            "suspicious_threshold": config.suspicious_threshold}


def save_config(db: Session, config: DetectionConfig) -> None:
    db.merge(StoredSetting(key=SETTINGS_KEY, value=config_to_json(config)))


def reset_config(db: Session) -> None:
    stored = db.get(StoredSetting, SETTINGS_KEY)
    if stored:
        db.delete(stored)


def to_features(row: TrafficSession) -> SessionFeatures:
    return SessionFeatures(
        session_id=row.id, platform=row.platform, video_id=row.video_id,
        started_at=row.started_at.timestamp() if row.started_at else 0,
        duration_ms=row.duration_ms, watch_ms=row.watch_ms, user_agent=row.user_agent,
        viewport=row.viewport, page_loads=row.page_loads,
        trusted_interactions=row.trusted_interactions,
        synthetic_interactions=row.synthetic_interactions,
        sequence=tuple((kind, t) for kind, t in row.sequence or ()),
    )


def _apply(rows: list[TrafficSession], cohort: list[TrafficSession], config: DetectionConfig) -> None:
    results = score_cohort([to_features(r) for r in cohort], config, only={r.id for r in rows})
    for row in rows:
        result = results[row.id]
        row.score, row.verdict = result.score, result.verdict
        row.signals = [asdict(c) for c in result.signals]


def _finished():
    return select(TrafficSession).where(
        TrafficSession.status.in_(FINISHED), TrafficSession.started_at.is_not(None)
    )


def score_batch_of(db: Session, row: TrafficSession) -> None:
    """Rescore the batch a finished session belongs to."""
    if row.started_at is None:
        return
    query = _finished()
    if row.experiment_id is not None:
        query = query.where(TrafficSession.experiment_id == row.experiment_id)
        cohort = list(db.scalars(query))
        _apply(cohort, cohort, load_config(db))
    else:
        _score_manual(db, row, load_config(db))


def _score_manual(db: Session, row: TrafficSession, config: DetectionConfig) -> None:
    cohort = list(db.scalars(_finished().where(
        TrafficSession.experiment_id.is_(None),
        TrafficSession.started_at.between(row.started_at - MANUAL_WINDOW,
                                          row.started_at + MANUAL_WINDOW),
    )))
    _apply([row], cohort, config)


def rescore_everything(db: Session) -> int:
    """Apply the current settings to every finished session."""
    config = load_config(db)
    for (experiment_id,) in db.execute(
        select(TrafficSession.experiment_id).where(TrafficSession.experiment_id.is_not(None)).distinct()
    ).all():
        cohort = list(db.scalars(_finished().where(TrafficSession.experiment_id == experiment_id)))
        _apply(cohort, cohort, config)
    for row in db.scalars(_finished().where(TrafficSession.experiment_id.is_(None))).all():
        _score_manual(db, row, config)
    db.flush()
    return db.scalar(select(func.count()).select_from(TrafficSession)
                     .where(TrafficSession.score.is_not(None))) or 0
