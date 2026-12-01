"""System log: read on demand by managers; the frontend reports its own errors here."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..logs import record
from ..models import SystemLog
from ..settings import settings
from .deps import get_db, require_manager, require_signed_in

router = APIRouter(prefix="/api/logs", tags=["logs"])


class ClientError(BaseModel):
    message: str = Field(max_length=500)
    page: str = Field(default="", max_length=255)
    detail: dict | None = None


@router.get("", dependencies=[Depends(require_manager)])
def list_logs(
    category: str | None = None, level: str | None = None, q: str | None = None,
    since: float | None = None, until: float | None = None, before_id: int | None = None,
    limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db),
) -> dict:
    query = select(SystemLog).where(SystemLog.store_id == settings.store_id)
    if category:
        query = query.where(SystemLog.category == category)
    if level:
        query = query.where(SystemLog.level == level)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(SystemLog.message.like(pattern), SystemLog.source.like(pattern)))
    if since is not None:
        query = query.where(SystemLog.ts >= since)
    if until is not None:
        query = query.where(SystemLog.ts < until)
    if before_id is not None:
        query = query.where(SystemLog.id < before_id)
    rows = db.scalars(query.order_by(SystemLog.id.desc()).limit(limit)).all()
    return {
        "items": [
            {"id": row.id, "ts": row.ts, "category": row.category, "level": row.level,
             "source": row.source, "message": row.message, "detail": row.detail}
            for row in rows
        ],
        "next_before_id": rows[-1].id if len(rows) == limit else None,
    }


@router.post("/client", status_code=204)
def report_client_error(
    body: ClientError, request: Request, user: dict = Depends(require_signed_in)
) -> None:
    record("client", "error", body.page or "frontend", body.message,
           {**(body.detail or {}), "user": user["sub"],
            "agent": request.headers.get("user-agent", "")[:200]})
