"""Seat data and table status read the same registry; only registered seats can be opened."""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hcdmap_backend.api.deps import get_db
from hcdmap_backend.app import create_app
from hcdmap_backend.auth.accounts import password_hash
from hcdmap_backend.models import Base, MapVersion, TableSeat
from hcdmap_backend.models.user import User

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestSession = sessionmaker(bind=engine)
Base.metadata.create_all(engine)
with TestSession() as db:
    db.add(User(username="boss", nickname="Boss", password=password_hash("manager-password"),
                permission=1))
    db.add_all([TableSeat(store_id="store-001", code=code, name=f"{code} 號桌")
                for code in ("2", "10")])
    db.add(MapVersion(store_id="store-001", version=1, active=True, floorplan_image_id="fp",
                      doc={"cameras": [{"id": "cam-1", "role": "table", "table_id": "2"},
                                       {"id": "cam-9", "role": "source"}]}))
    db.commit()


def _override_db():
    db = TestSession()
    try:
        yield db
        db.commit()
    finally:
        db.close()


def _client() -> tuple[TestClient, dict]:
    app = create_app()
    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)
    login = {"username": "boss", "password": "manager-password"}
    token = client.post("/api/auth/login", json=login).json()["token"]
    return client, {"Authorization": "Bearer " + token}


def test_status_lists_registered_seats_with_their_order_and_cameras():
    client, headers = _client()
    assert client.post("/api/sessions/2/open", headers=headers).status_code == 200
    rows = client.get("/api/table-seats/status", headers=headers).json()
    assert [row["code"] for row in rows] == ["2", "10"]
    assert rows[0]["name"] == "2 號桌"
    assert rows[0]["cameras"] == ["cam-1"]
    assert rows[0]["order"]["total_plates"] == 0
    assert rows[1]["order"] is None


def test_a_table_that_is_not_registered_cannot_be_opened():
    client, headers = _client()
    response = client.post("/api/sessions/99/open", headers=headers)
    assert response.status_code == 404
    open_tables = [row["table_id"] for row in client.get("/api/sessions", headers=headers).json()]
    assert "99" not in open_tables
