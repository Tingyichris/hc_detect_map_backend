"""Idempotency of the pickup ingest feed, against an in-memory SQLite DB."""
from __future__ import annotations

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hcdmap_backend.api.deps import get_db
from hcdmap_backend.app import create_app
from hcdmap_backend.models import Base, PickupEvent, TableSession
from hcdmap_backend.auth.accounts import password_hash
from hcdmap_backend.models.user import User
from hcdmap_backend.settings import settings

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=engine)
Base.metadata.create_all(engine)
with TestSession() as db:
    db.add(User(username="tester", nickname="Tester", password=password_hash("test-password"), permission=1))
    db.commit()


def _override_db():
    db = TestSession()
    try:
        yield db
        db.commit()
    finally:
        db.close()


@pytest.fixture
def client():
    app = create_app()
    app.dependency_overrides[get_db] = _override_db
    return TestClient(app)


def auth_headers(client):
    response = client.post("/api/auth/login", json={"username": "tester", "password": "test-password"})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


PICKUP = {
    "event_id": "evt-1",
    "store_id": "store-001",
    "gid": "p_000001",
    "table_id": "T02",
    "camera_id": "cam_t02",
    "class": "gold",
    "ts": 1725800000.0,
    "confidence": 0.8,
    "method": "conservation",
    "segment": ["cam_t02", "cam_t03"],
}
HEADERS = {"Authorization": "Bearer " + settings.service_token}


def test_same_event_id_posted_twice_creates_one_row(client):
    r1 = client.post("/api/ingest/pickups", json=PICKUP, headers=HEADERS)
    r2 = client.post("/api/ingest/pickups", json=PICKUP, headers=HEADERS)
    assert r1.json()["status"] == "ok"
    assert r2.json()["status"] == "duplicate"
    with TestSession() as db:
        rows = db.scalars(select(PickupEvent).where(PickupEvent.gid == "p_000001")).all()
    assert len(rows) == 1


def test_dish_is_optional_and_never_blocks_a_pickup(client):
    posted = [
        {**PICKUP, "event_id": "dish-1", "dish": "d005", "dish_name": "鮭魚"},
        {**PICKUP, "event_id": "dish-2", "dish": "d" * 99, "dish_name": "鮭" * 99},
        {**PICKUP, "event_id": "dish-3"},
    ]
    for body in posted:
        response = client.post("/api/ingest/pickups", json=body, headers=HEADERS)
        assert response.json()["status"] == "ok"
    with TestSession() as db:
        rows = {row.event_id: row for row in db.scalars(select(PickupEvent))}
    assert (rows["dish-1"].dish, rows["dish-1"].dish_name) == ("d005", "鮭魚")
    assert (len(rows["dish-2"].dish), len(rows["dish-2"].dish_name)) == (32, 64)
    assert rows["dish-3"].dish is None


def test_review_and_order_detail_return_the_dish(client):
    user = auth_headers(client)
    with TestSession() as db:
        order = TableSession(store_id="store-001", table_id="T09", status="open",
                             opened_at=datetime(2020, 1, 1))
        db.add(order)
        db.commit()
        order_id = order.id
    body = {**PICKUP, "event_id": "dish-9", "gid": "p_000009", "table_id": "T09",
            "confidence": 0.5, "dish": "d002", "dish_name": "烤飯糰"}
    client.post("/api/ingest/pickups", json=body, headers=HEADERS)
    detail = client.get(f"/api/sessions/{order_id}", headers=user).json()["pickups"]
    assert [(p["class"], p["dish_name"]) for p in detail] == [("gold", "烤飯糰")]
    queue = client.get("/api/review", headers=user).json()
    assert [r["dish_name"] for r in queue if r["gid"] == "p_000009"] == ["烤飯糰"]


def test_bad_service_token_rejected(client):
    r = client.post("/api/ingest/pickups", json=PICKUP, headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_camera_source_identity_is_split_for_registry_display(client):
    payload = {
        "event_id": "status-1",
        "store_id": "store-001",
        "camera_id": "pi-02/cam-1",
        "state": "online",
        "reason": "ok",
        "ts": 1725800000.0,
    }
    response = client.post("/api/ingest/camera-status", json=payload, headers=HEADERS)
    assert response.status_code == 200
    rows = client.get("/api/cameras", headers=auth_headers(client)).json()
    row = next(item for item in rows if item["source_id"] == "pi-02/cam-1")
    assert row["pi_id"] == "pi-02"
    assert row["camera_id"] == "cam-1"


def test_snapshot_and_aoi_round_trip(client, tmp_path, monkeypatch):
    from hcdmap_backend.api import cameras as camera_api

    settings.camera_snapshot_dir = str(tmp_path)
    published = []
    monkeypatch.setattr(camera_api, "publish_camera_aoi", lambda pi, cam, pts: published.append((pi, cam, pts)))
    image = b"\xff\xd8test-jpeg\xff\xd9"
    uploaded = client.post(
        "/api/ingest/camera-snapshot?source_id=pi-03%2Fcam-2",
        content=image,
        headers={**HEADERS, "Content-Type": "image/jpeg"},
    )
    assert uploaded.status_code == 200
    user = auth_headers(client)
    fetched = client.get("/api/cameras/snapshot?source_id=pi-03%2Fcam-2", headers=user)
    assert fetched.content == image
    points = [[0.1, 0.1], [0.1, 0.9], [0.9, 0.9], [0.9, 0.1]]
    saved = client.put("/api/cameras/aoi?source_id=pi-03%2Fcam-2", json={"points": points}, headers=user)
    assert saved.status_code == 200
    assert published == [("pi-03", "cam-2", points)]
