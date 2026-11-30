import base64
import binascii
import hashlib
import hmac
import secrets
import time

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.user import User

_SESSION_SECONDS = 8 * 60 * 60


def derive(password: bytes, salt: bytes) -> bytes:
    return hashlib.scrypt(password, salt=salt, n=2**16, r=8, p=2, dklen=32, maxmem=128 * 1024**2)


def password_hash(password: str) -> str:
    value = password.encode()
    if not 12 <= len(value) <= 72:
        raise ValueError("密碼須為 12 至 72 bytes")
    salt = secrets.token_bytes(16)
    return base64.b64encode(salt + derive(value, salt)).decode()


def authenticate(db: Session, username: str, password: str) -> User:
    user = db.scalar(select(User).where(User.username == username))
    value = password.encode()
    try:
        stored = base64.b64decode(user.password, validate=True) if user else bytes(48)
    except (ValueError, binascii.Error):
        stored = bytes(48)
    if len(stored) != 48:
        stored = bytes(48)
    if not value or len(value) > 72:
        raise HTTPException(401, "帳號或密碼錯誤")
    valid = hmac.compare_digest(derive(value, stored[:16]), stored[16:])
    if not valid or not user or user.freeze:
        raise HTTPException(401, "帳號或密碼錯誤")
    return user


def fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def open_session(user: User) -> str:
    token = f"{user.id}.{secrets.token_urlsafe(32)}"
    user.jwt = f"{int(time.time()) + _SESSION_SECONDS}:{fingerprint(token)}"
    return token


def session_user(db: Session, authorization: str) -> User:
    denied = HTTPException(401, "請重新登入")
    if not authorization.startswith("Bearer "):
        raise denied
    token = authorization[7:]
    identity, _, secret = token.partition(".")
    if not identity.isascii() or not identity.isdecimal() or len(identity) > 10 or len(secret) != 43:
        raise denied
    user = db.get(User, int(identity))
    if not user or user.freeze or not user.jwt:
        raise denied
    expiry, _, digest = user.jwt.partition(":")
    if not expiry.isdecimal() or int(expiry) <= time.time() or not hmac.compare_digest(digest, fingerprint(token)):
        raise denied
    return user
