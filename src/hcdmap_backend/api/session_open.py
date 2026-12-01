"""Opening a table session. Viewers staff the floor too, so any signed-in user may open a table."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import TableSession
from ..settings import settings
from .deps import get_db, require_signed_in
from .table_status import seat_exists

router = APIRouter(
    prefix="/api/sessions", tags=["sessions"], dependencies=[Depends(require_signed_in)]
)


@router.post("/{table_id}/open")
def open_session(table_id: str, db: Session = Depends(get_db)) -> dict:
    if not seat_exists(db, table_id):
        raise HTTPException(404, "找不到這個桌位，請先在桌位資料新增")
    existing = db.scalar(
        select(TableSession).where(
            TableSession.store_id == settings.store_id,
            TableSession.table_id == table_id,
            TableSession.status == "open",
        )
    )
    if existing:
        return {"id": existing.id, "status": "already_open"}
    row = TableSession(
        store_id=settings.store_id, table_id=table_id, status="open", opened_at=datetime.utcnow()
    )
    db.add(row)
    db.flush()
    return {"id": row.id, "status": "open"}
