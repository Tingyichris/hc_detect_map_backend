"""Table-session state machine.

A session runs from seat to clear. Pickups attach to the table's currently-open session.
Clear signal priority: POS (when wired) > manual dashboard button > auto-heuristic nudge only.
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import TableSession


def session_at(db: Session, store_id: str, table_id: str, ts: float) -> TableSession | None:
    event_time = datetime.fromtimestamp(ts, UTC).replace(tzinfo=None)
    return db.scalar(
        select(TableSession).where(
            TableSession.store_id == store_id,
            TableSession.table_id == table_id,
            TableSession.opened_at <= event_time,
            or_(TableSession.closed_at > event_time, TableSession.closed_at.is_(None)),
        ).order_by(TableSession.opened_at.desc(), TableSession.id.desc()).limit(1)
    )


def attach_to_open_session(db: Session, store_id: str, table_id: str, ts: float) -> int | None:
    """Auto-open the first order only; events outside known orders require review."""
    row = session_at(db, store_id, table_id, ts)
    if row is None:
        prior = db.scalar(select(TableSession.id).where(
            TableSession.store_id == store_id, TableSession.table_id == table_id,
        ).limit(1))
        if prior is not None:
            return None
        row = TableSession(
            store_id=store_id,
            table_id=table_id,
            status="open",
            opened_at=datetime.fromtimestamp(ts, UTC).replace(tzinfo=None),
        )
        db.add(row)
        db.flush()
    return row.id
