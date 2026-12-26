"""Runs a session plan in isolated browser contexts against the mock platform."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from playwright.async_api import Browser, BrowserContext, Page, async_playwright
from playwright.async_api import Error as PlaywrightError

from automation.guard import CHROMIUM_ARGS, is_same_origin, require_loopback, verify_mock_platform
from automation.planner import Action, SessionPlan

TICK_S = 0.05
# How often progress is reported while nothing else changes.
REPORT_EVERY_S = 1.0
PAGE_TIMEOUT_MS = 15_000
# A session may overrun its plan by this much before it counts as hung.
SESSION_GRACE_S = 30


class BrowserMissing(RuntimeError):
    """Playwright has no Chromium to launch."""


class SessionSink(Protocol):
    """Where the runner reports. Implemented by the backend; faked in tests."""

    def session_finished(self, session_id: str, status: str, error: str | None) -> None: ...
    def state_changed(self, status: str, active_seconds: float) -> None: ...
    def log(self, level: str, source: str, message: str, session_id: str | None = None) -> None: ...


@dataclass(frozen=True, slots=True)
class PlannedSession:
    id: str
    plan: SessionPlan


class Controls:
    """Thread-safe pause and stop switches."""

    def __init__(self) -> None:
        self._paused = threading.Event()
        self._stopped = threading.Event()

    def pause(self) -> None:
        self._paused.set()

    def resume(self) -> None:
        self._paused.clear()

    def stop(self) -> None:
        self._stopped.set()

    @property
    def paused(self) -> bool:
        return self._paused.is_set()

    @property
    def stopped(self) -> bool:
        return self._stopped.is_set()


class ExperimentRunner:
    def __init__(self, *, target_url: str, sessions: Sequence[PlannedSession], concurrency: int,
                 max_duration_s: float, sink: SessionSink, controls: Controls,
                 headless: bool = True, chromium_path: str | None = None):
        self.origin = require_loopback(target_url)
        self.sessions = sorted(sessions, key=lambda s: s.plan.arrival_s)
        self.concurrency = concurrency
        self.max_duration_s = max_duration_s
        self.sink = sink
        self.controls = controls
        self.headless = headless
        self.chromium_path = chromium_path
        self.active_seconds = 0.0
        self.timed_out = False
        self._last_tick = 0.0

    async def run(self) -> str:
        """Run everything. Returns `completed` or `stopped`."""
        await asyncio.to_thread(verify_mock_platform, self.origin)
        async with async_playwright() as playwright:
            try:
                browser = await playwright.chromium.launch(
                    headless=self.headless, args=CHROMIUM_ARGS, executable_path=self.chromium_path
                )
            except PlaywrightError as exc:
                if "Executable doesn't exist" in str(exc) or "executable doesn't exist" in str(exc):
                    raise BrowserMissing(
                        "Chromium is not installed for this version of Playwright. "
                        "Run `playwright install chromium`, then start the experiment again."
                    ) from exc
                raise
            try:
                return await self._schedule(browser)
            finally:
                await browser.close()

    async def _schedule(self, browser: Browser) -> str:
        waiting = list(self.sessions)
        running: dict[asyncio.Task[None], PlannedSession] = {}
        reported: tuple[str, float] | None = None
        self._last_tick = time.monotonic()

        while waiting or running:
            self._advance_clock()
            if self.controls.stopped:
                break
            state = "paused" if self.controls.paused else "running"
            if (reported is None or state != reported[0]
                    or self.active_seconds - reported[1] >= REPORT_EVERY_S):
                reported = (state, self.active_seconds)
                await asyncio.to_thread(self.sink.state_changed, state, self.active_seconds)
            for task in [t for t in running if t.done()]:
                running.pop(task)
                task.result()
            if waiting and self.active_seconds >= self.max_duration_s:
                self.timed_out = True
                await self._skip(waiting)
                waiting = []
            while (waiting and state == "running" and len(running) < self.concurrency
                   and waiting[0].plan.arrival_s <= self.active_seconds):
                item = waiting.pop(0)
                running[asyncio.create_task(self._run_session(browser, item))] = item
            await asyncio.sleep(TICK_S)

        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)
        # A task cancelled before its first step never reported; closing twice is harmless.
        for item in running.values():
            await asyncio.to_thread(self.sink.session_finished, item.id, "stopped", None)
        await self._skip(waiting)
        return "stopped" if self.controls.stopped else "completed"

    def _advance_clock(self) -> None:
        now = time.monotonic()
        if not self.controls.paused:
            self.active_seconds += now - self._last_tick
        self._last_tick = now

    async def _skip(self, items: list[PlannedSession]) -> None:
        for item in items:
            await asyncio.to_thread(self.sink.session_finished, item.id, "skipped", None)

    async def _run_session(self, browser: Browser, item: PlannedSession) -> None:
        status, error = "completed", None
        context: BrowserContext | None = None
        try:
            async with asyncio.timeout(item.plan.open_for_s + SESSION_GRACE_S):
                context = await self._new_context(browser, item)
                await self._visit(context, item)
        except asyncio.CancelledError:
            status = "stopped"
        except Exception as exc:  # one broken session must not end the experiment
            status = "failed"
            error = "The session timed out." if isinstance(exc, TimeoutError) else _first_line(exc)
            await self._log("error", "engine", f"Session failed: {error}", item.id)
        finally:
            if context:
                try:
                    await context.close()
                except Exception as exc:
                    await self._log("warning", "engine", f"Context did not close: {_first_line(exc)}", item.id)
            await asyncio.to_thread(self.sink.session_finished, item.id, status, error)

    async def _new_context(self, browser: Browser, item: PlannedSession) -> BrowserContext:
        """A fresh context: own cookies, storage, cache and identity."""
        plan = item.plan
        context = await browser.new_context(
            user_agent=plan.user_agent, locale=plan.locale, service_workers="block",
            viewport={"width": plan.viewport[0], "height": plan.viewport[1]},
        )
        context.set_default_timeout(PAGE_TIMEOUT_MS)

        async def stay_local(route):
            if is_same_origin(route.request.url, self.origin):
                await route.continue_()
            else:
                await self._log("warning", "engine", f"Blocked a request to {route.request.url}", item.id)
                await route.abort("blockedbyclient")

        await context.route("**/*", stay_local)
        return context

    async def _visit(self, context: BrowserContext, item: PlannedSession) -> None:
        plan = item.plan
        page = await context.new_page()
        self._watch_browser(page, item)
        section = "reels" if plan.platform == "reels" else "watch"
        await page.goto(f"{self.origin}/mock/{section}/{plan.video_id}?session={item.id}",
                        wait_until="domcontentloaded")
        await _wait_for_playback(page)

        began = time.monotonic()
        for action in plan.actions:
            await _sleep_until(began + action.at)
            await self._perform(page, action)
        await _sleep_until(began + plan.open_for_s)
        await page.evaluate("() => window.labTracker.flush()")

    async def _perform(self, page: Page, action: Action) -> None:
        match action.kind:
            case "move":
                await page.mouse.move(action.x, action.y, steps=8)
            case "scroll":
                await page.mouse.move(action.x, action.y)
                await page.mouse.wheel(0, action.amount)
            case "key":
                await page.keyboard.press("ArrowRight")
            case "pause":
                await page.click("#play-toggle")
                await asyncio.sleep(action.amount)
                await page.click("#play-toggle")
            case "synthetic_click":
                await page.evaluate("() => document.querySelector('.meta').dispatchEvent("
                                    "new MouseEvent('click', {bubbles: true}))")
            case "reload":
                await page.evaluate("() => window.labTracker.flush()")
                await page.reload(wait_until="domcontentloaded")
                await _wait_for_playback(page)
            case _:
                raise ValueError(f"Unknown action {action.kind}")

    def _watch_browser(self, page: Page, item: PlannedSession) -> None:
        """Forward page errors to the lab log."""
        def report(message: str) -> None:
            asyncio.ensure_future(self._log("warning", "browser", message, item.id))

        page.on("pageerror", lambda e: report(f"Page error: {_first_line(e)}"))
        page.on("console", lambda m: report(f"Console: {m.text[:300]}") if m.type == "error" else None)

        def failed(request) -> None:
            # Media requests are always cut short when a page closes.
            if request.failure and "ERR_ABORTED" not in request.failure:
                report(f"Request failed: {request.url} ({request.failure})")

        page.on("requestfailed", failed)

    async def _log(self, level: str, source: str, message: str, session_id: str | None = None) -> None:
        await asyncio.to_thread(self.sink.log, level, source, message, session_id)


async def _wait_for_playback(page: Page) -> None:
    await page.wait_for_function("() => window.labTracker?.playing")


async def _sleep_until(deadline: float) -> None:
    await asyncio.sleep(max(0, deadline - time.monotonic()))


def _first_line(exc: object) -> str:
    text = str(exc).strip()
    return text.splitlines()[0][:300] if text else type(exc).__name__
