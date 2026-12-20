"""SQLAlchemy 2.x engine, declarative Base, and session lifecycle utilities."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from sqlalchemy import Engine, MetaData, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import QueuePool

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


def normalize_database_url(database_url: str | None = None) -> str:
    """Normalize PostgreSQL URLs to use psycopg v3 while keeping SQLite defaults unchanged."""
    url = (database_url or get_settings().database_url).strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+" not in url.split("://", 1)[0]:
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def build_engine(database_url: str | None = None, *, echo: bool = False) -> Engine:
    """Create a configured SQLAlchemy Engine (SQLite FK pragmas or PostgreSQL QueuePool)."""
    cfg = get_settings()
    url = normalize_database_url(database_url)
    connect_args: dict[str, Any] = {}
    engine_kwargs: dict[str, Any] = {"echo": echo, "future": True}

    if url.startswith("sqlite"):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        connect_args["check_same_thread"] = False
    elif url.startswith("postgresql"):
        engine_kwargs.update(
            {
                "poolclass": QueuePool,
                "pool_size": cfg.db_pool_size,
                "max_overflow": cfg.db_max_overflow,
                "pool_timeout": cfg.db_pool_timeout,
                "pool_recycle": cfg.db_pool_recycle,
                "pool_pre_ping": True,
            }
        )

    engine = create_engine(url, connect_args=connect_args, **engine_kwargs)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def check_database_health(engine: Engine | None = None) -> dict[str, Any]:
    """Execute a lightweight SELECT 1 probe for readiness checks."""
    target = engine or get_engine()
    dialect = target.dialect.name
    with target.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "dialect": dialect}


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
