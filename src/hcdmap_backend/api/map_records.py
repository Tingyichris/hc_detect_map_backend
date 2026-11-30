from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import MapVersion
from ..settings import settings


def map_identity(row: MapVersion) -> str:
    return row.doc.get("map_id") or "legacy"


def map_rows(db: Session, *, lock: bool = False) -> list[MapVersion]:
    query = (
        select(MapVersion)
        .where(MapVersion.store_id == settings.store_id)
        .order_by(MapVersion.version.desc())
    )
    return list(db.scalars(query.with_for_update() if lock else query))


def current_records(rows: list[MapVersion]) -> dict[str, MapVersion]:
    records: dict[str, MapVersion] = {}
    for row in rows:
        if row.doc.get("_deleted"):
            continue
        key = map_identity(row)
        if key not in records or row.active:
            records[key] = row
    return records
