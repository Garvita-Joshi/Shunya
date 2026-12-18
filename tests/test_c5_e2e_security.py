"""Phase C5 End-to-End Integration & Security Verification across all 5 roles + Seating Solver."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app import app
from backend.core.config import ROOT_DIR
from backend.core.database import build_engine, build_session_factory, get_db
from backend.services.auth_service import provision_initial_admin
from backend.services.otp_provider import InMemoryOTPProvider, set_otp_provider_override
from backend.services.recovery_service import ResetDeliverySpy, set_reset_delivery_override


@pytest.fixture()
def e2e_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "c5_e2e.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("OTP_PROVIDER", "console")
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    monkeypatch.setenv("OTP_MAX_REQUESTS_PER_HOUR", "50")

    cfg = AlembicConfig(str(ROOT_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")

    engine = build_engine(db_url)
    session_factory = build_session_factory(engine)
    otp_spy = InMemoryOTPProvider()
    reset_spy = ResetDeliverySpy()
    set_otp_provider_override(otp_spy)
    set_reset_delivery_override(reset_spy)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    with session_factory() as db:
        provision_initial_admin(db, email="superadmin@shunya.test", password="SuperAdmin123")

    yield client, otp_spy, reset_spy

    app.dependency_overrides.pop(get_db, None)
    set_otp_provider_override(None)
    set_reset_delivery_override(None)
    engine.dispose()


def _hdr(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


def test_complete_five_role_end_to_end_lifecycle_and_no_secret_leakage(e2e_env) -> None:
    client, otp_spy, _ = e2e_env

    # 1. Admin signs in
    admin_res = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "superadmin@shunya.test", "password": "SuperAdmin123"},
    )
    assert admin_res.status_code == 200
    assert "password_hash" not in json.dumps(admin_res.json())
    admin_tok = admin_res.json()["access_token"]

    # 2. Organisation registers (PENDING_APPROVAL) -> Admin approves -> Org signs in
    reg = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Pink City Heritage",
            "org_code": "PCH",
            "owner_name": "Nandini",
            "email": "nandini@pch.test",
            "password": "OrgPassword123",
            "city": "Jaipur",
        },
    )
    assert reg.status_code == 201
    org_id = reg.json()["organisation"]["id"]

    assert (
        client.post(
            f"/api/v1/admin/organisations/{org_id}/decision",
            headers=_hdr(admin_tok),
            json={"decision": "APPROVED"},
        ).status_code
        == 200
    )

    org_res = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "nandini@pch.test", "password": "OrgPassword123"},
    )
    assert org_res.status_code == 200
    org_tok = org_res.json()["access_token"]

    # 3. Org creates Wedding + Function + Employee PCH-0001 + Assignment
    w_id = client.post(
        "/api/v1/org/weddings",
        headers=_hdr(org_tok),
        json={
            "title": "Royal Jaipur Shaadi",
            "couple_names": "Tara & Kabir",
            "start_date": "2026-11-24",
            "end_date": "2026-11-26",
        },
    ).json()["wedding"]["id"]

    fn_id = client.post(
        f"/api/v1/org/weddings/{w_id}/functions",
        headers=_hdr(org_tok),
        json={"name": "Reception Banquet", "event_date": "2026-11-26", "venue": "Rambagh Lawns"},
    ).json()["function"]["id"]

    emp = client.post(
        "/api/v1/org/employees",
        headers=_hdr(org_tok),
        json={"full_name": "Dev Coordinator", "email": "dev@pch.test", "password": "EmpInitPass123"},
    ).json()["employee"]
    assert emp["employee_code"] == "PCH-0001"

    assert (
        client.post(
            f"/api/v1/org/weddings/{w_id}/assignments",
            headers=_hdr(org_tok),
            json={
                "employee_user_id": emp["user_id"],
                "function_id": fn_id,
                "assignment_role": "head",
                "responsibility": "Manage CP-SAT seating and guest hospitality",
            },
        ).status_code
        == 201
    )

    # Employee signs in with PCH-0001, changes initial password, views assigned wedding
    emp_login = client.post(
        "/api/v1/auth/employee/login",
        json={"employee_code": "PCH-0001", "password": "EmpInitPass123"},
    )
    assert emp_login.status_code == 200
    emp_tok = emp_login.json()["access_token"]
    chg = client.post(
        "/api/v1/auth/password/change",
        headers=_hdr(emp_tok),
        json={"current_password": "EmpInitPass123", "new_password": "EmpStrongPass456"},
    )
    assert chg.status_code == 200
    emp_tok = chg.json()["access_token"]
    assert client.get(f"/api/v1/employee/weddings/{w_id}", headers=_hdr(emp_tok)).status_code == 200

    # 4. Separate Bride & Groom invitations + OTP onboarding
    bride_code = client.post(
        f"/api/v1/org/weddings/{w_id}/invitations",
        headers=_hdr(org_tok),
        json={"invite_type": "bride", "intended_name": "Tara", "intended_phone": "+919822220001"},
    ).json()["access_code"]
    groom_code = client.post(
        f"/api/v1/org/weddings/{w_id}/invitations",
        headers=_hdr(org_tok),
        json={"invite_type": "groom", "intended_name": "Kabir", "intended_email": "kabir@couple.test"},
    ).json()["access_code"]

    client.post(
        "/api/v1/auth/otp/request",
        json={"destination": "+919822220001", "channel": "sms", "purpose": "bride_onboard", "access_code": bride_code},
    )
    bride_tok = client.post(
        "/api/v1/auth/couple/onboard",
        json={
            "access_code": bride_code,
            "destination": "+919822220001",
            "channel": "sms",
            "otp_code": otp_spy.sent[-1].code,
        },
    ).json()["access_token"]

    client.post(
        "/api/v1/auth/otp/request",
        json={"destination": "kabir@couple.test", "channel": "email", "purpose": "groom_onboard", "access_code": groom_code},
    )
    groom_tok = client.post(
        "/api/v1/auth/couple/onboard",
        json={
            "access_code": groom_code,
            "destination": "kabir@couple.test",
            "channel": "email",
            "otp_code": otp_spy.sent[-1].code,
        },
    ).json()["access_token"]

    assert client.get("/api/v1/couple/dashboard", headers=_hdr(bride_tok)).status_code == 200
    assert client.get("/api/v1/couple/dashboard", headers=_hdr(groom_tok)).status_code == 200

    # 5. Bride invites individual guest -> Guest onboards -> Updates RSVP -> Returning OTP login works
    g_code = client.post(
        f"/api/v1/couple/weddings/{w_id}/invitations/guest",
        headers=_hdr(bride_tok),
        json={"intended_name": "Dadi Ji", "intended_phone": "+919822220009"},
    ).json()["access_code"]

    client.post(
        "/api/v1/auth/otp/request",
        json={"destination": "+919822220009", "channel": "sms", "purpose": "guest_onboard", "access_code": g_code},
    )
    guest_onboard = client.post(
        "/api/v1/auth/guest/onboard",
        json={
            "access_code": g_code,
            "destination": "+919822220009",
            "channel": "sms",
            "otp_code": otp_spy.sent[-1].code,
        },
    )
    assert guest_onboard.status_code == 200
    guest_tok = guest_onboard.json()["access_token"]
    assert (
        client.patch(
            f"/api/v1/guest/weddings/{w_id}/rsvp",
            headers=_hdr(guest_tok),
            json={"rsvp_status": "confirmed"},
        ).status_code
        == 200
    )

    # Returning OTP login for guest
    client.post(
        "/api/v1/auth/otp/request",
        json={"destination": "+919822220009", "channel": "sms", "purpose": "otp_login"},
    )
    returning = client.post(
        "/api/v1/auth/otp/login",
        json={"destination": "+919822220009", "channel": "sms", "otp_code": otp_spy.sent[-1].code},
    )
    assert returning.status_code == 200
    assert returning.json()["user"]["role"] == "guest"

    # 6. Existing Phase 1 CP-SAT solver API remains completely functional on the same app
    presets = client.get("/api/presets").json()["presets"]
    level1 = next(p["problem"] for p in presets if p["id"] == "level1_basic_10")
    cmp_res = client.post("/api/compare", json={"problem": level1, "time_limit_seconds": 5.0})
    assert cmp_res.status_code == 200
    assert cmp_res.json()["cpsat"]["feasible"] is True
