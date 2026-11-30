from datetime import datetime

from sqlalchemy import Integer, SmallInteger, String, TIMESTAMP, func, text
from sqlalchemy.dialects.mysql import TINYINT
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nickname: Mapped[str] = mapped_column(String(12))
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password: Mapped[str] = mapped_column(String(64))
    permission: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    freeze: Mapped[int] = mapped_column(
        SmallInteger().with_variant(TINYINT(1), "mysql", "mariadb"), server_default=text("0")
    )
    jwt: Mapped[str] = mapped_column(String(512), server_default=text("''"))
    createtime: Mapped[datetime] = mapped_column(TIMESTAMP, server_default=func.now())
    updatetime: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), onupdate=func.now()
    )
