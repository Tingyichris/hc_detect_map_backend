from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from hcdmap_backend.models import TableSession
from hcdmap_backend.sessions.lifecycle import attach_to_open_session


def test_delayed_pickup_does_not_enter_the_next_order():
    engine = create_engine("sqlite://")
    TableSession.__table__.create(engine)
    with Session(engine) as db:
        first = TableSession(
            store_id="store-001", table_id="8", status="closed",
            opened_at=datetime(2026, 11, 30, 11), closed_at=datetime(2026, 11, 30, 12),
        )
        next_order = TableSession(
            store_id="store-001", table_id="8", status="open",
            opened_at=datetime(2026, 11, 30, 12, 10),
        )
        db.add_all([first, next_order])
        db.flush()
        def event_time(hour, minute):
            return datetime(2026, 11, 30, hour, minute, tzinfo=UTC).timestamp()
        assert attach_to_open_session(db, "store-001", "8", event_time(11, 59)) == first.id
        assert attach_to_open_session(db, "store-001", "8", event_time(12, 5)) is None
        assert attach_to_open_session(db, "store-001", "8", event_time(12, 10)) == next_order.id
