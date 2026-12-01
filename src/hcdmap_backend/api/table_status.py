"""Seat registry joined with its live order and bound cameras: one source for every table view."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import MapVersion, TableSeat, TableSession
from ..sessions.billing import open_counts
from ..settings import settings
from .deps import get_db, require_user

router = APIRouter(prefix="/api/table-seats", dependencies=[Depends(require_user)])


def seat_exists(db: Session, code: str) -> bool:
    return db.scalar(select(TableSeat.id).where(
        TableSeat.store_id == settings.store_id, TableSeat.code == code
    )) is not None


def cameras_by_table(db: Session) -> dict[str, list[str]]:
    doc = db.scalar(select(MapVersion.doc).where(
        MapVersion.store_id == settings.store_id, MapVersion.active.is_(True)
    )) or {}
    bound: dict[str, list[str]] = {}
    for camera in doc.get("cameras", []):
        table_id = str(camera.get("table_id") or "").strip()
        if camera.get("role") == "table" and table_id:
            bound.setdefault(table_id, []).append(str(camera.get("id")))
    return bound


@router.get("/status")
def seat_status(db: Session = Depends(get_db)) -> list[dict]:
    seats = db.scalars(select(TableSeat).where(TableSeat.store_id == settings.store_id)).all()
    orders = {row.table_id: row for row in db.scalars(select(TableSession).where(
        TableSession.store_id == settings.store_id, TableSession.status == "open"
    ))}
    totals = open_counts(db, settings.store_id, [row.id for row in orders.values()])
    cameras = cameras_by_table(db)
    result = []
    for seat in sorted(seats, key=lambda row: (len(row.code), row.code)):
        order = orders.get(seat.code)
        plates, bill = totals.get(order.id, (0, 0.0)) if order else (0, 0.0)
        result.append({
            "id": seat.id, "code": seat.code, "name": seat.name,
            "cameras": cameras.get(seat.code, []),
            "order": order and {
                "id": order.id, "opened_at": order.opened_at, "total_plates": plates, "bill": bill,
            },
        })
    return result
