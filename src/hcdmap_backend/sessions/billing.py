from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import PickupEvent, PlateClass


def plate_prices(db: Session, store_id: str) -> dict[str, float]:
    return dict(db.execute(
        select(PlateClass.name, PlateClass.price).where(PlateClass.store_id == store_id)
    ).all())


def total_bill(prices: dict[str, float], counts: dict[str, int]) -> float:
    return round(sum(prices.get(key, 0) * count for key, count in counts.items()), 2)


def open_counts(db: Session, store_id: str, ids: list[int]) -> dict[int, tuple[int, float]]:
    if not ids:
        return {}
    rows = db.execute(
        select(PickupEvent.session_id, PickupEvent.plate_class, func.count())
        .where(PickupEvent.session_id.in_(ids), PickupEvent.kitchen_removal.is_(False))
        .group_by(PickupEvent.session_id, PickupEvent.plate_class)
    )
    grouped: dict[int, dict[str, int]] = {session_id: {} for session_id in ids}
    for session_id, plate_class, count in rows:
        grouped[session_id][plate_class] = count
    prices = plate_prices(db, store_id)
    return {
        session_id: (sum(counts.values()), total_bill(prices, counts))
        for session_id, counts in grouped.items()
    }
