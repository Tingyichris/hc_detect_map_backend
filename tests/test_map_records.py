import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from hcdmap_backend.api import maps
from hcdmap_backend.models import MapVersion


def test_overwrite_reload_and_delete(monkeypatch):
    engine = create_engine("sqlite://")
    MapVersion.__table__.create(engine)
    signals = []
    monkeypatch.setattr(maps, "publish_map_signal", lambda store, revision: signals.append(revision))
    user = {"sub": "editor"}

    with Session(engine) as db:
        original = maps.save_map({"map_id": "first", "map_name": "Original"}, user, db)
        maps.activate_map(original["version"], db, user)
        updated = maps.save_map({"map_id": "first", "map_name": "Updated"}, user, db)
        assert updated["active"]
        assert db.scalar(select(func.count()).select_from(MapVersion)) == 1
        assert maps.current_map(db)["map_name"] == "Updated"
        assert signals[-1] == updated["version"]

        with pytest.raises(HTTPException) as failure:
            maps.delete_map("first", db, user)
        assert failure.value.status_code == 409

        alternate = maps.save_map({"map_id": "second"}, user, db)
        maps.delete_map("second", db, user)
        assert [item["map_id"] for item in maps.list_maps(db)] == ["first"]
        recreated = maps.save_map({"map_id": "second"}, user, db)
        assert recreated["version"] > alternate["version"]


def test_saving_replaces_older_rows_of_the_same_map(monkeypatch):
    engine = create_engine("sqlite://")
    MapVersion.__table__.create(engine)
    monkeypatch.setattr(maps, "publish_map_signal", lambda store, revision: None)
    user = {"sub": "editor"}
    with Session(engine) as db:
        db.add_all([
            MapVersion(store_id="store-001", version=1, active=False, floorplan_image_id="",
                       doc={}),
            MapVersion(store_id="store-001", version=2, active=False, floorplan_image_id="",
                       doc={"map_id": "legacy", "map_name": "既有地圖"}),
        ])
        db.flush()
        maps.save_map({"map_id": "legacy", "map_name": "既有地圖"}, user, db)
        assert db.scalar(select(func.count()).select_from(MapVersion)) == 1
        assert [item["map_name"] for item in maps.list_maps(db)] == ["既有地圖"]
