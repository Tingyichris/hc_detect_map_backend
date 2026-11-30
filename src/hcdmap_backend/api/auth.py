from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth.accounts import authenticate, open_session, password_hash, session_user
from ..models.user import User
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


def current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    return session_user(db, authorization)


def manager(user: User = Depends(current_user)) -> User:
    if user.permission != 1:
        raise HTTPException(403, "需要管理員權限")
    return user


def user_info(user: User) -> dict:
    return {"id": user.id, "username": user.username, "nickname": user.nickname,
            "permission": user.permission, "freeze": bool(user.freeze)}


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return user_info(user)


class UserChanges(BaseModel):
    nickname: str = Field(min_length=1, max_length=12, pattern=r"\S")
    permission: int = Field(ge=0, le=1, strict=True)
    freeze: bool = False
    password: str | None = Field(default=None, max_length=72)


class NewUser(UserChanges):
    username: str = Field(min_length=1, max_length=64, pattern=r"\S")
    password: str = Field(min_length=1, max_length=72)


def digest(password: str) -> str:
    try:
        return password_hash(password)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/users")
def users(_: User = Depends(manager), db: Session = Depends(get_db)) -> list[dict]:
    return [user_info(user) for user in db.scalars(select(User).order_by(User.username)).all()]


@router.post("/users", status_code=201)
def add_user(body: NewUser, _: User = Depends(manager), db: Session = Depends(get_db)) -> dict:
    user = User(username=body.username.strip(), nickname=body.nickname.strip(),
                password=digest(body.password), permission=body.permission, freeze=int(body.freeze))
    db.add(user)
    try:
        db.flush()
    except IntegrityError as error:
        raise HTTPException(409, "帳號已存在") from error
    return user_info(user)


@router.put("/users/{user_id}")
def update_user(user_id: int, body: UserChanges, actor: User = Depends(manager),
                db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "找不到帳號")
    if user.id == actor.id and (body.freeze or body.permission != 1):
        raise HTTPException(409, "無法停用自己或取消自己的管理權限")
    if body.password:
        user.password = digest(body.password)
    if body.password or body.freeze or user.permission != body.permission:
        user.jwt = ""
    user.nickname = body.nickname.strip()
    user.permission = body.permission
    user.freeze = int(body.freeze)
    db.flush()
    return user_info(user)
