"""Backend settings: values from `constants.py`, overridable by HCDMAP_* env vars (start.py)."""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

from . import constants as C


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HCDMAP_", extra="ignore")

    db_url: str = C.DB_URL
    store_id: str = C.STORE_ID
    mqtt_host: str = C.MQTT_HOST
    mqtt_port: int = C.MQTT_PORT
    mqtt_username: str = C.MQTT_USERNAME
    mqtt_password: str = C.MQTT_PASSWORD
    http_host: str = C.HTTP_HOST
    http_port: int = C.HTTP_PORT
    service_token: str = C.SERVICE_TOKEN
    floorplan_dir: str = C.FLOORPLAN_DIR
    camera_snapshot_dir: str = C.CAMERA_SNAPSHOT_DIR
    cors_origins: str = C.CORS_ORIGINS
    log_retention_days: int = C.LOG_RETENTION_DAYS
    log_mqtt: bool = C.LOG_MQTT

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
