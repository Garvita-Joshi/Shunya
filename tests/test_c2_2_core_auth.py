"""Phase C2.2 Core Authentication Tests: Argon2id, Admin/Org/Employee login, OTP, JWT + Refresh Cookies."""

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
from backend.core.security import hash_password, validate_password_strength, verify_password
from backend.models import AuthSession, Organisation, User, seed_roles_and_permissions
from backend.routers.auth_v1 import router as auth_v1_router
from backend.services.auth_service import (
    create_employee_account,
    provision_initial_admin,
    utc_now,
)


@pytest.fixture()
def c2_2_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "c2_2_auth.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("MAX_FAILED_LOGINS", "3")

    cfg = AlembicConfig(str(ROOT_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")

    engine = build_engine(db_url)
    session_factory = build_session_factory(engine)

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

    yield client, session_factory

    engine.dispose()


def test_argon2id_password_hashing_and_strength() -> None:
    with pytest.raises(ValueError):
        validate_password_strength("short1A")
    with pytest.raises(ValueError):
        validate_password_strength("alllowercase1")
    validate_password_strength("RoyalPass123")

    hashed = hash_password("RoyalPass123")
    assert hashed.startswith("$argon2id$")
    assert "RoyalPass123" not in hashed
    assert verify_password("RoyalPass123", hashed) is True
    assert verify_password("WrongPass123", hashed) is False


def test_admin_provisioning_login_lockout_and_no_public_registration(c2_2_env) -> None:
    client, session_factory = c2_2_env
    with session_factory() as db:
        admin = provision_initial_admin(
            db,
            email="root@shunya.test",
            password="AdminStrong123",
            full_name="Root Admin",
        )
        assert admin is not None
        assert admin.password_hash is not None
        assert admin.password_hash.startswith("$argon2id$")
        # Idempotent second call returns same user
        admin2 = provision_initial_admin(
            db,
            email="root@shunya.test",
            password="AdminStrong123",
        )
        assert admin2 is not None and admin2.id == admin.id

    # No public admin registration route exists
    assert client.post("/api/v1/auth/admin/register", json={}).status_code == 404

    # Failed login attempts lock account after MAX_FAILED_LOGINS=3
    for _ in range(3):
        r = client.post(
            "/api/v1/auth/admin/login",
            json={"email": "root@shunya.test", "password": "WrongPassword9"},
        )
        assert r.status_code == 401

    locked = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "root@shunya.test", "password": "AdminStrong123"},
    )
    assert locked.status_code == 429

    # Clear lock in DB and verify valid login sets HttpOnly refresh cookie + Bearer JWT
    with session_factory() as db:
        u = db.scalar(select(User).where(User.email == "root@shunya.test"))
        assert u is not None
        u.locked_until = None
        u.failed_login_attempts = 0
        db.commit()

    ok = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "root@shunya.test", "password": "AdminStrong123"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["user"]["role"] == "admin"
    assert "password_hash" not in body["user"]
    assert "shunya_refresh_token" in ok.cookies

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "root@shunya.test"


def test_organisation_registration_pending_status_and_employee_id_login(c2_2_env) -> None:
    client, session_factory = c2_2_env

    reg = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Royal Bandhan Events",
            "org_code": "rbe",
            "owner_name": "Meera Rathore",
            "email": "meera@royalbandhan.test",
            "password": "OrgPassword123",
            "city": "Jaipur",
        },
    )
    assert reg.status_code == 201
    org_data = reg.json()["organisation"]
    assert org_data["org_code"] == "RBE"
    assert org_data["approval_status"] == "PENDING_APPROVAL"

    # Duplicate org_code rejected
    dup = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Another Org",
            "org_code": "RBE",
            "owner_name": "Someone Else",
            "email": "other@org.test",
            "password": "OrgPassword123",
        },
    )
    assert dup.status_code == 409

    # Pending org can log in to view its PENDING_APPROVAL status, but cannot create employees yet
    login = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "meera@royalbandhan.test", "password": "OrgPassword123"},
    )
    assert login.status_code == 200
    assert login.json()["approval_status"] == "PENDING_APPROVAL"

    with session_factory() as db:
        owner = db.scalar(select(User).where(User.email == "meera@royalbandhan.test"))
        org = db.scalar(select(Organisation).where(Organisation.org_code == "RBE"))
        assert owner is not None and org is not None

        with pytest.raises(Exception) as exc_info:
            create_employee_account(
                db,
                organisation_id=org.id,
                creator_user=owner,
                full_name="Aarav Sharma",
                email="aarav@rbe.test",
                password="EmpPassword123",
            )
        assert "APPROVED" in str(exc_info.value)

        # Approve org, then create two employees -> RBE-0001 and RBE-0002
        org.approval_status = "APPROVED"
        db.commit()

        emp1_user, emp1_prof = create_employee_account(
            db,
            organisation_id=org.id,
            creator_user=owner,
            full_name="Aarav Sharma",
            email="aarav@rbe.test",
            password="EmpPassword123",
            designation="Lead Coordinator",
        )
        _, emp2_prof = create_employee_account(
            db,
            organisation_id=org.id,
            creator_user=owner,
            full_name="Neha Jain",
            email="neha@rbe.test",
            password="EmpPassword123",
        )
        assert emp1_prof.employee_code == "RBE-0001"
        assert emp2_prof.employee_code == "RBE-0002"
        assert emp1_user.password_hash != "EmpPassword123"

    # Employee login via globally unique Employee ID + Password (case-insensitive normalized)
    emp_login = client.post(
        "/api/v1/auth/employee/login",
        json={"employee_code": "rbe-0001", "password": "EmpPassword123"},
    )
    assert emp_login.status_code == 200
    emp_body = emp_login.json()
    assert emp_body["must_change_password"] is True
    assert emp_body["user"]["role"] == "employee"
    assert emp_body["user"]["employee"]["employee_code"] == "RBE-0001"
    assert emp_body["user"]["organisation"]["org_code"] == "RBE"


def test_member_password_login_lockout_and_no_otp_routes(c2_2_env) -> None:
    client, session_factory = c2_2_env

    with session_factory() as db:
        roles = seed_roles_and_permissions(db)
        guest = User(
            phone="+919876543210",
            email="rajesh@shunya.test",
            full_name="Rajesh Uncle",
            password_hash=hash_password("GuestPass123"),
            role_id=roles["guest"].id,
            is_active=True,
        )
        bride = User(
            phone="+919811110000",
            email="ananya@shunya.test",
            full_name="Ananya Verma",
            password_hash=hash_password("BridePass123"),
            role_id=roles["bride"].id,
            is_active=True,
        )
        db.add_all([guest, bride])
        db.commit()

    # Legacy OTP endpoints are completely removed
    assert client.post("/api/v1/auth/otp/request", json={"destination": "+919876543210", "channel": "sms"}).status_code == 404
    assert client.post("/api/v1/auth/otp/login", json={"destination": "+919876543210", "channel": "sms", "otp_code": "123456"}).status_code == 404

    # Wrong password rejected and locks out after MAX_FAILED_LOGINS (3)
    for _ in range(3):
        bad = client.post(
            "/api/v1/auth/guest/login",
            json={"identifier": "+919876543210", "password": "WrongPassword"},
        )
        assert bad.status_code == 401
    assert (
        client.post(
            "/api/v1/auth/guest/login",
            json={"identifier": "+919876543210", "password": "GuestPass123"},
        ).status_code
        == 429
    )

    # Bride cannot sign in via guest portal and vice-versa; valid bride email or 10-digit phone works cleanly
    assert client.post("/api/v1/auth/guest/login", json={"identifier": "ananya@shunya.test", "password": "BridePass123"}).status_code == 401
    ok_email = client.post("/api/v1/auth/couple/login", json={"identifier": "ananya@shunya.test", "password": "BridePass123"})
    assert ok_email.status_code == 200
    assert ok_email.json()["user"]["role"] == "bride"
    ok_phone = client.post("/api/v1/auth/couple/login", json={"identifier": "9811110000", "password": "BridePass123"})
    assert ok_phone.status_code == 200


def test_refresh_rotation_reuse_detection_and_logout(c2_2_env) -> None:
    client, session_factory = c2_2_env
    with session_factory() as db:
        provision_initial_admin(
            db,
            email="sess@shunya.test",
            password="SessionPass123",
        )

    login = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "sess@shunya.test", "password": "SessionPass123"},
    )
    assert login.status_code == 200
    first_refresh = login.cookies["shunya_refresh_token"]
    first_access = login.json()["access_token"]

    # Refresh rotates token cleanly
    refreshed = client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    second_refresh = refreshed.cookies["shunya_refresh_token"]
    second_access = refreshed.json()["access_token"]
    assert second_refresh != first_refresh

    # Verify DB never stores raw refresh tokens
    with session_factory() as db:
        hashes = [s.refresh_token_hash for s in db.scalars(select(AuthSession)).all()]
        assert first_refresh not in hashes
        assert second_refresh not in hashes

    # Presenting the OLD already-rotated refresh token triggers reuse detection & revokes the whole family
    reuse_client = TestClient(client.app)
    reuse_client.cookies.set("shunya_refresh_token", first_refresh)
    reuse_resp = reuse_client.post("/api/v1/auth/refresh")
    assert reuse_resp.status_code == 401
    assert "reuse" in reuse_resp.json()["detail"].lower()

    # The newer token in the same family is now also revoked!
    after_reuse = client.post("/api/v1/auth/refresh")
    assert after_reuse.status_code == 401

    # Sign in again and test logout invalidates both refresh session and active access JWT
    login2 = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "sess@shunya.test", "password": "SessionPass123"},
    )
    assert login2.status_code == 200
    access2 = login2.json()["access_token"]

    out = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access2}"},
    )
    assert out.status_code == 200

    # Immediate reuse of access JWT after logout fails due to token_version bump
    me_after = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access2}"})
    assert me_after.status_code == 401
    # And refresh fails
    assert client.post("/api/v1/auth/refresh").status_code == 401
    assert first_access != second_access
