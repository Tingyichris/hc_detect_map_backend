"""Buffered writer for `system_log`. Recording never blocks or raises into the caller."""
from __future__ import annotations

import logging
import threading
import time
from collections import deque

from sqlalchemy import delete, insert

from ..settings import settings

log = logging.getLogger(__name__)

FLUSH_INTERVAL_S = 2.0
PURGE_INTERVAL_S = 3600.0
MAX_BUFFERED = 20000

_buffer: deque[dict] = deque(maxlen=MAX_BUFFERED)
_started = threading.Event()


def record(
    category: str, level: str, source: str, message: str,
    detail: dict | None = None, ts: float | None = None,
) -> None:
    _buffer.append({
        "store_id": settings.store_id, "ts": ts or time.time(), "category": category,
        "level": level, "source": source[:128], "message": message[:255], "detail": detail,
    })


def flush(session_factory) -> int:
    """Write everything buffered so far in one insert; returns the number of rows."""
    from ..models.system_log import SystemLog

    rows = []
    while _buffer:
        rows.append(_buffer.popleft())
    if not rows:
        return 0
    try:
        with session_factory() as db, db.begin():
            db.execute(insert(SystemLog), rows)
    except Exception as error:  # noqa: BLE001 - logging must never take the API down
        log.warning("dropped %d system log rows: %s", len(rows), error)
        return 0
    return len(rows)


def purge(session_factory, now: float) -> None:
    from ..models.system_log import SystemLog

    cutoff = now - settings.log_retention_days * 86400
    try:
        with session_factory() as db, db.begin():
            db.execute(delete(SystemLog).where(SystemLog.ts < cutoff))
    except Exception as error:  # noqa: BLE001
        log.warning("could not purge system log: %s", error)


def start(session_factory) -> None:
    """Flush the buffer every few seconds and purge old rows hourly, in a daemon thread."""
    if _started.is_set():
        return
    _started.set()

    def run() -> None:
        last_purge = 0.0
        while True:
            time.sleep(FLUSH_INTERVAL_S)
            flush(session_factory)
            now = time.time()
            if now - last_purge >= PURGE_INTERVAL_S:
                purge(session_factory, now)
                last_purge = now

    threading.Thread(target=run, name="system-log-writer", daemon=True).start()
