"""Shared request dependencies."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.schemas import Platform, SessionFilter, SessionType, Verdict
from backend.services.experiments import ExperimentManager
from backend.services.logbook import Logbook


def _db(request: Request) -> Iterator[Session]:
    with request.app.state.db.session() as session:
        yield session


def _filters(
    platform: Platform | None = None, session_type: SessionType | None = None,
    verdict: Verdict | None = None, date_from: datetime | None = None,
    date_to: datetime | None = None, experiment_id: int | None = None,
) -> SessionFilter:
    def aware(value: datetime | None) -> datetime | None:
        return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value

    date_from, date_to = aware(date_from), aware(date_to)
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "The start date must be before the end date")
    return SessionFilter(platform=platform, session_type=session_type, verdict=verdict,
                         date_from=date_from, date_to=date_to, experiment_id=experiment_id)


def _manager(request: Request) -> ExperimentManager:
    return request.app.state.manager


def _logbook(request: Request) -> Logbook:
    return request.app.state.logbook


# Function scope commits before the response is sent, so a follow-up read sees the write.
Db = Annotated[Session, Depends(_db, scope="function")]
Filters = Annotated[SessionFilter, Depends(_filters)]
Manager = Annotated[ExperimentManager, Depends(_manager)]
Log = Annotated[Logbook, Depends(_logbook)]
