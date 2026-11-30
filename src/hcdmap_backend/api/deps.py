from __future__ import annotations

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..auth.accounts import session_user
from ..settings import settings

DbDep = Depends(get_db)


def require_service_token(authorization: str = Header(default="")) -> None:
    """Auth for the server -> backend ingest feed (shared secret)."""
    token = authorization.removeprefix("Bearer ").strip()
    if token != settings.service_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "bad service token")


def require_user(
    request: Request, authorization: str = Header(default=""), db: Session = Depends(get_db)
) -> dict:
    user = session_user(db, authorization)
    if request.method not in {"GET", "HEAD", "OPTIONS"} and user.permission != 1:
        raise HTTPException(403, "需要管理員權限")
    return {"sub": user.username, "role": "manager" if user.permission == 1 else "viewer"}


__all__ = ["get_db", "Session", "require_service_token", "require_user"]
