"""Persistent log shown in the dashboard, mirrored to the Python logger."""

from __future__ import annotations

import logging

from backend.db.models import LogEntry
from backend.db.session import Database

logger = logging.getLogger("viewbot_lab")


class Logbook:
    def __init__(self, db: Database):
        self._db = db

    def write(self, level: str, source: str, message: str,
              experiment_id: int | None = None, session_id: str | None = None) -> None:
        logger.log(logging.getLevelName(level.upper()), "[%s] %s", source, message)
        try:
            with self._db.session() as s:
                s.add(LogEntry(level=level, source=source, message=message[:2000],
                               experiment_id=experiment_id, session_id=session_id))
        except Exception:  # losing a log line must never break a run
            logger.exception("Could not store a log entry")
