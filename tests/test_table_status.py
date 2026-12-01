"""Seat data and table status read the same registry; only registered seats can be opened."""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hcdmap_backend.api import table_seats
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
    assert rows[0]["cameras"] == ["cam-1"]
    assert rows[0]["order"]["total_plates"] == 0
    assert rows[1]["order"] is None


def test_a_table_that_is_not_registered_cannot_be_opened():
    client, headers = _client()
    response = client.post("/api/sessions/99/open", headers=headers)
    assert response.status_code == 404
    open_tables = [row["table_id"] for row in client.get("/api/sessions", headers=headers).json()]
    assert "99" not in open_tables



def _seat_id(client: TestClient, headers: dict, code: str) -> int:
    seats = client.get("/api/table-seats", headers=headers).json()
    return next(row["id"] for row in seats if row["code"] == code)


def test_renaming_a_seat_moves_its_orders_and_cameras_to_the_new_number():
    client, headers = _client()
    url = f"/api/table-seats/{_seat_id(client, headers, '10')}"
    client.post("/api/sessions/10/open", headers=headers)
    assert client.patch(url, json={"code": "10A"}, headers=headers).status_code == 409
    assert client.post("/api/sessions/10/close", headers=headers).status_code == 200
    assert client.patch(url, json={"code": "2"}, headers=headers).status_code == 409
    assert client.patch(url, json={"code": "10A"}, headers=headers).json()["code"] == "10A"
    orders = client.get("/api/sessions?status=closed", headers=headers).json()
    assert "10A" in [row["table_id"] for row in orders]
    assert "10" not in [row["table_id"] for row in orders]


def test_renaming_a_bound_seat_saves_the_live_map_as_a_new_version(monkeypatch):
    signals = []
    monkeypatch.setattr(table_seats, "publish_map_signal", lambda _store, v: signals.append(v))
    client, headers = _client()
    client.post("/api/sessions/2/close", headers=headers)
    url = f"/api/table-seats/{_seat_id(client, headers, '2')}"
    before = client.get("/api/maps/current", headers=headers).json()["version"]
    assert client.patch(url, json={"code": "2B"}, headers=headers).status_code == 200
    live = client.get("/api/maps/current", headers=headers).json()
    assert live["version"] == before + 1
    assert live["cameras"][0]["table_id"] == "2B"
    assert signals == [live["version"]]
    status = client.get("/api/table-seats/status", headers=headers).json()
    rows = {row["code"]: row for row in status}
    assert rows["2B"]["cameras"] == ["cam-1"]
    blocked = client.delete(url, headers=headers)
    assert blocked.status_code == 409 and "cam-1" in blocked.json()["detail"]
    client.patch(url, json={"code": "2"}, headers=headers)


def test_a_free_unbound_seat_can_be_added_and_deleted():
    client, headers = _client()
    created = client.post("/api/table-seats", json={"code": "30"}, headers=headers)
    assert created.status_code == 201
    assert client.post("/api/table-seats", json={"code": "30"}, headers=headers).status_code == 409
    url = f"/api/table-seats/{created.json()['id']}"
    assert client.delete(url, headers=headers).status_code == 200
    codes = [row["code"] for row in client.get("/api/table-seats", headers=headers).json()]
    assert "30" not in codes
