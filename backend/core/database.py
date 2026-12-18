"""SQLAlchemy 2.x engine, declarative Base, and session lifecycle utilities."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from sqlalchemy import Engine, MetaData, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import DATA_DIR, get_settings

# Deterministic constraint naming convention so Alembic migrations work identically on SQLite & PostgreSQL
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Shared SQLAlchemy 2.x Declarative Base for all Shunya SaaS ORM models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def build_engine(database_url: str | None = None, *, echo: bool = False) -> Engine:
    """Create a configured SQLAlchemy Engine (enforcing SQLite foreign keys automatically)."""
    url = database_url or get_settings().database_url
    connect_args: dict[str, Any] = {}

    if url.startswith("sqlite"):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        connect_args["check_same_thread"] = False

    engine = create_engine(url, echo=echo, future=True, connect_args=connect_args)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a SQLAlchemy 2.x session factory bound to the given engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


_default_engine: Engine | None = None
_default_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _default_engine, _default_session_factory
    if _default_engine is None:
        _default_engine = build_engine()
        _default_session_factory = build_session_factory(_default_engine)
    return _default_engine


def get_session_factory() -> sessionmaker[Session]:
    global _default_session_factory
    if _default_session_factory is None:
        get_engine()
    assert _default_session_factory is not None
    return _default_session_factory


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a scoped SQLAlchemy Session."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()
