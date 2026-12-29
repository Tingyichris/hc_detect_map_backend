from __future__ import annotations

from sqlalchemy import Boolean, Double, Float, Index, String
from sqlalchemy.dialects.mysql import VARCHAR
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, StoreScoped


class PickupEvent(Base, StoreScoped):
    """One attributed plate leaving the belt. Written ONLY by the idempotent ingest feed."""

    __tablename__ = "table_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Deterministic id from the fusion server; retries collide here -> no duplicates.
    event_id: Mapped[str] = mapped_column(String(64), unique=True)

    gid: Mapped[str] = mapped_column(String(32), index=True)
    table_id: Mapped[str | None] = mapped_column("t_id", String(32), index=True)
    camera_id: Mapped[str] = mapped_column("c_id", String(64))
    plate_class: Mapped[str] = mapped_column(String(32))
    # Display only; bills use plate_class. NULL = recorded without dish recognition,
    # "unknown" = no camera could tell.
    dish: Mapped[str | None] = mapped_column(String(32), default=None)
    dish_name: Mapped[str | None] = mapped_column(
        String(64).with_variant(VARCHAR(64, charset="utf8mb4"), "mysql", "mariadb"), default=None
    )
    ts: Mapped[float] = mapped_column("eventtime", Double, index=True)
    confidence: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(32))          # conservation | offbelt_confirmed | occluded_suspect
    segment_upstream: Mapped[str] = mapped_column(String(64))
    segment_downstream: Mapped[str] = mapped_column(String(64))
    kitchen_removal: Mapped[bool] = mapped_column(Boolean, default=False)
    integrity: Mapped[str] = mapped_column(String(16), default="ok")   # ok | estimated | degraded

    session_id: Mapped[int | None] = mapped_column("o_id", index=True)
    # review workflow: null = accepted, else pending/assigned/dismissed
    review_status: Mapped[str | None] = mapped_column(String(16), default=None)

    __table_args__ = (Index("ix_pickup_store_table_ts", "store_id", "t_id", "eventtime"),)
