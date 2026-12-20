"""Configure the shared PostgreSQL engine, Redis cache, and request sessions."""

import os
from datetime import UTC, datetime
from typing import Annotated, TypeAlias
from uuid import uuid4

from fastapi import Depends
from redis import Redis
from sqlalchemy import DateTime, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
cache = Redis.from_url(
    os.environ["REDIS_URL"],
    decode_responses=True,
    socket_connect_timeout=3,
    socket_timeout=3,
)


def now():
    """Return timezone-aware UTC time for persisted timestamps and expiry checks."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Base SQLAlchemy metadata collection used by application models."""

    pass


class Record(Base):
    """Common primary key and UTC creation timestamp inherited by database rows."""

    __abstract__ = True
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


def session():
    """Yield one SQLAlchemy session and close it after the request completes."""
    with Session(engine, expire_on_commit=False) as db:
        yield db


DB: TypeAlias = Annotated[Session, Depends(session)]
