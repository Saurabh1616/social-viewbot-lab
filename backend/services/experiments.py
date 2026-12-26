"""Starts experiments and keeps their state in the database.

Playwright runs in its own thread with its own event loop. That keeps browser
work off the web server's loop and works on Windows, where the server may use a
loop that cannot start subprocesses.
"""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass

from sqlalchemy import select, update

from automation.planner import ExperimentSpec, build_plan
from automation.runner import Controls, ExperimentRunner, PlannedSession
from backend.config import LabSettings
from backend.db.models import Experiment, TrafficSession, new_id, utcnow
from backend.db.session import Database
from backend.schemas import ExperimentIn
from backend.services.logbook import Logbook
from backend.services.tracking import finish_session
from test_environment.catalog import videos_by_platform

LIVE = ("queued", "running", "paused", "stopping")


class ExperimentBusy(Exception):
    """Another experiment is already running."""


class ExperimentNotRunning(Exception):
    """The experiment is not in a state that allows this action."""


@dataclass
class _Current:
    experiment_id: int
    controls: Controls
    thread: threading.Thread


class _DatabaseSink:
    """Writes the runner's reports to the database."""

    def __init__(self, db: Database, logbook: Logbook, experiment_id: int):
        self._db, self._logbook, self._id = db, logbook, experiment_id
        self._lock = threading.Lock()  # one batch rescore at a time

    def session_finished(self, session_id: str, status: str, error: str | None) -> None:
        with self._lock, self._db.session() as s:
            row = s.get(TrafficSession, session_id)
            if row and row.status in {"planned", "active"}:
                finish_session(s, row, status, error)

    def state_changed(self, status: str, active_seconds: float) -> None:
        with self._db.session() as s:
            s.execute(update(Experiment).where(
                Experiment.id == self._id, Experiment.status != "stopping"
            ).values(status=status, active_seconds=active_seconds))

    def log(self, level: str, source: str, message: str, session_id: str | None = None) -> None:
        self._logbook.write(level, source, message, self._id, session_id)


class ExperimentManager:
    def __init__(self, db: Database, logbook: Logbook, settings: LabSettings):
        self._db, self._logbook, self._settings = db, logbook, settings
        self._lock = threading.Lock()
        self._current: _Current | None = None

    def recover(self) -> None:
        """Close experiments a previous process left unfinished."""
        with self._db.session() as s:
            stuck = s.scalars(select(Experiment).where(Experiment.status.in_(LIVE))).all()
            for experiment in stuck:
                experiment.status = "interrupted"
                experiment.finished_at = utcnow()
                experiment.note = "The server stopped while this experiment was running."
                for row in s.scalars(select(TrafficSession).where(
                    TrafficSession.experiment_id == experiment.id,
                    TrafficSession.status.in_(("planned", "active")),
                )).all():
                    finish_session(s, row, "stopped")

    def start(self, body: ExperimentIn) -> int:
        with self._lock:
            if self._current and self._current.thread.is_alive():
                raise ExperimentBusy("Another experiment is running. Stop it or wait for it to finish.")
            spec = ExperimentSpec(
                platform=body.platform, session_count=body.session_count,
                concurrency=body.concurrency, bot_percent=body.bot_percent,
                min_watch_s=body.min_watch_s, max_watch_s=body.max_watch_s,
                profiles=tuple(body.profiles), seed=body.seed,
            )
            planned = [PlannedSession(new_id(), p) for p in build_plan(spec, videos_by_platform())]
            with self._db.session() as s:
                experiment = Experiment(name=body.name, platform=body.platform,
                                        config=body.model_dump(exclude={"name"}))
                s.add(experiment)
                s.flush()
                experiment_id = experiment.id
                s.add_all(TrafficSession(
                    id=p.id, experiment_id=experiment_id, platform=p.plan.platform,
                    video_id=p.plan.video_id, session_type=p.plan.kind,
                    profile=p.plan.profile, plan=p.plan.to_json(),
                ) for p in planned)

            controls = Controls()
            thread = threading.Thread(target=self._run, args=(experiment_id, body, planned, controls),
                                      name=f"experiment-{experiment_id}", daemon=True)
            self._current = _Current(experiment_id, controls, thread)
            thread.start()
            return experiment_id

    def _run(self, experiment_id: int, body: ExperimentIn, planned: list[PlannedSession],
             controls: Controls) -> None:
        sink = _DatabaseSink(self._db, self._logbook, experiment_id)
        runner: ExperimentRunner | None = None
        note = None
        try:
            with self._db.session() as s:
                s.get_one(Experiment, experiment_id).started_at = utcnow()
            sink.log("info", "engine", f"Started “{body.name}” with {len(planned)} sessions.")
            runner = ExperimentRunner(
                target_url=self._settings.target_url, sessions=planned,
                concurrency=body.concurrency, max_duration_s=body.max_duration_s, sink=sink,
                controls=controls, headless=self._settings.headless,
                chromium_path=self._settings.chromium_path,
            )
            status = asyncio.run(runner.run())
            if runner.timed_out:
                note = "The time limit was reached, so the remaining sessions were skipped."
        except Exception as exc:
            status, note = "failed", str(exc).strip()[:500] or type(exc).__name__
            sink.log("error", "engine", f"Experiment failed: {note}")
        self._finalise(experiment_id, status, note, runner.active_seconds if runner else 0)

    def _finalise(self, experiment_id: int, status: str, note: str | None, active: float) -> None:
        with self._db.session() as s:
            for row in s.scalars(select(TrafficSession).where(
                TrafficSession.experiment_id == experiment_id,
                TrafficSession.status.in_(("planned", "active")),
            )).all():
                finish_session(s, row, "stopped")
            experiment = s.get_one(Experiment, experiment_id)
            experiment.status, experiment.note = status, note
            experiment.finished_at, experiment.active_seconds = utcnow(), active
        self._logbook.write("info", "engine", f"Experiment finished: {status}.", experiment_id)

    def _controls(self, experiment_id: int) -> Controls:
        current = self._current
        if not current or current.experiment_id != experiment_id or not current.thread.is_alive():
            raise ExperimentNotRunning("This experiment is not running.")
        if current.controls.stopped:
            raise ExperimentNotRunning("This experiment is already stopping.")
        return current.controls

    def pause(self, experiment_id: int) -> None:
        self._controls(experiment_id).pause()
        self._set_status(experiment_id, "paused")

    def resume(self, experiment_id: int) -> None:
        self._controls(experiment_id).resume()
        self._set_status(experiment_id, "running")

    def stop(self, experiment_id: int) -> None:
        # Mark first: the runner may finish the moment the switch is flipped.
        controls = self._controls(experiment_id)
        self._set_status(experiment_id, "stopping")
        controls.stop()

    def _set_status(self, experiment_id: int, status: str) -> None:
        with self._db.session() as s:
            s.execute(update(Experiment).where(
                Experiment.id == experiment_id, Experiment.status.in_(LIVE)
            ).values(status=status))

    def is_running(self) -> bool:
        return bool(self._current and self._current.thread.is_alive())

    def shutdown(self, timeout: float = 15) -> None:
        if self._current and self._current.thread.is_alive():
            self._current.controls.stop()
            self._current.thread.join(timeout)
