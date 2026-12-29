"""System log: MQTT lifecycle pairing, request/error logging and the manager-only query API."""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hcdmap_backend.api.deps import get_db
from hcdmap_backend.app import create_app
from hcdmap_backend.auth.accounts import password_hash
from hcdmap_backend.logs import writer
from hcdmap_backend.logs.mqtt_listener import MqttTrafficLog
from hcdmap_backend.models import Base, TableSeat
from hcdmap_backend.models.user import User
from hcdmap_backend.settings import settings

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestSession = sessionmaker(bind=engine)
Base.metadata.create_all(engine)
with TestSession() as db:
    for name, permission in (("boss", 1), ("floor", 0)):
        db.add(User(username=name, nickname=name, password=password_hash(f"{name}-password-1"),
                    permission=permission))
    db.add(TableSeat(store_id="store-001", code="3", name="3"))
    db.commit()


def _override_db():
    db = TestSession()
    try:
        yield db
        db.commit()
    finally:
        db.close()


def _client(name: str) -> tuple[TestClient, dict]:
    app = create_app()
    app.dependency_overrides[get_db] = _override_db

    @app.get("/api/crash-for-test")
    def crash():
        raise RuntimeError("boom")

    client = TestClient(app, raise_server_exceptions=False)
    login = {"username": name, "password": f"{name}-password-1"}
    token = client.post("/api/auth/login", json=login).json()["token"]
    return client, {"Authorization": "Bearer " + token}


def test_mqtt_exit_is_paired_with_its_entry():
    writer._buffer.clear()
    traffic = MqttTrafficLog()
    topic = "sushi/pi-a/events/cam-2"
    traffic.handle(topic, b'{"event":"entry","plate_id":7,"class":"yellow"}', 100.0)
    traffic.handle(topic, b'{"event":"exit","plate_id":7,"class":"yellow"}', 104.5)
    traffic.handle("sushi/pi-a/status/cam-2", b'{"state":"offline","reason":"lwt"}', 105.0)
    entry, left, status = list(writer._buffer)
    assert entry["message"] == "cam-2 盤子 #7（yellow） 進入"
    assert left["detail"]["entered_at"] == 100.0 and left["detail"]["duration_s"] == 4.5
    assert (status["level"], status["message"]) == ("warn", "cam-2 鏡頭離線")


def test_recognised_dish_is_logged_by_name():
    writer._buffer.clear()
    body = '{"event":"update","plate_id":7,"class":"red","dish":"d005","dish_name":"鮭魚"}'
    MqttTrafficLog().handle("sushi/pi-a/events/cam-2", body.encode(), 100.0)
    [row] = list(writer._buffer)
    assert row["message"] == "cam-2 盤子 #7（red） 認出菜名：鮭魚"


def test_actions_and_crashes_are_logged_and_readable_by_managers_only():
    writer._buffer.clear()
    client, headers = _client("boss")
    assert client.post("/api/sessions/3/open", headers=headers).status_code == 200
    client.get("/api/sessions", headers=headers)
    crashed = client.get("/api/crash-for-test", headers=headers)
    assert crashed.status_code == 500 and crashed.json()["error_id"]
    writer.flush(TestSession)

    logs = client.get("/api/logs", headers=headers).json()["items"]
    messages = [row["message"] for row in logs]
    assert any(m.startswith("POST /api/sessions/3/open → 200") for m in messages)
    assert not any(m.startswith("GET /api/sessions ") for m in messages)
    error_id = crashed.json()["error_id"]
    errors = client.get(f"/api/logs?q={error_id}", headers=headers).json()["items"]
    assert errors[0]["detail"]["error_id"] == crashed.json()["error_id"]
    opened = next(row for row in logs if "/open" in row["message"])
    assert opened["detail"]["user"] == "boss"

    viewer, viewer_headers = _client("floor")
    assert viewer.get("/api/logs", headers=viewer_headers).status_code == 403


def test_frontend_errors_are_recorded():
    writer._buffer.clear()
    client, headers = _client("floor")
    body = {"message": "TypeError: x is undefined", "page": "/orders"}
    assert client.post("/api/logs/client", json=body, headers=headers).status_code == 204
    [row] = [row for row in writer._buffer if row["category"] == "client"]
    assert row["source"] == "/orders" and row["detail"]["user"] == "floor"


def test_fusion_decisions_are_logged_once_under_their_gid():
    writer._buffer.clear()
    client = TestClient(create_app())
    batch = {"event_id": "trace-1", "store_id": "store-001", "items": [
        {"ts": 10.0, "kind": "handoff", "gid": "p_000002", "camera_id": "cam-3",
         "from_camera": "cam-2", "skipped": None, "travel_s": 3.8, "expected_s": 6.1,
         "source": "pi-a/cam-1", "plate_id": 569, "class": "orange"},
        {"ts": 20.0, "kind": "decided", "gid": "p_000002", "camera_id": "cam-3",
         "next_camera": "cam-4", "class": "orange", "billed": False, "reason": "unconfirmed"},
    ]}
    headers = {"Authorization": "Bearer " + settings.service_token}
    for _ in range(2):  # a retried batch is not logged twice
        response = client.post("/api/ingest/fusion-trace", json=batch, headers=headers)
        assert response.status_code == 200

    handoff, decided = list(writer._buffer)
    assert (handoff["category"], handoff["source"], handoff["ts"]) == ("fusion", "p_000002", 10.0)
    assert "來自 cam-2" in handoff["message"] and "行車 3.8s" in handoff["message"]
    assert decided["level"] == "warn" and "只被一台鏡頭看過" in decided["message"]
