"""Seat registry. The seat number is the one key cameras, orders and pickups share, so a rename
moves all of them with it; a seat that is open or still bound to a camera cannot be removed."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config_signal.publisher import publish_map_signal
from ..models import Correction, PickupEvent, TableSession
from ..models.table_seat import TableSeat
from ..settings import settings
from .deps import get_db, require_manager, require_user
from .map_records import current_records, map_rows
from .table_status import cameras_by_table

router = APIRouter(prefix="/api/table-seats", dependencies=[Depends(require_user)])


class SeatNumber(BaseModel):
    code: str = Field(min_length=1, max_length=32, pattern=r"^[^/\s]+$")


def payload(seat: TableSeat) -> dict:
    return {"id": seat.id, "code": seat.code}


def find_seat(db: Session, seat_id: int) -> TableSeat:
    seat = db.get(TableSeat, seat_id)
    if seat is None or seat.store_id != settings.store_id:
        raise HTTPException(404, "找不到這個桌位")
    return seat


def ensure_free_number(db: Session, code: str) -> None:
    taken = db.scalar(select(TableSeat.id).where(
        TableSeat.store_id == settings.store_id, TableSeat.code == code))
    if taken is not None:
        raise HTTPException(409, f"桌號 {code} 已存在")


def ensure_not_open(db: Session, code: str) -> None:
    open_order = db.scalar(select(TableSession.id).where(
        TableSession.store_id == settings.store_id, TableSession.table_id == code,
        TableSession.status == "open"))
    if open_order is not None:
        raise HTTPException(409, f"{code} 號桌正在營業中，請先關桌")


def rebind_maps(db: Session, old: str, new: str) -> int | None:
    """Save each map bound to `old` as a new version bound to `new`, as the editor's save does.
    Returns the live map's new version when it was one of them."""
    rows = map_rows(db, lock=True)
    version = rows[0].version if rows else 0
    live_version = None
    for row in current_records(rows).values():
        cameras = row.doc.get("cameras") or []
        if not any(str(camera.get("table_id") or "") == old for camera in cameras):
            continue
        version += 1
        row.version = version
        row.doc = {**row.doc, "cameras": [
            {**camera, "table_id": new} if str(camera.get("table_id") or "") == old else camera
            for camera in cameras
        ]}
        if row.active:
            live_version = version
    return live_version


@router.get("")
def list_seats(db: Session = Depends(get_db)) -> list[dict]:
    seats = db.scalars(select(TableSeat).where(TableSeat.store_id == settings.store_id)).all()
    return [payload(row) for row in sorted(seats, key=lambda row: (len(row.code), row.code))]


@router.post("", status_code=201, dependencies=[Depends(require_manager)])
def create_seat(body: SeatNumber, db: Session = Depends(get_db)) -> dict:
    ensure_free_number(db, body.code)
    row = TableSeat(store_id=settings.store_id, code=body.code, name=body.code)
    db.add(row)
    db.flush()
    return payload(row)


@router.patch("/{seat_id}", dependencies=[Depends(require_manager)])
def rename_seat(seat_id: int, body: SeatNumber, db: Session = Depends(get_db)) -> dict:
    seat = find_seat(db, seat_id)
    old, new = seat.code, body.code
    if new == old:
        return payload(seat)
    ensure_free_number(db, new)
    ensure_not_open(db, old)
    seat.code = seat.name = new
    for model in (TableSession, PickupEvent, Correction):
        db.execute(update(model).where(
            model.store_id == settings.store_id, model.table_id == old).values(table_id=new))
    live_version = rebind_maps(db, old, new)
    db.flush()
    if live_version is not None:
        db.commit()
        publish_map_signal(settings.store_id, live_version)
    return payload(seat)


@router.delete("/{seat_id}", dependencies=[Depends(require_manager)])
def delete_seat(seat_id: int, db: Session = Depends(get_db)) -> dict:
    seat = find_seat(db, seat_id)
    ensure_not_open(db, seat.code)
    bound = cameras_by_table(db).get(seat.code)
    if bound:
        cameras = "、".join(bound)
        raise HTTPException(409, f"{seat.code} 號桌還綁著鏡頭 {cameras}，請先到地圖編輯解除綁定")
    db.delete(seat)
    db.flush()
    return {"deleted": seat_id}
