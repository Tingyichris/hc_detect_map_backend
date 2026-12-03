from __future__ import annotations

from sqlalchemy import JSON, Double, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, StoreScoped


class SystemLog(Base, StoreScoped):
    """Operational log: MQTT plate/camera traffic, API calls, Pi replies and errors."""

    __tablename__ = "system_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ts: Mapped[float] = mapped_column(Double, index=True)
    category: Mapped[str] = mapped_column(String(16), index=True)  # mqtt|pi|server|fusion|api|error|client
    level: Mapped[str] = mapped_column(String(8), index=True)  # info | warn | error
    source: Mapped[str] = mapped_column(String(128), default="")
    message: Mapped[str] = mapped_column(String(255))
    detail: Mapped[dict | None] = mapped_column(JSON, default=None)
