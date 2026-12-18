"""Phase C3 Backend RBAC & Multi-Tenant Security Tests (IDOR, Cross-Org, Cross-Wedding, Pending Org)."""

from __future__ import annotations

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


@pytest.fixture()
def rbac_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "c3_rbac.db"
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
    set_otp_provider_override(otp_spy)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    with session_factory() as db:
        provision_initial_admin(db, email="admin@shunya.test", password="AdminStrong123")

    yield client, session_factory, otp_spy

    app.dependency_overrides.pop(get_db, None)
    set_otp_provider_override(None)
    engine.dispose()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_unauthenticated_requests_rejected_across_all_protected_endpoints(rbac_env) -> None:
    client, _, _ = rbac_env
    protected = [
        ("GET", "/api/v1/admin/overview"),
        ("GET", "/api/v1/org/status"),
        ("GET", "/api/v1/org/dashboard"),
        ("POST", "/api/v1/org/weddings"),
        ("GET", "/api/v1/employee/dashboard"),
        ("GET", "/api/v1/couple/dashboard"),
        ("GET", "/api/v1/guest/dashboard"),
    ]
    for method, path in protected:
        resp = client.request(method, path)
        assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"


def test_pending_organisation_cannot_bypass_approval_or_escalate_privileges(rbac_env) -> None:
    client, _, _ = rbac_env

    reg = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Pending Palace Weddings",
            "org_code": "PPW",
            "owner_name": "Sunita",
            "email": "sunita@ppw.test",
            "password": "OrgPassword123",
        },
    )
    assert reg.status_code == 201
    org_id = reg.json()["organisation"]["id"]

    org_login = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "sunita@ppw.test", "password": "OrgPassword123"},
    )
    assert org_login.status_code == 200
    org_tok = org_login.json()["access_token"]

    # Allowed to view own approval status
    st = client.get("/api/v1/org/status", headers=_auth_header(org_tok))
    assert st.status_code == 200
    assert st.json()["organisation"]["approval_status"] == "PENDING_APPROVAL"

    # Strictly blocked from org management actions before Admin approval
    assert client.get("/api/v1/org/dashboard", headers=_auth_header(org_tok)).status_code == 403
    assert (
        client.post(
            "/api/v1/org/weddings",
            headers=_auth_header(org_tok),
            json={
                "title": "Blocked Wedding",
                "couple_names": "X & Y",
                "start_date": "2026-11-01",
                "end_date": "2026-11-03",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/org/employees",
            headers=_auth_header(org_tok),
            json={"full_name": "Staff", "email": "s@ppw.test", "password": "EmpPassword123"},
        ).status_code
        == 403
    )
    # Cannot approve itself via Admin route
    assert (
        client.post(
            f"/api/v1/admin/organisations/{org_id}/decision",
            headers=_auth_header(org_tok),
            json={"decision": "APPROVED"},
        ).status_code
        == 403
    )


def test_full_five_role_rbac_org_isolation_employee_scoping_and_cross_wedding_idor(rbac_env) -> None:
    client, _, otp_spy = rbac_env

    # 1. Admin logs in
    admin_tok = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "admin@shunya.test", "password": "AdminStrong123"},
    ).json()["access_token"]

    # Register Org A and Org B, then Admin approves both
    org_a_id = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Alpha Royal Events",
            "org_code": "ALP",
            "owner_name": "Meera Alpha",
            "email": "owner@alpha.test",
            "password": "OrgPassword123",
        },
    ).json()["organisation"]["id"]
    org_b_id = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Beta Heritage Weddings",
            "org_code": "BET",
            "owner_name": "Karan Beta",
            "email": "owner@beta.test",
            "password": "OrgPassword123",
        },
    ).json()["organisation"]["id"]

    assert (
        client.post(
            f"/api/v1/admin/organisations/{org_a_id}/decision",
            headers=_auth_header(admin_tok),
            json={"decision": "APPROVED"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/admin/organisations/{org_b_id}/decision",
            headers=_auth_header(admin_tok),
            json={"decision": "APPROVED"},
        ).status_code
        == 200
    )

    org_a_tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "owner@alpha.test", "password": "OrgPassword123"},
    ).json()["access_token"]
    org_b_tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "owner@beta.test", "password": "OrgPassword123"},
    ).json()["access_token"]

    # Org A creates Wedding 1 & Wedding 2; Org B creates Wedding 3
    w1_id = client.post(
        "/api/v1/org/weddings",
        headers=_auth_header(org_a_tok),
        json={"title": "Alpha W1", "couple_names": "Ananya & Vikram", "start_date": "2026-11-10", "end_date": "2026-11-12"},
    ).json()["wedding"]["id"]
    w2_id = client.post(
        "/api/v1/org/weddings",
        headers=_auth_header(org_a_tok),
        json={"title": "Alpha W2", "couple_names": "Diya & Kabir", "start_date": "2026-12-01", "end_date": "2026-12-03"},
    ).json()["wedding"]["id"]
    w3_id = client.post(
        "/api/v1/org/weddings",
        headers=_auth_header(org_b_tok),
        json={"title": "Beta W3", "couple_names": "Riya & Dev", "start_date": "2026-12-15", "end_date": "2026-12-17"},
    ).json()["wedding"]["id"]

    # Cross-organisation IDOR blocked: Org A cannot touch Org B's wedding
    assert (
        client.get(f"/api/v1/org/weddings/{w3_id}/invitations", headers=_auth_header(org_a_tok)).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/org/weddings/{w3_id}/functions",
            headers=_auth_header(org_a_tok),
            json={"name": "Hijack", "event_date": "2026-12-15", "venue": "Hall"},
        ).status_code
        == 403
    )

    # Org A creates Employee 1 (ALP-0001) and assigns ONLY to W1 (not W2)
    emp1 = client.post(
        "/api/v1/org/employees",
        headers=_auth_header(org_a_tok),
        json={"full_name": "Aarav Staff", "email": "aarav@alpha.test", "password": "EmpPassword123"},
    ).json()["employee"]
    assert emp1["employee_code"] == "ALP-0001"

    # Org B cannot assign Org A's employee or reset their password
    assert (
        client.post(
            f"/api/v1/org/weddings/{w3_id}/assignments",
            headers=_auth_header(org_b_tok),
            json={"employee_user_id": emp1["user_id"], "assignment_role": "member", "responsibility": "Cross-org"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/org/employees/{emp1['user_id']}/reset-password",
            headers=_auth_header(org_b_tok),
        ).status_code
        == 404
    )

    # Assign Employee 1 to W1
    assert (
        client.post(
            f"/api/v1/org/weddings/{w1_id}/assignments",
            headers=_auth_header(org_a_tok),
            json={"employee_user_id": emp1["user_id"], "assignment_role": "head", "responsibility": "Lead seating"},
        ).status_code
        == 201
    )

    emp_tok = client.post(
        "/api/v1/auth/employee/login",
        json={"employee_code": "ALP-0001", "password": "EmpPassword123"},
    ).json()["access_token"]

    # Employee sees W1, blocked from unassigned W2 (same org!) and W3 (other org)
    emp_dash = client.get("/api/v1/employee/dashboard", headers=_auth_header(emp_tok))
    assert emp_dash.status_code == 200
    assert [w["id"] for w in emp_dash.json()["assigned_weddings"]] == [w1_id]
    assert client.get(f"/api/v1/employee/weddings/{w1_id}", headers=_auth_header(emp_tok)).status_code == 200
    assert client.get(f"/api/v1/employee/weddings/{w2_id}", headers=_auth_header(emp_tok)).status_code == 403
    assert client.get(f"/api/v1/employee/weddings/{w3_id}", headers=_auth_header(emp_tok)).status_code == 403
    assert client.get("/api/v1/org/dashboard", headers=_auth_header(emp_tok)).status_code == 403
    assert client.get("/api/v1/admin/overview", headers=_auth_header(emp_tok)).status_code == 403

    # Org A invites Bride for W1; Bride onboards via OTP
    bride_code = client.post(
        f"/api/v1/org/weddings/{w1_id}/invitations",
        headers=_auth_header(org_a_tok),
        json={"invite_type": "bride", "intended_name": "Ananya", "intended_phone": "+919800010001"},
    ).json()["access_code"]
    client.post(
        "/api/v1/auth/otp/request",
        json={"destination": "+919800010001", "channel": "sms", "purpose": "bride_onboard", "access_code": bride_code},
    )
    bride_tok = client.post(
        "/api/v1/auth/couple/onboard",
        json={
            "access_code": bride_code,
            "destination": "+919800010001",
            "channel": "sms",
            "otp_code": otp_spy.sent[-1].code,
        },
    ).json()["access_token"]

    # Bride accesses W1, adds guest & issues individual guest invite; blocked from W2 & org wedding creation
    assert client.get(f"/api/v1/couple/weddings/{w1_id}", headers=_auth_header(bride_tok)).status_code == 200
    assert client.get(f"/api/v1/couple/weddings/{w2_id}", headers=_auth_header(bride_tok)).status_code == 403
    assert (
        client.post(
            "/api/v1/org/weddings",
            headers=_auth_header(bride_tok),
            json={"title": "Self", "couple_names": "A & B", "start_date": "2026-11-10", "end_date": "2026-11-12"},
        ).status_code
        == 403
    )

    gp_id = client.post(
        f"/api/v1/couple/weddings/{w1_id}/guests",
        headers=_auth_header(bride_tok),
        json={"solver_guest_id": 7, "full_name": "Rajesh Uncle", "phone": "+919800020002", "family_id": "FAM1"},
    ).json()["guest"]["id"]
    g_code_w1 = client.post(
        f"/api/v1/couple/weddings/{w1_id}/invitations/guest",
        headers=_auth_header(bride_tok),
        json={"intended_name": "Rajesh Uncle", "intended_phone": "+919800020002", "guest_profile_id": gp_id},
    ).json()["access_code"]

    # Org A also invites same guest to W2
    g_code_w2 = client.post(
        f"/api/v1/org/weddings/{w2_id}/invitations",
        headers=_auth_header(org_a_tok),
        json={"invite_type": "guest", "intended_name": "Rajesh Uncle", "intended_phone": "+919800020002"},
    ).json()["access_code"]

    # Guest onboards into W1 and W2
    for code in (g_code_w1, g_code_w2):
        client.post(
            "/api/v1/auth/otp/request",
            json={"destination": "+919800020002", "channel": "sms", "purpose": "guest_onboard", "access_code": code},
        )
        g_resp = client.post(
            "/api/v1/auth/guest/onboard",
            json={
                "access_code": code,
                "destination": "+919800020002",
                "channel": "sms",
                "otp_code": otp_spy.sent[-1].code,
            },
        )
        assert g_resp.status_code == 200
        guest_tok = g_resp.json()["access_token"]

    # Guest sees W1 and W2 ONLY; blocked from W3 and privileged endpoints
    g_dash = client.get("/api/v1/guest/dashboard", headers=_auth_header(guest_tok))
    assert g_dash.status_code == 200
    assert {item["wedding"]["id"] for item in g_dash.json()["weddings"]} == {w1_id, w2_id}
    assert client.get(f"/api/v1/guest/weddings/{w1_id}", headers=_auth_header(guest_tok)).status_code == 200
    assert client.get(f"/api/v1/guest/weddings/{w3_id}", headers=_auth_header(guest_tok)).status_code == 403
    assert (
        client.patch(
            f"/api/v1/guest/weddings/{w1_id}/rsvp",
            headers=_auth_header(guest_tok),
            json={"rsvp_status": "confirmed"},
        ).status_code
        == 200
    )
    assert client.get("/api/v1/couple/dashboard", headers=_auth_header(guest_tok)).status_code == 403
    assert client.get("/api/v1/employee/dashboard", headers=_auth_header(guest_tok)).status_code == 403
    assert client.get("/api/v1/admin/overview", headers=_auth_header(guest_tok)).status_code == 403

    # Admin sees full platform overview
    ov = client.get("/api/v1/admin/overview", headers=_auth_header(admin_tok))
    assert ov.status_code == 200
    assert ov.json()["metrics"]["total_organisations"] == 2
    assert ov.json()["metrics"]["total_weddings"] == 3
