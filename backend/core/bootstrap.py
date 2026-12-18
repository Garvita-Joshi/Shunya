"""Startup bootstrap for Shunya SaaS authentication & RBAC (Phase C2.5)."""

from __future__ import annotations

from sqlalchemy import inspect

from backend.core.config import Settings, get_settings
from backend.core.database import Base, get_engine, get_session_factory
import backend.models  # noqa: F401
from backend.models import seed_roles_and_permissions
from backend.services.auth_service import provision_initial_admin
from backend.services.dev_seed import seed_dev_test_accounts


def bootstrap_saas_auth(settings: Settings | None = None) -> None:
    """Validate security invariants, ensure schema/roles exist, and optionally provision env Admin."""
    cfg = settings or get_settings()
    cfg.validate_startup_safety()

    engine = get_engine()
    existing_tables = set(inspect(engine).get_table_names())
    # Create tables automatically only on fresh/unmigrated DBs; Alembic-managed DBs use alembic upgrade head.
    if "alembic_version" not in existing_tables:
        Base.metadata.create_all(bind=engine)
    else:
        Base.metadata.create_all(bind=engine, checkfirst=True)

    with get_session_factory()() as db:
        seed_roles_and_permissions(db)
        db.commit()
        provision_initial_admin(db, settings=cfg)
        if cfg.app_env == "development":
            seed_dev_test_accounts(db, settings=cfg)
