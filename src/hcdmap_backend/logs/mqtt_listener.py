"""Record the Pis' plate lifecycle and camera status MQTT traffic in the system log.

Each exit/catch is paired with the plate's entry on the same camera, so the log shows when
the plate entered, when it left and how long it was in view.
"""
from __future__ import annotations

import json
import time

from ..settings import settings
from .writer import record

TOPICS = [("sushi/+/events/+", 1), ("sushi/+/status/+", 1)]
ENTRY_MEMORY_S = 600.0
END_MESSAGES = {"exit": "離開", "catch": "判定被取走"}


class MqttTrafficLog:
    def __init__(self) -> None:
        self.entries: dict[tuple[str, str, object], float] = {}

    def handle(self, topic: str, raw: bytes, now: float) -> None:
        parts = topic.split("/")
        if len(parts) != 4:
            return
        _, pi_id, kind, camera_id = parts
        source = f"{pi_id}/{camera_id}"
        try:
            payload = json.loads(raw)
        except ValueError:
            record("mqtt", "warn", source, f"{camera_id} 收到無法解析的訊息",
                   {"topic": topic, "raw": raw[:500].decode(errors="replace")}, now)
            return
        if kind == "status":
            state = payload.get("state", "?")
            online = state == "online"
            record("mqtt", "info" if online else "warn", source,
                   f"{camera_id} 鏡頭{'上線' if online else '離線'}",
                   {"topic": topic, **payload}, now)
        elif kind == "events":
            self._plate_event(topic, source, camera_id, payload, now)

    def _plate_event(self, topic, source, camera_id, payload, now) -> None:
        event, plate_id = payload.get("event"), payload.get("plate_id")
        key = (source, camera_id, plate_id)
        detail = {"topic": topic, **payload}
        label = f"{camera_id} 盤子 #{plate_id}（{payload.get('class', '?')}）"
        if event == "entry":
            self.entries[key] = now
            record("mqtt", "info", source, f"{label} 進入", detail, now)
        elif event in END_MESSAGES:
            entered_at = self.entries.pop(key, None)
            detail.update(entered_at=entered_at, left_at=now,
                          duration_s=round(now - entered_at, 2) if entered_at else None)
            record("mqtt", "info", source, f"{label} {END_MESSAGES[event]}", detail, now)
        elif event == "update" and payload.get("dish"):
            dish = payload.get("dish_name") or payload["dish"]
            record("mqtt", "info", source, f"{label} 認出菜名：{dish}", detail, now)
        else:
            record("mqtt", "info", source, f"{label} {event}", detail, now)
        if len(self.entries) > 2000:
            self.entries = {k: t for k, t in self.entries.items() if now - t < ENTRY_MEMORY_S}


def start() -> None:
    """Subscribe in paho's background thread; reconnects automatically."""
    import paho.mqtt.client as mqtt

    traffic = MqttTrafficLog()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id=f"hcdmap-backend-log-{int(time.time())}")
    if settings.mqtt_username:
        client.username_pw_set(settings.mqtt_username, settings.mqtt_password)

    def on_connect(cl, _userdata, _flags, reason, _props):
        record("mqtt", "info", "broker", f"MQTT 已連線（{reason}）")
        cl.subscribe(TOPICS)

    def on_disconnect(_cl, _userdata, _flags, reason, _props):
        record("mqtt", "warn", "broker", f"MQTT 連線中斷（{reason}）")

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = lambda _cl, _u, message: traffic.handle(
        message.topic, message.payload, time.time())
    client.connect_async(settings.mqtt_host, settings.mqtt_port)
    client.loop_start()
