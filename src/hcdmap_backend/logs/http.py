"""Log every state-changing API call, every failure and every Pi/server feed call.

Read-only GETs from the dashboard poll constantly, so they are logged only when they fail.
An unhandled exception is logged with its traceback and answered with a JSON 500 that
carries an error ID the operator can search for in the log page.
"""
from __future__ import annotations

import time
import traceback
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .writer import record

READ_METHODS = {"GET", "HEAD", "OPTIONS"}
QUIET_PREFIXES = ("/api/logs",)
# Sent about once a second; its content is logged as `fusion` rows, so log only failures.
QUIET_INGEST = ("/api/ingest/fusion-trace",)


def category_for(path: str) -> str:
    if path.startswith("/api/ingest/camera-snapshot") or path.startswith("/api/cameras/"):
        return "pi"
    if path.startswith("/api/ingest/"):
        return "server"
    return "api"


def should_log(method: str, path: str, status: int) -> bool:
    if status >= 400:
        return True
    if path.startswith(QUIET_PREFIXES + QUIET_INGEST):
        return False
    return method not in READ_METHODS or path.startswith("/api/ingest/")


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        started = time.perf_counter()
        method, path = request.method, request.url.path
        try:
            response = await call_next(request)
        except Exception as error:  # noqa: BLE001 - turn every crash into a logged JSON 500
            error_id = uuid.uuid4().hex[:8]
            record("error", "error", path, f"[{error_id}] {method} {path} 未處理錯誤：{error}", {
                "error_id": error_id, "method": method, "query": str(request.url.query),
                "user": getattr(request.state, "username", None),
                "traceback": traceback.format_exc(limit=20),
            })
            return JSONResponse(
                {"detail": f"伺服器發生錯誤（紀錄編號 {error_id}）", "error_id": error_id},
                status_code=500,
            )
        status = response.status_code
        if should_log(method, path, status):
            level = "error" if status >= 500 else "warn" if status >= 400 else "info"
            record(category_for(path), level, path, f"{method} {path} → {status}", {
                "method": method, "status": status, "query": str(request.url.query),
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "user": getattr(request.state, "username", None),
                "client": request.client.host if request.client else None,
            })
        return response
