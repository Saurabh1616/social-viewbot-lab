from __future__ import annotations

from collections import Counter, defaultdict

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import func, select

from automation.profiles import PROFILES
from backend.api.deps import Db, Manager
from backend.db.models import Experiment, TrafficSession
from backend.schemas import LIMITS, ExperimentIn, SessionFilter
from backend.services import analytics
from backend.services.experiments import LIVE, ExperimentBusy, ExperimentNotRunning
from backend.services.serialise import experiment_row

router = APIRouter(prefix="/api/experiments", tags=["experiments"])


def _progress(db: Db, ids: list[int]) -> dict[int, Counter[str]]:
    counts: dict[int, Counter[str]] = defaultdict(Counter)
    for eid, status, n in db.execute(
        select(TrafficSession.experiment_id, TrafficSession.status, func.count())
        .where(TrafficSession.experiment_id.in_(ids))
        .group_by(TrafficSession.experiment_id, TrafficSession.status)
    ):
        counts[eid][status] = n
    return counts


def _get(db: Db, experiment_id: int) -> Experiment:
    experiment = db.get(Experiment, experiment_id)
    if not experiment:
        raise HTTPException(404, "Experiment not found")
    return experiment


def _with_results(db: Db, experiment: Experiment) -> dict:
    rows = db.scalars(analytics.filtered(SessionFilter(experiment_id=experiment.id))).all()
    return {
        **experiment_row(experiment, _progress(db, [experiment.id])[experiment.id]),
        "results": analytics.overview(rows),
        "performance": analytics.performance(rows, experiment.active_seconds),
    }


@router.get("/options")
def options() -> dict:
    return {
        "limits": {k: {"min": a, "max": b} for k, (a, b) in LIMITS.items()},
        "profiles": [{"id": p.id, "label": p.label, "kind": p.kind, "description": p.description}
                     for p in PROFILES.values()],
    }


@router.get("")
def list_experiments(db: Db) -> list[dict]:
    experiments = db.scalars(select(Experiment).order_by(Experiment.id.desc())).all()
    rows_by_experiment = defaultdict(list)
    for row in db.scalars(select(TrafficSession).where(
        TrafficSession.experiment_id.is_not(None), TrafficSession.started_at.is_not(None)
    )):
        rows_by_experiment[row.experiment_id].append(row)
    progress = _progress(db, [e.id for e in experiments])
    return [{**experiment_row(e, progress[e.id]),
             "results": analytics.overview(rows_by_experiment[e.id])} for e in experiments]


@router.post("", status_code=201)
def start_experiment(body: ExperimentIn, manager: Manager) -> dict:
    try:
        return {"id": manager.start(body)}
    except ExperimentBusy as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/live")
def live_experiment(db: Db) -> dict | None:
    experiment = db.scalar(select(Experiment).where(Experiment.status.in_(LIVE))
                           .order_by(Experiment.id.desc()))
    return _with_results(db, experiment) if experiment else None


@router.get("/{experiment_id}")
def get_experiment(experiment_id: int, db: Db) -> dict:
    return _with_results(db, _get(db, experiment_id))


@router.post("/{experiment_id}/{action}", status_code=202)
def control_experiment(experiment_id: int, action: str, db: Db, manager: Manager) -> dict:
    _get(db, experiment_id)
    actions = {"pause": manager.pause, "resume": manager.resume, "stop": manager.stop}
    if action not in actions:
        raise HTTPException(404, "Unknown action")
    try:
        actions[action](experiment_id)
    except ExperimentNotRunning as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": True}


@router.delete("/{experiment_id}", status_code=204)
def delete_experiment(experiment_id: int, db: Db) -> Response:
    experiment = _get(db, experiment_id)
    if experiment.status in LIVE:
        raise HTTPException(409, "Stop the experiment before deleting it")
    db.delete(experiment)
    return Response(status_code=204)
