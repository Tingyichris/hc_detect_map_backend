"""Viewers may open a table but not change anything else."""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hcdmap_backend.api.deps import get_db
from hcdmap_backend.app import create_app
from hcdmap_backend.auth.accounts import password_hash
from hcdmap_backend.models import Base
from hcdmap_backend.models.table_seat import TableSeat
from hcdmap_backend.models.user import User

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestSession = sessionmaker(bind=engine)
Base.metadata.create_all(engine)
with TestSession() as db:
    db.add(User(
        username="viewer", nickname="Viewer",
        password=password_hash("viewer-password"), permission=0,
    ))
    db.add(TableSeat(store_id="store-001", code="8", name="8"))
    db.commit()


def _override_db():
    db = TestSession()
    try:
        yield db
        db.commit()
    finally:
        db.close()


def _viewer_client() -> tuple[TestClient, dict]:
    app = create_app()
    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)
    credentials = {"username": "viewer", "password": "viewer-password"}
    response = client.post("/api/auth/login", json=credentials)
    assert response.status_code == 200
    return client, {"Authorization": "Bearer " + response.json()["token"]}


def test_viewer_can_open_a_table():
    client, headers = _viewer_client()
    response = client.post("/api/sessions/8/open", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "open"
    listed = client.get("/api/sessions?status=open", headers=headers).json()
    assert [row["table_id"] for row in listed] == ["8"]


def test_viewer_still_cannot_close_a_table():
    client, headers = _viewer_client()
    assert client.post("/api/sessions/9/close", headers=headers).status_code == 403


def test_open_requires_sign_in():
    app = create_app()
    app.dependency_overrides[get_db] = _override_db
    assert TestClient(app).post("/api/sessions/10/open").status_code == 401
