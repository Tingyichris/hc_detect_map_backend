from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, StoreScoped


class TableSeat(Base, StoreScoped):
    __tablename__ = "table_seat"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32))
    # Legacy display name, kept equal to `code`: a seat is known by its number only.
    name: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("store_id", "code", name="uq_table_seat_store_code"),)
