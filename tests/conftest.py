from __future__ import annotations

import socket
import threading
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from backend.config import LabSettings
from backend.db.models import Experiment, SessionEvent, TrafficSession
from backend.main import create_app
from backend.services.tracking import finish_session

T0 = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def make_settings(tmp_path, port: int = 8000) -> LabSettings:
    return LabSettings(_env_file=None, database_path=tmp_path / "lab.db",
                       target_url=f"http://127.0.0.1:{port}")


@pytest.fixture
def app(tmp_path):
    return create_app(make_settings(tmp_path), dist=tmp_path / "no-dist")


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def add_session(app):
    """Store a finished session without a browser."""

    def add(*, at: float = 0, kind="human_like", platform="reels", watch_ms=5000, ua="UA",
            events=(("play", 0, None), ("pointer", 900, True)), experiment_id=None, **extra) -> str:
        started = T0 + timedelta(seconds=at)
        ended = started + timedelta(milliseconds=watch_ms + 200)
        with app.state.db.session() as db:
            row = TrafficSession(
                platform=platform,
                video_id="reel-spiral" if platform == "reels" else "video-life",
                session_type=kind, status="active", started_at=started, last_seen_at=ended,
                user_agent=ua, viewport="1280x720", watch_ms=watch_ms, page_loads=1, play_count=1,
                trusted_interactions=sum(t is True for *_, t in events),
                synthetic_interactions=sum(t is False for *_, t in events),
                counted_view=watch_ms >= 1000, experiment_id=experiment_id, event_count=len(events),
            )
            for name, value in extra.items():
                setattr(row, name, value)
            db.add(row)
            db.flush()
            db.add_all(SessionEvent(session_id=row.id, type=k, t_ms=t, trusted=tr)
                       for k, t, tr in events)
            finish_session(db, row, "completed")
            row.ended_at = ended
            return row.id

    return add


@pytest.fixture
def add_experiment(app):
    def add(status="completed", **extra) -> int:
        with app.state.db.session() as db:
            e = Experiment(name="Stored", platform="both", status=status, config={}, **extra)
            db.add(e)
            db.flush()
            return e.id

    return add


@pytest.fixture
def live(tmp_path):
    """The real app on a free port, for browser tests."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app = create_app(make_settings(tmp_path, port), dist=tmp_path / "no-dist")
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.02)
    assert server.started
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=20) as c:
        c.app = app
        yield c
    server.should_exit = True
    thread.join(20)


def wait_for(check, timeout: float = 45, every: float = 0.1):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if (value := check()):
            return value
        time.sleep(every)
    raise AssertionError("Timed out")
