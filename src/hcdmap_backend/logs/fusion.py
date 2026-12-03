"""Fusion decisions from the server, as readable system-log rows (category `fusion`).

The source column holds the plate's gid, so searching a gid on the log page lists its whole
path: which Pi ID became which gid at each camera, colour changes, merges, and why it was
billed or not. Field meanings: `docs/api-contract.md`, `POST /api/ingest/fusion-trace`.
"""
from __future__ import annotations

from collections import deque

from .writer import record

RECENT_BATCHES = 2000
NOT_BILLED = {
    "unconfirmed": "只被一台鏡頭看過，不記帳",
    "turn": "在轉彎段消失，不記帳",
    "no_table": "該段沒有綁桌號，不記帳",
}
RESTARTS = {"start": "融合伺服器啟動", "reset": "手動清空追蹤狀態"}

_recent: deque[str] = deque(maxlen=RECENT_BATCHES)


def _plate(item: dict) -> str:
    plate_id = item.get("plate_id")
    seen = f" #{plate_id}" if plate_id is not None else ""
    return f"{item.get('camera_id') or '-'}{seen}（{item.get('class', '?')}）"


def describe(item: dict) -> tuple[str, str]:
    """(level, message) for one decision."""
    kind, gid = item.get("kind"), item.get("gid") or "-"
    if kind == "new":
        return "info", f"{_plate(item)} 新出現，暫定 {gid}"
    if kind == "handoff":
        skipped = f"，跳過 {item['skipped']}" if item.get("skipped") else ""
        return "info", (
            f"{_plate(item)} 接手 {gid}，來自 {item.get('from_camera')}{skipped}，"
            f"行車 {item.get('travel_s')}s（預估 {item.get('expected_s')}s）"
        )
    if kind == "twin":
        return "info", f"{_plate(item)} 同鏡頭重複編號（相隔 {item.get('gap_s')}s），併入 {gid}"
    if kind == "reacquire":
        return "info", f"{_plate(item)} 追丟後 {item.get('gap_s')}s 接回 {gid}"
    if kind == "class_changed":
        change = f"{item.get('from_class')} → {item.get('class')}"
        return "warn", f"{gid} 在 {_plate(item)} 變色：{change}"
    if kind == "merged":
        why = "追丟後的新編號" if item.get("reason") == "fragment" else "同一趟或遲到的暫定盤"
        return "info", (
            f"{item.get('orphan')}（{item.get('orphan_class')}，{item.get('camera_id')}）"
            f"併入 {gid}：{why}"
        )
    if kind == "left":
        waiting = "、".join(item.get("waiting_for") or []) or "-"
        return "info", (
            f"{gid} 離開 {_plate(item)}（{item.get('left_by')}），"
            f"等 {waiting} 最多 {item.get('wait_s')}s"
        )
    if kind == "decided":
        route = f"{item.get('camera_id')}→{item.get('next_camera') or '-'}"
        if item.get("billed"):
            return "info", (
                f"{gid}（{item.get('class')}）判定拿取 → {item.get('table_id')} 桌"
                f"（{route}，{item.get('method')}）"
            )
        reason = NOT_BILLED.get(item.get("reason"), item.get("reason"))
        return "warn", f"{gid}（{item.get('class')}）在 {route} 消失：{reason}"
    if kind == "map":
        return "warn", f"地圖換成 v{item.get('map_version')}，追蹤中的盤子保留"
    if kind == "restart":
        version = f" v{item['map_version']}" if item.get("map_version") is not None else ""
        why = RESTARTS.get(item.get("reason"), item.get("reason"))
        return "warn", f"{why}{version}，追蹤狀態重新開始"
    return "info", f"{gid} {kind}"


def record_batch(event_id: str, items: list[dict]) -> int:
    """Log a batch once: a retried POST of the same batch is ignored."""
    if event_id in _recent:
        return 0
    _recent.append(event_id)
    for item in items:
        level, message = describe(item)
        record("fusion", level, item.get("gid") or "server", message, item, item.get("ts"))
    return len(items)
