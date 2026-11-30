import argparse
from getpass import getpass

from sqlalchemy.exc import IntegrityError

from ..db import get_db
from ..models.user import User
from .accounts import password_hash


def main():
    parser = argparse.ArgumentParser(description="Create a dashboard account")
    parser.add_argument("username")
    parser.add_argument("nickname")
    parser.add_argument("--manager", action="store_true")
    args = parser.parse_args()
    username, nickname = args.username.strip(), args.nickname.strip()
    if not 1 <= len(username) <= 64 or not 1 <= len(nickname) <= 12:
        parser.error("帳號最多 64 字，暱稱最多 12 字")
    password = getpass("密碼：")
    if password != getpass("確認密碼："):
        parser.error("兩次密碼不同")
    try:
        digest = password_hash(password)
    except ValueError as error:
        parser.error(str(error))
    source = get_db()
    db = next(source)
    try:
        db.add(User(username=username, nickname=nickname, password=digest, permission=int(args.manager)))
        db.commit()
    except IntegrityError:
        db.rollback()
        parser.error("帳號已存在")
    finally:
        source.close()


if __name__ == "__main__":
    main()
