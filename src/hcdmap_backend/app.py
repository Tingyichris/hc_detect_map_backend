from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import (
    anomalies,
    auth,
    cameras,
    classes,
    corrections,
    floorplans,
    health,
    ingest,
    logs,
    maps,
    pickups,
    review,
    session_open,
    sessions,
    table_seats,
    table_status,
)
from .logs import http as http_logging
from .settings import settings

ROUTERS = (
    ingest.router,
    auth.router,
    maps.router,
    session_open.router,
    sessions.router,
    table_status.router,
    table_seats.router,
    pickups.router,
    cameras.router,
    classes.router,
    anomalies.router,
    review.router,
    corrections.router,
    floorplans.router,
    health.router,
    logs.router,
)


def create_app() -> FastAPI:
    app = FastAPI(title="hcdmap-backend", version="0.1.0")
    http_logging.install(app)  # inside CORS, so error responses still carry CORS headers
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for router in ROUTERS:
        app.include_router(router)
    return app


app = create_app()
