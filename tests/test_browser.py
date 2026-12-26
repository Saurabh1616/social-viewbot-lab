"""End-to-end runs: real Chromium against a real local server."""

import asyncio
import csv
import io

import pytest
from playwright.async_api import async_playwright
from playwright.sync_api import sync_playwright

from automation.planner import SessionPlan
from automation.runner import BrowserMissing, Controls, ExperimentRunner, PlannedSession
from tests.conftest import wait_for

pytestmark = pytest.mark.browser


def start(live, **kw) -> int:
    body = {"name": "Browser test", "session_count": 8, "concurrency": 4, "min_watch_s": 1,
            "max_watch_s": 3, "seed": 5, **kw}
    r = live.post("/api/experiments", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def experiment(live, eid):
    return live.get(f"/api/experiments/{eid}").json()


def finished(live, eid):
    return wait_for(lambda: (e := experiment(live, eid))["finished_at"] and e)


def test_full_experiment(live):
    eid = start(live)
    e = finished(live, eid)
    assert e["status"] == "completed" and e["progress"]["completed"] == 8
    assert e["results"]["detection"]["labelled"] == 8
    assert e["performance"]["page_load_ms_median"] > 0 and e["performance"]["error_rate"] == 0

    items = live.get("/api/sessions", params={"experiment_id": eid}).json()["items"]
    by_profile = {s["profile"]: s for s in items}
    assert len(by_profile) == 8
    assert by_profile["engaged_viewer"]["trusted_interactions"] > 0
    for quiet in ("background_viewer", "fixed_timer", "rotating_script", "page_refresher"):
        assert by_profile[quiet]["trusted_interactions"] == 0, quiet
    clicker = by_profile["synthetic_clicker"]
    assert (clicker["trusted_interactions"], clicker["synthetic_interactions"]) == (0, 3)
    assert by_profile["page_refresher"]["page_loads"] == by_profile["page_refresher"]["play_count"] == 4

    detail = live.get(f"/api/sessions/{by_profile['fixed_timer']['id']}").json()
    assert "HeadlessChrome" in detail["user_agent"]
    assert abs(detail["watch_ms"] - 1800) < 700

    rows = list(csv.DictReader(io.StringIO(live.get(f"/api/sessions.csv?experiment_id={eid}").text)))
    assert len(rows) == 8
    assert live.get("/api/logs?level=error").json()["total"] == 0


def test_pause_resume_and_stop(live):
    eid = start(live, session_count=40, concurrency=2)
    wait_for(lambda: experiment(live, eid)["progress"]["active"])
    assert live.post("/api/experiments", json={"name": "Second"}).status_code == 409
    assert live.delete("/api/data").status_code == 409

    assert live.post(f"/api/experiments/{eid}/pause").status_code == 202
    e = wait_for(lambda: (e := experiment(live, eid))["progress"]["active"] == 0 and e)
    assert e["status"] == "paused"
    asyncio.run(asyncio.sleep(1))
    later = experiment(live, eid)
    assert later["progress"] == e["progress"], "sessions started while paused"

    assert later["active_seconds"] == e["active_seconds"], "the clock ran while paused"

    live.post(f"/api/experiments/{eid}/resume")
    wait_for(lambda: experiment(live, eid)["progress"]["active"])
    wait_for(lambda: experiment(live, eid)["active_seconds"] > later["active_seconds"] + 0.9, 10)
    assert live.post(f"/api/experiments/{eid}/stop").status_code == 202
    e = finished(live, eid)
    assert e["status"] == "stopped"
    assert e["progress"]["planned"] == e["progress"]["active"] == 0
    assert e["progress"]["skipped"] > 0


def test_time_limit_skips_the_rest(live):
    e = finished(live, start(live, session_count=60, concurrency=1, max_duration_s=10))
    assert e["status"] == "completed" and "time limit" in e["note"]
    assert e["progress"]["skipped"] > 30


@pytest.mark.parametrize(("path", "platform"), [
    ("/mock/reels/reel-spiral", "reels"), ("/mock/watch/video-life", "video")])
def test_manual_viewing(live, path, platform):
    base = str(live.base_url).rstrip("/")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base + path)
        page.wait_for_function("() => window.labTracker.playing")
        page.mouse.move(50, 50)
        page.mouse.move(200, 300, steps=5)
        page.wait_for_timeout(700)
        page.click("#play-toggle")
        page.wait_for_function("() => document.querySelector('video').paused")
        page.keyboard.press("Escape")
        page.goto("about:blank")  # leaving the page ends the session
        s = wait_for(lambda: next((s for s in live.get("/api/sessions").json()["items"]
                                   if s["status"] == "completed"), None), 10)
        browser.close()
    assert errors == []
    assert s["session_type"] == "manual" and s["platform"] == platform
    assert s["trusted_interactions"] >= 3 and s["watch_ms"] > 500


class RecordingSink:
    def __init__(self):
        self.logs, self.finished = [], []

    def session_finished(self, session_id, status, error):
        self.finished.append((session_id, status, error))

    def state_changed(self, status, active_seconds): ...

    def log(self, level, source, message, session_id=None):
        self.logs.append(message)


def make_runner(live, sink, *sessions, **kw):
    return ExperimentRunner(target_url=str(live.base_url), sessions=sessions, concurrency=1,
                            max_duration_s=60, sink=sink, controls=Controls(), **kw)


def test_contexts_are_isolated_and_cannot_leave_the_lab(live):
    sink = RecordingSink()
    plan = SessionPlan(0, "skimmer", "human_like", "reels", "reel-spiral", 0, 1, "Test UA",
                       (640, 480), "de-DE")
    runner = make_runner(live, sink)

    async def scenario():
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            item = PlannedSession("x", plan)
            one, two = await runner._new_context(browser, item), await runner._new_context(browser, item)
            page = await one.new_page()
            await page.goto(f"{runner.origin}/mock/reels/reel-spiral")
            await page.evaluate("() => { document.cookie = 'a=1'; localStorage.b = 1 }")
            other = await two.new_page()
            await other.goto(f"{runner.origin}/mock/reels/reel-spiral")
            assert await other.evaluate("() => [document.cookie, localStorage.b ?? null]") == ["", None]
            assert await other.evaluate("() => [navigator.userAgent, navigator.language]") == ["Test UA", "de-DE"]
            outcome = await page.evaluate("() => fetch('https://example.com').then(() => 'ok', () => 'blocked')")
            await browser.close()
            return outcome

    assert asyncio.run(scenario()) == "blocked"
    assert any("Blocked a request to https://example.com" in m for m in sink.logs)


def test_a_broken_session_does_not_stop_the_run(live, monkeypatch):
    monkeypatch.setattr("automation.runner.PAGE_TIMEOUT_MS", 1500)
    sink = RecordingSink()
    plan = SessionPlan(0, "skimmer", "human_like", "reels", "does-not-exist", 0, 1, "UA", (640, 480), "en-US")
    status = asyncio.run(make_runner(live, sink, PlannedSession("a", plan), PlannedSession("b", plan)).run())
    assert status == "completed"
    assert [f[:2] for f in sink.finished] == [("a", "failed"), ("b", "failed")]
    assert any("Session failed" in m for m in sink.logs)


def test_missing_chromium_is_explained(live):
    with pytest.raises(BrowserMissing, match="playwright install chromium"):
        asyncio.run(make_runner(live, RecordingSink(), chromium_path="/nowhere/chrome").run())
