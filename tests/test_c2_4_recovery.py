"""Phase C2.4 Account Recovery & Status Management Tests."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.core.config import ROOT_DIR
from backend.core.database import build_engine, build_session_factory, get_db
from backend.models import EmployeeProfile, Organisation, PasswordResetToken, User
from backend.routers.auth_v1 import router as auth_v1_router
from backend.services.auth_service import (
    create_employee_account,
    provision_initial_admin,
    register_organisation,
    utc_now,
)
from backend.services.recovery_service import (
    ResetDeliverySpy,
    initiate_employee_password_reset,
    set_reset_delivery_override,
    set_user_active_status,
    update_organisation_approval,
)


@pytest.fixture()
def c2_4_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "c2_4_recovery.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("PASSWORD_RESET_MAX_PER_HOUR", "5")

    cfg = AlembicConfig(str(ROOT_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")

    engine = build_engine(db_url)
    session_factory = build_session_factory(engine)
    reset_spy = ResetDeliverySpy()
    set_reset_delivery_override(reset_spy)

    test_app = FastAPI()
    test_app.include_router(auth_v1_router)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    test_app.dependency_overrides[get_db] = _override_db
    client = TestClient(test_app)

    with session_factory() as db:
        admin = provision_initial_admin(db, email="admin@shunya.test", password="AdminPass123")
        org, owner = register_organisation(
            db,
            name="Jaipur Royal",
            org_code="JPR",
            owner_name="Meera",
            email="meera@jpr.test",
            password="OrgPassword123",
        )
        assert admin is not None
        update_organisation_approval(db, organisation_id=org.id, decision="APPROVED", actor_user=admin)
        emp_user, emp_prof = create_employee_account(
            db,
            organisation_id=org.id,
            creator_user=owner,
            full_name="Aarav",
            email="aarav@jpr.test",
            password="EmpPassword123",
        )
        ids = {
            "admin_id": admin.id,
            "org_id": org.id,
            "owner_id": owner.id,
            "emp_id": emp_user.id,
            "emp_code": emp_prof.employee_code,
        }

    yield client, session_factory, reset_spy, ids

    set_reset_delivery_override(None)
    engine.dispose()


def test_public_password_reset_admin_org_only_no_enumeration_and_session_invalidation(c2_4_env) -> None:
    client, session_factory, reset_spy, _ = c2_4_env

    # Sign in as Organisation owner first to verify active session is invalidated on password reset
    login = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "meera@jpr.test", "password": "OrgPassword123"},
    )
    assert login.status_code == 200
    old_token = login.json()["access_token"]

    # Unknown email AND employee email return identical 200 generic message, but emit ZERO tokens!
    r_unknown = client.post("/api/v1/auth/password-reset/request", json={"email": "nobody@shunya.test"})
    r_emp = client.post("/api/v1/auth/password-reset/request", json={"email": "aarav@jpr.test"})
    assert r_unknown.status_code == 200
    assert r_emp.status_code == 200
    assert r_unknown.json() == r_emp.json()
    assert len(reset_spy.sent) == 0  # Employees cannot self-reset via public email recovery!

    # Organisation owner requests reset -> token dispatched & stored only as hash
    r_org = client.post("/api/v1/auth/password-reset/request", json={"email": "meera@jpr.test"})
    assert r_org.status_code == 200
    assert len(reset_spy.sent) == 1
    raw_token = reset_spy.sent[-1].token

    with session_factory() as db:
        row = db.scalars(select(PasswordResetToken)).first()
        assert row is not None
        assert row.token_hash != raw_token
        assert raw_token not in row.token_hash

    # Confirm password reset
    conf = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "NewOrgPassword456"},
    )
    assert conf.status_code == 200

    # Reuse of reset token is rejected
    reuse = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "AnotherPass789"},
    )
    assert reuse.status_code == 400

    # Prior access token AND refresh session are invalidated!
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_token}"}).status_code == 401
    assert client.post("/api/v1/auth/refresh").status_code == 401

    # Old password fails; new password works
    assert (
        client.post(
            "/api/v1/auth/organisation/login",
            json={"email": "meera@jpr.test", "password": "OrgPassword123"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/organisation/login",
            json={"email": "meera@jpr.test", "password": "NewOrgPassword456"},
        ).status_code
        == 200
    )


def test_expired_reset_token_rejected(c2_4_env) -> None:
    client, session_factory, reset_spy, _ = c2_4_env
    client.post("/api/v1/auth/password-reset/request", json={"email": "admin@shunya.test"})
    raw_token = reset_spy.sent[-1].token

    with session_factory() as db:
        row = db.scalars(select(PasswordResetToken).order_by(PasswordResetToken.id.desc())).first()
        assert row is not None
        row.expires_at = utc_now() - timedelta(minutes=5)
        db.commit()

    resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "NewAdminPass456"},
    )
    assert resp.status_code == 400


def test_employee_org_initiated_reset_first_login_change_and_deactivation(c2_4_env) -> None:
    client, session_factory, _, ids = c2_4_env

    # Employee logs in with initial password (must_change_password == True)
    emp_login = client.post(
        "/api/v1/auth/employee/login",
        json={"employee_code": ids["emp_code"], "password": "EmpPassword123"},
    )
    assert emp_login.status_code == 200
    assert emp_login.json()["must_change_password"] is True
    emp_token = emp_login.json()["access_token"]

    # Employee changes own password -> clears must_change_password & rotates session
    chg = client.post(
        "/api/v1/auth/password/change",
        headers={"Authorization": f"Bearer {emp_token}"},
        json={"current_password": "EmpPassword123", "new_password": "EmpChanged789"},
    )
    assert chg.status_code == 200
    assert chg.json()["user"]["employee"]["must_change_password"] is False
    new_emp_token = chg.json()["access_token"]
    # Old token invalidated immediately
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {emp_token}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_emp_token}"}).status_code == 200

    # Organisation initiates employee password reset -> invalidates active sessions & issues reset token
    with session_factory() as db:
        owner = db.get(User, ids["owner_id"])
        assert owner is not None
        _, emp_reset_token = initiate_employee_password_reset(
            db,
            organisation_id=ids["org_id"],
            employee_user_id=ids["emp_id"],
            actor_user=owner,
        )

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_emp_token}"}).status_code == 401

    # Employee confirms org-initiated reset token
    conf = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": emp_reset_token, "new_password": "EmpRecovered999"},
    )
    assert conf.status_code == 200

    # Login with recovered password works
    emp_login2 = client.post(
        "/api/v1/auth/employee/login",
        json={"employee_code": ids["emp_code"], "password": "EmpRecovered999"},
    )
    assert emp_login2.status_code == 200
    assert emp_login2.json()["must_change_password"] is False
    active_token = emp_login2.json()["access_token"]

    # Deactivating employee immediately revokes session and blocks login
    with session_factory() as db:
        owner = db.get(User, ids["owner_id"])
        assert owner is not None
        set_user_active_status(db, target_user_id=ids["emp_id"], is_active=False, actor_user=owner)
        prof = db.scalar(select(EmployeeProfile).where(EmployeeProfile.user_id == ids["emp_id"]))
        assert prof is not None and prof.is_active is False and prof.deactivated_at is not None

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {active_token}"}).status_code == 403
    assert (
        client.post(
            "/api/v1/auth/employee/login",
            json={"employee_code": ids["emp_code"], "password": "EmpRecovered999"},
        ).status_code
        == 403
    )

    # Suspending organisation revokes owner's session and blocks login
    with session_factory() as db:
        admin = db.get(User, ids["admin_id"])
        assert admin is not None
        update_organisation_approval(
            db, organisation_id=ids["org_id"], decision="SUSPENDED", actor_user=admin, reason="Audit hold"
        )
        org = db.get(Organisation, ids["org_id"])
        assert org is not None and org.approval_status == "SUSPENDED"

    assert (
        client.post(
            "/api/v1/auth/organisation/login",
            json={"email": "meera@jpr.test", "password": "OrgPassword123"},
        ).status_code
        == 403
    )
