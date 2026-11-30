from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models.table_seat import TableSeat
from ..settings import settings
from .deps import get_db, require_user

router = APIRouter(prefix="/api/table-seats", dependencies=[Depends(require_user)])


class NewSeat(BaseModel):
    code: str = Field(min_length=1, max_length=32, pattern=r"^[^/\s]+$")
    name: str = Field(min_length=1, max_length=64, pattern=r"\S")


def payload(seat: TableSeat) -> dict:
    return {"id": seat.id, "code": seat.code, "name": seat.name}


@router.get("")
def list_seats(db: Session = Depends(get_db)) -> list[dict]:
    query = select(TableSeat).where(TableSeat.store_id == settings.store_id).order_by(TableSeat.code)
    return [payload(row) for row in db.scalars(query)]


@router.post("", status_code=201)
def create_seat(body: NewSeat, db: Session = Depends(get_db)) -> dict:
    row = TableSeat(store_id=settings.store_id, code=body.code, name=body.name.strip())
    db.add(row)
    try:
        db.flush()
    except IntegrityError as error:
        raise HTTPException(409, "桌號已存在") from error
    return payload(row)
