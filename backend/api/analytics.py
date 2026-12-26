from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from backend.api.deps import Db, Filters
from backend.services import analytics

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview")
def overview(db: Db, filters: Filters) -> dict:
    return analytics.overview(db.scalars(analytics.filtered(filters)).all())


@router.get("/timeseries")
def timeseries(db: Db, filters: Filters) -> dict:
    return analytics.timeseries(db.scalars(analytics.filtered(filters)).all())


@router.get("/comparison")
def comparison(db: Db, filters: Filters) -> dict:
    return analytics.comparison(db.scalars(analytics.filtered(filters)).all())


@router.get("/signals")
def signals(db: Db, filters: Filters) -> dict:
    return analytics.signals(db.scalars(analytics.filtered(filters)).all())


@router.get("/tracks")
def tracks(db: Db, filters: Filters, limit: Annotated[int, Query(ge=1, le=120)] = 40) -> list[dict]:
    return analytics.tracks(db, filters, limit)
