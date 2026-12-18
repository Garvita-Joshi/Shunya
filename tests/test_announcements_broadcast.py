"""Verify organiser announcements notify & surface to Bride, Groom, Relatives, and Staff."""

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
def broadcast_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "ann_broadcast.db"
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


def test_announcement_delivered_to_bride_groom_relatives_and_staff(broadcast_env) -> None:
    client, otp_spy = broadcast_env

    admin_tok = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "admin@shunya.test", "password": "AdminStrong123"},
    ).json()["access_token"]

    org_id = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Jaipur Royal Organisers",
            "org_code": "JRO",
            "owner_name": "Kavya",
            "email": "kavya@jro.test",
            "password": "OrgPassword123",
            "city": "Jaipur",
        },
    ).json()["organisation"]["id"]
    assert (
        client.post(
            f"/api/v1/admin/organisations/{org_id}/decision",
            headers=_h(admin_tok),
            json={"decision": "APPROVED"},
        ).status_code
        == 200
    )

    org_tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "kavya@jro.test", "password": "OrgPassword123"},
    ).json()["access_token"]

    w1_id = client.post(
        "/api/v1/org/weddings",
        headers=_h(org_tok),
        json={
            "title": "Diya & Arjun Royal Celebration",
            "couple_names": "Diya & Arjun",
            "start_date": "2026-12-20",
            "end_date": "2026-12-22",
            "status": "ongoing",
        },
    ).json()["wedding"]["id"]
    w2_id = client.post(
        "/api/v1/org/weddings",
        headers=_h(org_tok),
        json={
            "title": "Separate Other Wedding",
            "couple_names": "Ria & Dev",
            "start_date": "2026-12-28",
            "end_date": "2026-12-29",
        },
    ).json()["wedding"]["id"]

    # Create 3 staff members: emp1 assigned directly, emp2 via task only, emp3 on w2 only
    emp1 = client.post(
        "/api/v1/org/employees",
        headers=_h(org_tok),
        json={"full_name": "Rohan Coordinator", "email": "rohan@jro.test", "password": "EmpPassword123"},
    ).json()["employee"]
    emp2 = client.post(
        "/api/v1/org/employees",
        headers=_h(org_tok),
        json={"full_name": "Neha Logistics", "email": "neha@jro.test", "password": "EmpPassword123"},
    ).json()["employee"]
    emp3 = client.post(
        "/api/v1/org/employees",
        headers=_h(org_tok),
        json={"full_name": "Other Staff", "email": "other@jro.test", "password": "EmpPassword123"},
    ).json()["employee"]

    assert (
        client.post(
            f"/api/v1/org/weddings/{w1_id}/assignments",
            headers=_h(org_tok),
            json={
                "employee_user_id": emp1["user_id"],
                "assignment_role": "head",
                "responsibility": "Venue & Seating Coordination",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/org/weddings/{w1_id}/tasks",
            headers=_h(org_tok),
            json={"title": "Check Heater Setup", "assigned_to_user_id": emp2["user_id"], "priority": "high"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/org/weddings/{w2_id}/assignments",
            headers=_h(org_tok),
            json={
                "employee_user_id": emp3["user_id"],
                "assignment_role": "head",
                "responsibility": "Other Wedding Hospitality",
            },
        ).status_code
        == 201
    )

    # Onboard Bride, Groom, and a Relative/Guest onto w1
    bride_code = client.post(
        f"/api/v1/org/weddings/{w1_id}/invitations",
        headers=_h(org_tok),
        json={"invite_type": "bride", "intended_name": "Diya", "intended_phone": "+919820000001"},
    ).json()["access_code"]
    groom_code = client.post(
        f"/api/v1/org/weddings/{w1_id}/invitations",
        headers=_h(org_tok),
        json={"invite_type": "groom", "intended_name": "Arjun", "intended_email": "arjun@couple.test"},
    ).json()["access_code"]

    client.post("/api/v1/auth/otp/request", json={"destination": "+919820000001", "channel": "sms", "purpose": "bride_onboard", "access_code": bride_code})
    bride_tok = client.post("/api/v1/auth/couple/onboard", json={"access_code": bride_code, "destination": "+919820000001", "channel": "sms", "otp_code": otp_spy.sent[-1].code}).json()["access_token"]

    client.post("/api/v1/auth/otp/request", json={"destination": "arjun@couple.test", "channel": "email", "purpose": "groom_onboard", "access_code": groom_code})
    groom_tok = client.post("/api/v1/auth/couple/onboard", json={"access_code": groom_code, "destination": "arjun@couple.test", "channel": "email", "otp_code": otp_spy.sent[-1].code}).json()["access_token"]

    gp = client.post(
        f"/api/v1/couple/weddings/{w1_id}/guests",
        headers=_h(bride_tok),
        json={"solver_guest_id": 1, "full_name": "Chacha Ji", "phone": "+919820000010", "family_id": "FAM-1"},
    ).json()["guest"]["id"]
    rel_code = client.post(
        f"/api/v1/couple/weddings/{w1_id}/invitations/guest",
        headers=_h(bride_tok),
        json={"intended_name": "Chacha Ji", "intended_phone": "+919820000010", "guest_profile_id": gp},
    ).json()["access_code"]
    client.post("/api/v1/auth/otp/request", json={"destination": "+919820000010", "channel": "sms", "purpose": "guest_onboard", "access_code": rel_code})
    guest_tok = client.post("/api/v1/auth/guest/onboard", json={"access_code": rel_code, "destination": "+919820000010", "channel": "sms", "otp_code": otp_spy.sent[-1].code}).json()["access_token"]

    # Organiser publishes broadcast announcement for all members of Wedding 1
    post_res = client.post(
        f"/api/v1/org/weddings/{w1_id}/announcements",
        headers=_h(org_tok),
        json={
            "title": "Baraat Route Shifted",
            "body": "Please gather at Hawa Gate by 6:45 PM for the procession.",
            "audience": "all",
        },
    )
    assert post_res.status_code == 201

    emp1_tok = client.post("/api/v1/auth/employee/login", json={"employee_code": emp1["employee_code"], "password": "EmpPassword123"}).json()["access_token"]
    emp2_tok = client.post("/api/v1/auth/employee/login", json={"employee_code": emp2["employee_code"], "password": "EmpPassword123"}).json()["access_token"]
    emp3_tok = client.post("/api/v1/auth/employee/login", json={"employee_code": emp3["employee_code"], "password": "EmpPassword123"}).json()["access_token"]

    # 1. Bride & Groom see both announcement & persisted notification
    for tok in (bride_tok, groom_tok):
        ws = client.get(f"/api/v1/couple/weddings/{w1_id}/workspace", headers=_h(tok)).json()
        assert any(a["title"] == "Baraat Route Shifted" for a in ws["announcements"])
        notifs = client.get("/api/v1/notifications", headers=_h(tok)).json()["notifications"]
        assert any("Baraat Route Shifted" in n["title"] for n in notifs)

    # 2. Relative / Guest sees both announcement & persisted notification
    exp = client.get(f"/api/v1/guest/weddings/{w1_id}/experience", headers=_h(guest_tok)).json()
    assert any(a["title"] == "Baraat Route Shifted" for a in exp["announcements"])
    g_notifs = client.get("/api/v1/notifications", headers=_h(guest_tok)).json()["notifications"]
    assert any("Baraat Route Shifted" in n["title"] for n in g_notifs)

    # 3. Corresponding Staff (emp1 via assignment, emp2 via task) see both announcement & notification
    edash1 = client.get("/api/v1/employee/dashboard", headers=_h(emp1_tok)).json()
    assert any(a["title"] == "Baraat Route Shifted" for a in edash1["announcements"])
    ew1 = client.get(f"/api/v1/employee/weddings/{w1_id}", headers=_h(emp1_tok)).json()
    assert any(a["title"] == "Baraat Route Shifted" for a in ew1["announcements"])
    e1_notifs = client.get("/api/v1/notifications", headers=_h(emp1_tok)).json()["notifications"]
    assert any("Baraat Route Shifted" in n["title"] for n in e1_notifs)

    edash2 = client.get("/api/v1/employee/dashboard", headers=_h(emp2_tok)).json()
    assert any(a["title"] == "Baraat Route Shifted" for a in edash2["announcements"])
    e2_notifs = client.get("/api/v1/notifications", headers=_h(emp2_tok)).json()["notifications"]
    assert any("Baraat Route Shifted" in n["title"] for n in e2_notifs)

    # 4. Unrelated staff on Wedding 2 does NOT receive Wedding 1 announcement or notification
    emp3_dash = client.get("/api/v1/employee/dashboard", headers=_h(emp3_tok)).json()
    assert not any(a["title"] == "Baraat Route Shifted" for a in emp3_dash["announcements"])
    emp3_notifs = client.get("/api/v1/notifications", headers=_h(emp3_tok)).json()["notifications"]
    assert not any("Baraat Route Shifted" in n["title"] for n in emp3_notifs)
