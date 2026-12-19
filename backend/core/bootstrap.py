"""Startup bootstrap for Shunya SaaS authentication & RBAC (Phase C2.5)."""

from __future__ import annotations

from sqlalchemy import inspect, text

from backend.core.config import Settings, get_settings
from backend.core.database import Base, get_engine, get_session_factory
import backend.models  # noqa: F401
from backend.models import seed_roles_and_permissions
from backend.services.dev_seed import (
    disable_dev_test_accounts_outside_dev,
    seed_dev_test_accounts,
)


def _ensure_guest_profile_columns(engine) -> None:
    """Idempotently add seating comfort/VIP flag columns on existing SQLite/Postgres DBs."""
    inspector = inspect(engine)
    if "guest_profiles" not in inspector.get_table_names():
        return
    existing_cols = {c["name"] for c in inspector.get_columns("guest_profiles")}
    needed = ("wheelchair", "elderly", "grandparent", "prefers_warm", "vip")
    missing = [col for col in needed if col not in existing_cols]
    if not missing:
        return
    with engine.begin() as conn:
        for col in missing:
            conn.execute(
                text(f"ALTER TABLE guest_profiles ADD COLUMN {col} BOOLEAN NOT NULL DEFAULT FALSE")
            )


def bootstrap_saas_auth(settings: Settings | None = None) -> None:
    """Validate security invariants, ensure schema/roles exist, and seed local dev accounts."""
    cfg = settings or get_settings()
    cfg.validate_startup_safety()

    engine = get_engine()
    existing_tables = set(inspect(engine).get_table_names())
    # Create tables automatically ONLY on unmigrated/fresh dev DBs; Alembic-managed DBs use migrations.
    if "alembic_version" not in existing_tables:
        Base.metadata.create_all(bind=engine)
    _ensure_guest_profile_columns(engine)

    with get_session_factory()() as db:
        seed_roles_and_permissions(db)
        db.commit()
        if cfg.app_env == "development":
            seed_dev_test_accounts(db, settings=cfg)
        else:
            disable_dev_test_accounts_outside_dev(db, settings=cfg)
