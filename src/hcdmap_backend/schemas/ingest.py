"""Request models for the server -> backend result feed. Mirrors docs/api-contract.md section 1."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PickupIn(BaseModel):
    event_id: str
    store_id: str
    gid: str
    table_id: str | None = None
    camera_id: str
    plate_class: str = Field(alias="class")
    ts: float
    confidence: float = Field(ge=0.0, le=1.0)
    method: Literal["conservation", "offbelt_confirmed", "occluded_suspect"]
    segment: tuple[str, str]
    kitchen_removal: bool = False
    integrity: Literal["ok", "estimated", "degraded"] = "ok"
    dish: str | None = None
    dish_name: str | None = None

    model_config = {"populate_by_name": True}


class AnomalyIn(BaseModel):
    event_id: str
    store_id: str
    kind: Literal[
        "camera_occluded",
        "conservation_mismatch",
        "low_confidence_pickup",
        "clock_skew",
        "bad_payload",
        "belt_stopped",
        "track_lost",
    ]
    camera_id: str | None = None
    detail: str = ""
    ts: float
    severity: Literal["info", "warn", "critical"] = "warn"


class CameraStatusIn(BaseModel):
    event_id: str
    store_id: str
    camera_id: str
    state: Literal["online", "degraded", "offline"]
    reason: str = "ok"
    ts: float


class FusionTraceIn(BaseModel):
    """A batch of fusion decisions; each item has ts, kind, gid, camera_id + kind fields."""

    event_id: str
    store_id: str
    items: list[dict] = Field(max_length=2000)
