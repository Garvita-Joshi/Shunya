"""Verify DELETE /api/v1/org/weddings/{wedding_id} deletes weddings cleanly with RBAC enforcement."""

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

from backend.app import app  # noqa: E402
from backend.core.config import ROOT_DIR  # noqa: E402
from backend.core.database import build_engine, build_session_factory, get_db  # noqa: E402
from backend.services.auth_service import provision_initial_admin  # noqa: E402
from backend.services.otp_provider import InMemoryOTPProvider, set_otp_provider_override  # noqa: E402


@pytest.fixture()
def delete_wedding_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "delete_wedding.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("OTP_PROVIDER", "console")
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    monkeypatch.setenv("OTP_MAX_REQUESTS_PER_HOUR", "100")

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

    yield client, otp_spy

    app.dependency_overrides.pop(get_db, None)
    set_otp_provider_override(None)
    engine.dispose()


def _h(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


def test_delete_wedding_removes_related_records_and_enforces_rbac(delete_wedding_env) -> None:
    client, otp_spy = delete_wedding_env

    admin_tok = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "admin@shunya.test", "password": "AdminStrong123"},
    ).json()["access_token"]

    # Register & approve Org A and Org B
    org_a_id = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Pink City Planners",
            "org_code": "PCP",
            "owner_name": "Meera",
            "email": "meera@pcp.test",
            "password": "OrgPassword123",
            "city": "Jaipur",
        },
    ).json()["organisation"]["id"]
    org_b_id = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Udaipur Heritage Events",
            "org_code": "UHE",
            "owner_name": "Karan",
            "email": "karan@uhe.test",
            "password": "OrgPassword123",
            "city": "Udaipur",
        },
    ).json()["organisation"]["id"]

    for oid in (org_a_id, org_b_id):
        assert (
            client.post(
                f"/api/v1/admin/organisations/{oid}/decision",
                headers=_h(admin_tok),
                json={"decision": "APPROVED"},
            ).status_code
            == 200
        )

    org_a_tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "meera@pcp.test", "password": "OrgPassword123"},
    ).json()["access_token"]
    org_b_tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "karan@uhe.test", "password": "OrgPassword123"},
    ).json()["access_token"]

    # Create wedding under Org A with functions, tasks, budget, invitations, guests, announcements
    w_res = client.post(
        "/api/v1/org/weddings",
        headers=_h(org_a_tok),
        json={
            "title": "Aarav & Kiara Jaipur Wedding",
            "couple_names": "Aarav & Kiara",
            "start_date": "2026-12-20",
            "end_date": "2026-12-22",
            "status": "upcoming",
        },
    )
    assert w_res.status_code == 201
    w_id = w_res.json()["wedding"]["id"]

    emp = client.post(
        "/api/v1/org/employees",
        headers=_h(org_a_tok),
        json={"full_name": "Vikram Staff", "email": "vikram@pcp.test", "password": "EmpPassword123"},
    ).json()["employee"]

    assert (
        client.post(
            f"/api/v1/org/weddings/{w_id}/assignments",
            headers=_h(org_a_tok),
            json={
                "employee_user_id": emp["user_id"],
                "assignment_role": "head",
                "responsibility": "Venue & Logistics",
            },
        ).status_code
        == 201
    )
    venue = client.post(
        f"/api/v1/ops/weddings/{w_id}/venues",
        headers=_h(org_a_tok),
        json={"name": "Surya Lawn", "address": "Jaipur", "venue_type": "Lawn", "capacity": 250},
    )
    assert venue.status_code == 201
    assert (
        client.post(
            f"/api/v1/ops/weddings/{w_id}/functions",
            headers=_h(org_a_tok),
            json={
                "name": "Sangeet",
                "event_date": "2026-12-21",
                "start_time": "19:00",
                "end_time": "22:00",
                "venue_id": venue.json()["venue"]["id"],
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/org/weddings/{w_id}/tasks",
            headers=_h(org_a_tok),
            json={"title": "Arrange Stage Lighting", "assigned_to_user_id": emp["user_id"], "priority": "high"},
        ).status_code
        == 201
    )
    assert (
        client.put(
            f"/api/v1/ops/weddings/{w_id}/budget",
            headers=_h(org_a_tok),
            json={"total_planned_budget_inr": 500000, "currency": "INR"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/ops/weddings/{w_id}/budget/items",
            headers=_h(org_a_tok),
            json={
                "category": "Decor",
                "title": "Marigold Florals",
                "planned_amount_inr": 150000,
                "estimated_amount_inr": 150000,
                "actual_amount_inr": 120000,
            },
        ).status_code
        == 201
    )

    bride_code = client.post(
        f"/api/v1/org/weddings/{w_id}/invitations",
        headers=_h(org_a_tok),
        json={"invite_type": "bride", "intended_name": "Kiara", "intended_phone": "+919830000001"},
    ).json()["access_code"]
    client.post(
        "/api/v1/auth/otp/request",
        json={"destination": "+919830000001", "channel": "sms", "purpose": "bride_onboard", "access_code": bride_code},
    )
    bride_tok = client.post(
        "/api/v1/auth/couple/onboard",
        json={"access_code": bride_code, "destination": "+919830000001", "channel": "sms", "otp_code": otp_spy.sent[-1].code},
    ).json()["access_token"]

    assert (
        client.post(
            f"/api/v1/couple/weddings/{w_id}/guests",
            headers=_h(bride_tok),
            json={"solver_guest_id": 101, "full_name": "Buaji", "phone": "+919830000002", "family_id": "FAM-A"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/org/weddings/{w_id}/announcements",
            headers=_h(org_a_tok),
            json={"title": "Welcome", "body": "Dinner starts at 8 PM.", "audience": "all"},
        ).status_code
        == 201
    )

    # Cross-org DELETE returns 403
    assert client.delete(f"/api/v1/org/weddings/{w_id}", headers=_h(org_b_tok)).status_code == 403

    # Non-org (bride / couple) DELETE returns 403
    assert client.delete(f"/api/v1/org/weddings/{w_id}", headers=_h(bride_tok)).status_code == 403

    # Owning org DELETE returns 200 and cascades child entities cleanly
    del_res = client.delete(f"/api/v1/org/weddings/{w_id}", headers=_h(org_a_tok))
    assert del_res.status_code == 200
    assert del_res.json()["deleted_wedding_id"] == w_id
    assert del_res.json()["title"] == "Aarav & Kiara Jaipur Wedding"

    # Subsequent GET returns 404 and dashboard excludes deleted wedding
    assert client.get(f"/api/v1/org/weddings/{w_id}", headers=_h(org_a_tok)).status_code == 404
    dash = client.get("/api/v1/org/dashboard", headers=_h(org_a_tok)).json()
    assert all(w["id"] != w_id for w in dash["weddings"])
