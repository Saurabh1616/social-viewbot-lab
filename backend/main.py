"""Application entry point: `uvicorn backend.main:app`."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.api import analytics, experiments, lab, sessions
from backend.config import ROOT, LabSettings, get_settings
from backend.db.session import Database
from backend.services.experiments import ExperimentManager
from backend.services.logbook import Logbook
from backend.services.tracking import close_stale_manual_sessions
from test_environment import routes as mock_platform

DIST = ROOT / "frontend" / "dist"
SWEEP_EVERY_S = 10


async def _sweep(db: Database) -> None:
    def close_stale() -> None:
        with db.session() as s:
            close_stale_manual_sessions(s)

    while True:
        await asyncio.sleep(SWEEP_EVERY_S)
        try:
            await asyncio.to_thread(close_stale)
        except Exception:
            logging.getLogger("viewbot_lab").exception("Could not close stale sessions")


def create_app(settings: LabSettings | None = None, dist: Path = DIST) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await asyncio.to_thread(app.state.manager.recover)
        sweeper = asyncio.create_task(_sweep(app.state.db))
        yield
        sweeper.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await sweeper
        await asyncio.to_thread(app.state.manager.shutdown)
        app.state.db.dispose()

    app = FastAPI(title="Social ViewBot Lab", version="1.0.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.db = Database(settings.database_file)
    app.state.logbook = Logbook(app.state.db)
    app.state.manager = ExperimentManager(app.state.db, app.state.logbook, settings)

    # Refuse unexpected Host headers, so other sites cannot reach the lab via DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[
        h.strip() for h in settings.allowed_hosts.split(",") if h.strip()
    ])

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        await asyncio.to_thread(
            app.state.logbook.write, "error", "api",
            f"{request.method} {request.url.path} failed: {type(exc).__name__}: {exc}",
        )
        return JSONResponse({"detail": "Something failed on the server. See the log in Settings."}, 500)

    for module in (experiments, sessions, analytics, lab):
        app.include_router(module.router)
    app.include_router(mock_platform.router)
    app.mount("/mock/media", StaticFiles(directory=mock_platform.HERE / "media"))
    app.mount("/mock/static", StaticFiles(directory=mock_platform.HERE / "static"))
    _serve_dashboard(app, dist)
    return app


def _serve_dashboard(app: FastAPI, dist: Path) -> None:
    """Serve the built dashboard, with index.html for client-side routes."""
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"))

    @app.get("/{path:path}", include_in_schema=False)
    def dashboard(path: str) -> FileResponse:
        if path.startswith(("api/", "mock/")):
            raise HTTPException(404, "Not found")
        if not (dist / "index.html").is_file():
            raise HTTPException(404, "The dashboard is not built. Run `npm run build` in frontend/.")
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})


def __getattr__(name: str) -> FastAPI:
    """Create `app` on first access, so importing this module has no side effects."""
    if name == "app":
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)
