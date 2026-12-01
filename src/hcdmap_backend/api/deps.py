from __future__ import annotations

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..auth.accounts import session_user
from ..db import get_db
from ..settings import settings

DbDep = Depends(get_db)


def require_service_token(authorization: str = Header(default="")) -> None:
    """Auth for the server -> backend ingest feed (shared secret)."""
    token = authorization.removeprefix("Bearer ").strip()
    if token != settings.service_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "bad service token")


def require_signed_in(
    request: Request, authorization: str = Header(default=""), db: Session = Depends(get_db)
) -> dict:
    """Any signed-in staff member, viewers included: floor operations such as opening a table."""
    user = session_user(db, authorization)
    request.state.username = user.username  # shown in the system log
    return {"sub": user.username, "role": "manager" if user.permission == 1 else "viewer"}


def require_user(request: Request, user: dict = Depends(require_signed_in)) -> dict:
    """Viewers may read; every other method needs a manager."""
    if request.method not in {"GET", "HEAD", "OPTIONS"} and user["role"] != "manager":
        raise HTTPException(403, "需要管理員權限")
    return user


def require_manager(user: dict = Depends(require_signed_in)) -> dict:
    if user["role"] != "manager":
        raise HTTPException(403, "需要管理員權限")
    return user


__all__ = [
    "get_db", "Session", "require_service_token", "require_signed_in", "require_user",
    "require_manager",
]
