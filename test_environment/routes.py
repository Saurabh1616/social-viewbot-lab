"""The mock platforms: pages, clips and the telemetry endpoints they report to."""

from __future__ import annotations

from html import escape
from pathlib import Path
from string import Template

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from automation.guard import MARKER
from backend.schemas import EventBatch, SessionStart
from backend.services.tracking import (
    TrackingError,
    elapsed_ms,
    record_events,
    start_session,
    view_counts,
)
from test_environment.catalog import VIDEOS, Video

HERE = Path(__file__).parent
TEMPLATES = {
    name: Template((HERE / "templates" / f"{name}.html").read_text(encoding="utf-8"))
    for name in ("reels", "watch")
}
router = APIRouter(prefix="/mock", tags=["mock platform"])


def _videos(platform: str) -> list[Video]:
    return [v for v in VIDEOS.values() if v.platform == platform]


def _find(video_id: str, platform: str | None = None) -> Video:
    video = VIDEOS.get(video_id)
    if video is None or (platform and video.platform != platform):
        raise HTTPException(404, "Unknown video")
    return video


def _views(request: Request) -> dict[str, int]:
    with request.app.state.db.session() as db:
        return view_counts(db)


def _render(template: str, video: Video, views: int, **extra: str) -> HTMLResponse:
    fields = {
        "id": video.id, "title": video.title, "creator": video.creator, "handle": video.handle,
        "description": video.description, "duration": str(video.duration_s),
        "file": video.file, "poster": video.to_json()["poster"], "views": f"{views:,}",
    }
    safe = {k: escape(v) for k, v in fields.items()}
    return HTMLResponse(TEMPLATES[template].substitute(safe, **extra),
                        headers={"Cache-Control": "no-store"})


@router.get("/health")
def health() -> dict:
    return {"mock_platform": MARKER}


@router.get("/reels", include_in_schema=False)
def first_reel() -> RedirectResponse:
    return RedirectResponse(_videos("reels")[0].page)


@router.get("/watch", include_in_schema=False)
def first_video() -> RedirectResponse:
    return RedirectResponse(_videos("video")[0].page)


@router.get("/reels/{video_id}", response_class=HTMLResponse)
def reel_page(video_id: str, request: Request) -> HTMLResponse:
    video = _find(video_id, "reels")
    reels = _videos("reels")
    i = reels.index(video)
    return _render("reels", video, _views(request).get(video.id, 0),
                   previous=reels[i - 1].page, next=reels[(i + 1) % len(reels)].page)


@router.get("/watch/{video_id}", response_class=HTMLResponse)
def watch_page(video_id: str, request: Request) -> HTMLResponse:
    video = _find(video_id, "video")
    views = _views(request)
    related = "".join(
        f'<a href="{v.page}"><img src="{v.to_json()["poster"]}" alt=""><span><b>{escape(v.title)}</b>'
        f"<small>{escape(v.creator)}</small><small>{views.get(v.id, 0):,} views</small></span></a>"
        for v in _videos("video") if v is not video
    )
    count = sum(v.handle == video.handle for v in _videos("video"))
    return _render("watch", video, views.get(video.id, 0), related=related,
                   channel_videos=f"{count} video{'s' if count != 1 else ''}")


@router.get("/api/videos/{video_id}/views")
def video_views(video_id: str, request: Request) -> dict:
    return {"views": _views(request).get(_find(video_id).id, 0)}


@router.post("/api/sessions", status_code=201)
def open_session(body: SessionStart, request: Request) -> dict:
    try:
        with request.app.state.db.session() as db:
            row = start_session(db, body, request.headers.get("user-agent", ""))
            return {"id": row.id, "elapsed_ms": elapsed_ms(row), "watch_ms": row.watch_ms}
    except TrackingError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.post("/api/sessions/{session_id}/events")
def add_events(session_id: str, body: EventBatch, request: Request) -> dict:
    try:
        with request.app.state.db.session() as db:
            row = record_events(db, session_id, body)
            return {"watch_ms": row.watch_ms}
    except TrackingError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
