from __future__ import annotations


def main() -> None:
    import uvicorn

    from .db import SessionLocal
    from .logs import mqtt_listener, writer
    from .settings import settings

    writer.start(SessionLocal)
    if settings.log_mqtt:
        mqtt_listener.start()
    uvicorn.run(
        "hcdmap_backend.app:app",
        host=settings.http_host,
        port=settings.http_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
