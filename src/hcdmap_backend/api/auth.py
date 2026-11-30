from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth.accounts import authenticate, open_session, session_user
from .deps import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=72)


@router.post("/login")
def login(body: Credentials, db: Session = Depends(get_db)) -> dict:
    user = authenticate(db, body.username.strip(), body.password)
    token = open_session(user)
    db.flush()
    return {"token": token, "nickname": user.nickname, "permission": user.permission}


@router.post("/logout")
def logout(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> dict:
    user = session_user(db, authorization)
    user.jwt = ""
    db.flush()
    return {"status": "ok"}
