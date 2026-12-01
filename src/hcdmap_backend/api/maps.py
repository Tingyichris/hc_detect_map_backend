"""Map CRUD: one record per map, overwritten on every save (no version history).

`version` stays as an internal, store-wide increasing revision so the fusion server's reload
signal always carries a new number; deleted maps keep one tombstone row for that reason."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config_signal.publisher import publish_map_signal
from ..models import MapVersion
from ..settings import settings
from .deps import get_db, require_user
from .map_records import current_records, map_identity, map_rows

router = APIRouter(prefix="/api/maps", tags=["maps"])


@router.get("")
def list_maps(db: Session = Depends(get_db)) -> list[dict]:
    rows = current_records(map_rows(db)).values()
    return [
        {
            "version": r.version,
            "active": r.active,
            "author": r.author,
            "map_id": map_identity(r),
            "map_name": r.doc.get("map_name", "既有地圖"),
        }
        for r in rows
    ]


@router.get("/current")
def current_map(db: Session = Depends(get_db)) -> dict:
    row = db.scalar(
        select(MapVersion).where(
            MapVersion.store_id == settings.store_id, MapVersion.active.is_(True)
        )
    )
    if row is None:
        raise HTTPException(404, "no active map — create one in the editor")
    return {"version": row.version, "store_id": row.store_id, **row.doc}


@router.get("/{version}")
def get_map(version: int, db: Session = Depends(get_db)) -> dict:
    row = db.scalar(
        select(MapVersion).where(
            MapVersion.store_id == settings.store_id, MapVersion.version == version
        )
    )
    if row is None or row.doc.get("_deleted"):
        raise HTTPException(404, "no such version")
    return {"version": row.version, "store_id": row.store_id, "active": row.active, **row.doc}


@router.post("")
def save_map(doc: dict, user: dict = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    map_id = doc.get("map_id") or "legacy"
    if not isinstance(map_id, str) or len(map_id) > 64:
        raise HTTPException(422, "地圖 ID 無效")
    rows = map_rows(db, lock=True)
    row = current_records(rows).get(map_id)
    version = (rows[0].version if rows else 0) + 1
    if row is None:
        row = MapVersion(store_id=settings.store_id, active=False)
        db.add(row)
    row.version = version
    row.floorplan_image_id = doc.get("floorplan", {}).get("image_id", "")
    row.doc = {key: value for key, value in doc.items() if key != "_deleted"}
    row.doc = {**row.doc, "map_id": map_id}
    row.author = user["sub"]
    for older in rows:
        if older is not row and map_identity(older) == map_id:
            db.delete(older)
    db.flush()
    if row.active:
        db.commit()
        publish_map_signal(settings.store_id, version)
    return {"version": version, "active": row.active}


@router.delete("/{map_id}")
def delete_map(map_id: str, db: Session = Depends(get_db), user: dict = Depends(require_user)) -> dict:
    rows = [
        row for row in map_rows(db, lock=True)
        if map_identity(row) == map_id and not row.doc.get("_deleted")
    ]
    if not rows:
        raise HTTPException(404, "找不到地圖")
    if any(row.active for row in rows):
        raise HTTPException(409, "請先啟用其他地圖")
    newest, *older = sorted(rows, key=lambda row: row.version, reverse=True)
    for row in older:
        db.delete(row)
    newest.doc = {"map_id": map_id, "_deleted": True}
    newest.floorplan_image_id = ""
    db.flush()
    return {"deleted": map_id}


@router.post("/{version}/activate")
def activate_map(version: int, db: Session = Depends(get_db), user: dict = Depends(require_user)) -> dict:
    rows = map_rows(db, lock=True)
    target = next((r for r in rows if r.version == version), None)
    if target is None:
        raise HTTPException(404, "no such version")
    if current_records(rows).get(map_identity(target)) is not target:
        raise HTTPException(409, "只能啟用地圖的現行設定")
    if len(target.doc.get("tracks") or []) > 1:
        raise HTTPException(409, "即時追蹤目前只支援單軌地圖，多軌地圖可儲存與編輯")
    for r in rows:
        r.active = r.version == version
    db.flush()
    db.commit()
    publish_map_signal(settings.store_id, version)
    return {"version": version, "active": True}
