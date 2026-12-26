import csv
import io
from datetime import timedelta

import pytest

from backend.db.models import Experiment, TrafficSession, utcnow
from backend.services.tracking import close_stale_manual_sessions
from tests.conftest import T0


def open_session(client, **kw):
    body = {"platform": "reels", "video_id": "reel-spiral", "viewport": "800x600", **kw}
    return client.post("/mock/api/sessions", json=body)


def send(client, sid, **kw):
    return client.post(f"/mock/api/sessions/{sid}/events", json=kw)


class TestMockPlatform:
    @pytest.mark.parametrize("path", ["/mock/reels/reel-cells", "/mock/watch/video-life"])
    def test_pages_render(self, client, path):
        html = client.get(path).text
        assert "Local mock platform" in html and "<video" in html and "$" not in html

    def test_wrong_platform_or_unknown_video(self, client):
        assert client.get("/mock/reels/video-life").status_code == 404
        assert open_session(client, video_id="nope").status_code == 404

    def test_clips_support_seeking(self, client):
        r = client.get("/mock/media/reel-spiral.webm", headers={"Range": "bytes=0-99"})
        assert r.status_code == 206 and len(r.content) == 100

    def test_manual_session_lifecycle(self, client, app):
        sid = open_session(client).json()["id"]
        with app.state.db.session() as db:  # pretend the tab has been open for 5 s
            db.get(TrafficSession, sid).started_at = utcnow() - timedelta(seconds=5)
        events = [{"type": "play", "t_ms": 10}, {"type": "pointer", "t_ms": 500, "trusted": True},
                  {"type": "click", "t_ms": 700, "trusted": False}]
        assert send(client, sid, events=events, watch_ms=4000, first_frame_ms=80).status_code == 200
        assert client.get("/mock/api/videos/reel-spiral/views").json() == {"views": 1}
        send(client, sid, watch_ms=4200, first_frame_ms=80, ended=True)
        s = client.get(f"/api/sessions/{sid}").json()
        assert (s["session_type"], s["status"], s["play_count"]) == ("manual", "completed", 1)
        assert (s["trusted_interactions"], s["synthetic_interactions"]) == (1, 1)
        assert s["watch_ms"] == 4200 and s["verdict"] == "human" and len(s["events"]) == 3
        assert send(client, sid, watch_ms=9999).status_code == 409

    def test_watch_time_cannot_exceed_time_on_page(self, client):
        sid = open_session(client).json()["id"]
        assert send(client, sid, watch_ms=3_600_000).json()["watch_ms"] < 5000

    def test_bad_tokens_and_events(self, client):
        assert open_session(client, token="missing").status_code == 404
        assert send(client, "missing", watch_ms=1).status_code == 404
        sid = open_session(client).json()["id"]
        assert send(client, sid, events=[{"type": "hack", "t_ms": 1}]).status_code == 422
        assert send(client, sid, events=[{"type": "play", "t_ms": 1}] * 201).status_code == 422

    def test_abandoned_sessions_are_closed(self, client, app):
        sid = open_session(client).json()["id"]
        with app.state.db.session() as db:
            db.get(TrafficSession, sid).last_seen_at = utcnow() - timedelta(minutes=2)
        with app.state.db.session() as db:
            assert close_stale_manual_sessions(db) == 1
        assert client.get(f"/api/sessions/{sid}").json()["status"] == "completed"


class TestAnalytics:
    def test_empty_database(self, client):
        for name in ("overview", "timeseries", "comparison", "signals", "tracks"):
            assert client.get(f"/api/analytics/{name}").status_code == 200
        assert client.get("/api/analytics/overview").json()["detection"]["accuracy"] is None

    def test_accuracy_counts_labelled_sessions_only(self, client, add_session, add_experiment):
        e = add_experiment()
        for i in range(6):
            add_session(at=i * 2, kind="automated", ua="Bot", events=(("play", 0, None),), experiment_id=e)
        for i, t in enumerate((3, 5, 11, 14)):
            add_session(at=t, ua=f"Person {i}", watch_ms=3000 + i * 1500, experiment_id=e,
                        events=(("play", 0, None), ("pointer", 500 + 800 * i, True)))
        add_session(at=400, kind="manual", ua="Me")
        o = client.get("/api/analytics/overview").json()
        assert o["total_sessions"] == 11 and o["by_type"]["manual"] == 1
        assert o["detection"]["labelled"] == 10 and o["detection"]["accuracy"] == 1
        assert o["counted_views"] == 11 and o["verified_views"] == 5

    def test_filters(self, client, add_session):
        add_session(at=0)
        add_session(at=100, platform="video", kind="automated", ua="HeadlessChrome",
                    events=(("play", 0, None),))
        total = lambda **p: client.get("/api/sessions", params=p).json()["total"]  # noqa: E731
        assert total() == 2
        assert total(platform="video") == total(session_type="automated") == 1
        assert total(verdict="human") == total(verdict="suspicious") == 1
        assert total(date_from=(T0 + timedelta(seconds=50)).isoformat()) == 1
        assert total(date_to=(T0 + timedelta(seconds=50)).isoformat(), platform="video") == 0
        assert client.get("/api/sessions?platform=tiktok").status_code == 422
        assert client.get("/api/sessions?date_from=2026-02-01&date_to=2026-01-01").status_code == 422

    def test_timeseries_is_complete_and_gap_free(self, client, add_session):
        for at in (0, 30, 3000):
            add_session(at=at)
        points = client.get("/api/analytics/timeseries").json()["points"]
        assert sum(p["human_like"] for p in points) == 3
        assert any(p["open"] == 0 for p in points) and len(points) <= 60

    def test_histograms_hold_every_session(self, client, add_session):
        for ms in (0, 999, 5000, 38_000):
            add_session(watch_ms=ms)
        c = client.get("/api/analytics/comparison").json()
        assert sum(b["human_like"] for b in c["watch_histogram"]) == 4
        assert sum(b["human_like"] for b in c["score_histogram"]) == 4


class TestCsv:
    def test_export_matches_filters(self, client, add_session):
        add_session()
        add_session(at=5, platform="video")
        r = client.get("/api/sessions.csv?platform=video")
        rows = list(csv.DictReader(io.StringIO(r.text)))
        assert r.headers["content-type"].startswith("text/csv")
        assert "attachment" in r.headers["content-disposition"]
        assert len(rows) == 1 and rows[0]["platform"] == "video" and rows[0]["watch_s"] == "5.0"

    def test_empty_export_has_a_header(self, client):
        assert client.get("/api/sessions.csv").text.startswith("session_id,")

    def test_formulas_and_quotes_are_neutralised(self, client, add_session):
        add_session(ua='=HYPERLINK("http://x","a,b")')
        row = next(csv.DictReader(io.StringIO(client.get("/api/sessions.csv").text)))
        assert row["user_agent"] == '\'=HYPERLINK("http://x","a,b")'


class TestSettingsAndData:
    def test_changing_weights_rescores_stored_sessions(self, client, add_session):
        sid = add_session(events=(("play", 0, None),))
        verdict = lambda: client.get(f"/api/sessions/{sid}").json()["verdict"]  # noqa: E731
        assert verdict() == "review"
        s = client.get("/api/settings/detection").json()
        body = {"weights": {**s["weights"], "missing_interaction": 0.9},
                "review_threshold": 0.3, "suspicious_threshold": 0.6}
        assert client.put("/api/settings/detection", json=body).json()["rescored"] == 1
        assert verdict() == "suspicious"
        client.delete("/api/settings/detection")
        assert verdict() == "review"

    def test_invalid_settings(self, client):
        s = client.get("/api/settings/detection").json()
        bad = {"weights": s["weights"], "review_threshold": 0.8, "suspicious_threshold": 0.6}
        assert client.put("/api/settings/detection", json=bad).status_code == 422
        assert client.put("/api/settings/detection", json={**bad, "weights": {}}).status_code == 422

    def test_clear_data(self, client, add_session, add_experiment):
        add_session(experiment_id=add_experiment())
        assert client.delete("/api/data").status_code == 204
        assert client.get("/api/sessions").json()["total"] == 0
        assert client.get("/api/experiments").json() == []


class TestExperimentsApi:
    def test_missing_and_finished_experiments(self, client, add_experiment):
        assert client.get("/api/experiments/99").status_code == 404
        assert client.post("/api/experiments/99/stop").status_code == 404
        e = add_experiment()
        assert client.post(f"/api/experiments/{e}/pause").status_code == 409
        assert client.post(f"/api/experiments/{e}/explode").status_code == 404

    def test_delete_removes_sessions(self, client, add_session, add_experiment):
        e = add_experiment()
        add_session(experiment_id=e)
        assert client.delete(f"/api/experiments/{e}").status_code == 204
        assert client.get("/api/sessions").json()["total"] == 0

    def test_live_experiments_cannot_be_deleted(self, client, add_experiment):
        assert client.delete(f"/api/experiments/{add_experiment('running')}").status_code == 409

    def test_unfinished_experiments_are_closed_after_a_restart(self, app, client, add_experiment):
        e = add_experiment("running")
        with app.state.db.session() as db:
            db.add(TrafficSession(experiment_id=e, platform="reels", video_id="reel-spiral",
                                  session_type="automated"))
        app.state.manager.recover()
        body = client.get(f"/api/experiments/{e}").json()
        assert body["status"] == "interrupted" and body["progress"]["skipped"] == 1

    def test_failure_is_reported_and_logged(self, app, client):
        """Nothing listens on the target port, so the run must fail visibly."""
        app.state.settings.target_url = "http://127.0.0.1:1"
        e = client.post("/api/experiments", json={"name": "Broken", "session_count": 3}).json()["id"]
        app.state.manager._current.thread.join(20)
        body = client.get(f"/api/experiments/{e}").json()
        assert body["status"] == "failed" and "No mock platform answered" in body["note"]
        assert body["progress"]["skipped"] == 3
        assert client.get("/api/logs?level=error").json()["total"] == 1


def test_foreign_host_header_is_refused(client):
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400


def test_unexpected_errors_are_logged(tmp_path, app, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr("backend.services.analytics.overview", lambda rows: 1 / 0)
    with TestClient(app, raise_server_exceptions=False) as c:
        assert c.get("/api/analytics/overview").status_code == 500
        assert "ZeroDivisionError" in c.get("/api/logs").json()["items"][0]["message"]


def test_naive_datetimes_are_rejected():
    from datetime import datetime

    with pytest.raises(ValueError):
        Experiment.__table__.c.created_at.type.process_bind_param(datetime(2026, 1, 1), None)
