"""Phase D Comprehensive End-to-End Dashboard, Support Ticket, Notification & RBAC Security Tests."""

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
def phase_d_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "phase_d_workflows.db"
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


def test_phase_d_complete_five_role_workflows_support_notifications_and_security(phase_d_env) -> None:
    client, otp_spy = phase_d_env

    # --- D2: ADMIN SETUP & SETTINGS ---
    admin_tok = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "admin@shunya.test", "password": "AdminStrong123"},
    ).json()["access_token"]

    # Register Org A & Org B, Admin approves both and updates Org A plan + Platform Settings
    org_a_id = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Royal Bandhan Events",
            "org_code": "RBE",
            "owner_name": "Meera",
            "email": "meera@rbe.test",
            "password": "OrgPassword123",
            "city": "Jaipur",
        },
    ).json()["organisation"]["id"]
    org_b_id = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Udaipur Luxe",
            "org_code": "UDL",
            "owner_name": "Vikrant",
            "email": "vikrant@udl.test",
            "password": "OrgPassword123",
            "city": "Udaipur",
        },
    ).json()["organisation"]["id"]

    assert client.post(f"/api/v1/admin/organisations/{org_a_id}/decision", headers=_h(admin_tok), json={"decision": "APPROVED"}).status_code == 200
    assert client.post(f"/api/v1/admin/organisations/{org_b_id}/decision", headers=_h(admin_tok), json={"decision": "APPROVED"}).status_code == 200
    assert client.patch(f"/api/v1/admin/organisations/{org_a_id}", headers=_h(admin_tok), json={"plan": "Royal Enterprise"}).status_code == 200

    set_res = client.put(
        "/api/v1/admin/settings",
        headers=_h(admin_tok),
        json={"settings": [{"key": "support_email", "value": "concierge@shunya.in"}]},
    )
    assert set_res.status_code == 200
    assert any(s["key"] == "support_email" and s["value"] == "concierge@shunya.in" for s in set_res.json()["settings"])

    # --- D3: ORGANISATION WEDDING, CALENDAR, FUNCTIONS, EMPLOYEES, TASKS, SEATING, ANNOUNCEMENTS ---
    org_a_tok = client.post("/api/v1/auth/organisation/login", json={"email": "meera@rbe.test", "password": "OrgPassword123"}).json()["access_token"]
    org_b_tok = client.post("/api/v1/auth/organisation/login", json={"email": "vikrant@udl.test", "password": "OrgPassword123"}).json()["access_token"]

    # Non-admin cannot touch admin settings
    assert client.get("/api/v1/admin/settings", headers=_h(org_a_tok)).status_code == 403

    w1_id = client.post(
        "/api/v1/org/weddings",
        headers=_h(org_a_tok),
        json={"title": "Ananya & Vikram", "couple_names": "Ananya & Vikram", "start_date": "2026-11-20", "end_date": "2026-11-22", "status": "ongoing"},
    ).json()["wedding"]["id"]
    w2_id = client.post(
        "/api/v1/org/weddings",
        headers=_h(org_b_tok),
        json={"title": "Beta Wedding", "couple_names": "Neha & Raj", "start_date": "2026-12-10", "end_date": "2026-12-12"},
    ).json()["wedding"]["id"]

    # Edit wedding details
    upd_w = client.patch(f"/api/v1/org/weddings/{w1_id}", headers=_h(org_a_tok), json={"progress_pct": 65, "venue": "Rambagh Royal Lawns"})
    assert upd_w.status_code == 200
    assert upd_w.json()["wedding"]["progress_pct"] == 65
    # Cross-org edit rejected
    assert client.patch(f"/api/v1/org/weddings/{w2_id}", headers=_h(org_a_tok), json={"progress_pct": 99}).status_code == 403

    # Add & update function + verify central calendar
    fn_id = client.post(
        f"/api/v1/org/weddings/{w1_id}/functions",
        headers=_h(org_a_tok),
        json={"name": "Sangeet Night", "event_date": "2026-11-20", "venue": "Surya Courtyard"},
    ).json()["function"]["id"]
    assert client.patch(f"/api/v1/org/weddings/{w1_id}/functions/{fn_id}", headers=_h(org_a_tok), json={"start_time": "19:30"}).status_code == 200

    # Create two employees under Org A (RBE-0001, RBE-0002)
    emp1 = client.post("/api/v1/org/employees", headers=_h(org_a_tok), json={"full_name": "Aarav Head", "email": "aarav@rbe.test", "password": "EmpPassword123"}).json()["employee"]
    emp2 = client.post("/api/v1/org/employees", headers=_h(org_a_tok), json={"full_name": "Kiran Staff", "email": "kiran@rbe.test", "password": "EmpPassword123"}).json()["employee"]
    assert emp1["employee_code"] == "RBE-0001"
    assert emp2["employee_code"] == "RBE-0002"

    # Assign emp1 as head on W1 and create task for emp1
    assert client.post(
        f"/api/v1/org/weddings/{w1_id}/assignments",
        headers=_h(org_a_tok),
        json={"employee_user_id": emp1["user_id"], "function_id": fn_id, "assignment_role": "head", "responsibility": "Seating lead"},
    ).status_code == 201
    task_id = client.post(
        f"/api/v1/org/weddings/{w1_id}/tasks",
        headers=_h(org_a_tok),
        json={"title": "Verify wheelchair bays", "assigned_to_user_id": emp1["user_id"], "priority": "high", "due_date": "2026-11-18"},
    ).json()["task"]["id"]

    cal = client.get("/api/v1/org/calendar", headers=_h(org_a_tok))
    assert cal.status_code == 200
    assert len(cal.json()["events"]) == 1
    assert cal.json()["events"][0]["assigned_employees"][0]["employee_code"] == "RBE-0001"

    # --- D4: EMPLOYEE TASKS & SCOPING ---
    emp1_tok = client.post("/api/v1/auth/employee/login", json={"employee_code": "RBE-0001", "password": "EmpPassword123"}).json()["access_token"]
    emp2_tok = client.post("/api/v1/auth/employee/login", json={"employee_code": "RBE-0002", "password": "EmpPassword123"}).json()["access_token"]

    # Emp1 updates own task -> completed; Emp2 cannot update Emp1's task (403)
    assert client.patch(f"/api/v1/employee/tasks/{task_id}", headers=_h(emp2_tok), json={"status": "completed"}).status_code == 403
    t_upd = client.patch(f"/api/v1/employee/tasks/{task_id}", headers=_h(emp1_tok), json={"status": "completed"})
    assert t_upd.status_code == 200
    assert t_upd.json()["task"]["status"] == "completed"

    # Org workload reflects 1 completed task for RBE-0001
    wl = client.get("/api/v1/org/employees/workload", headers=_h(org_a_tok)).json()["workload"]
    emp1_wl = next(x for x in wl if x["employee_code"] == "RBE-0001")
    assert emp1_wl["completed_tasks"] == 1
    assert emp1_wl["weddings_assigned"] == 1

    # --- D5: BRIDE & GROOM SHARED WORKSPACE ---
    bride_code = client.post(
        f"/api/v1/org/weddings/{w1_id}/invitations",
        headers=_h(org_a_tok),
        json={"invite_type": "bride", "intended_name": "Ananya", "intended_phone": "+919810000001"},
    ).json()["access_code"]
    groom_code = client.post(
        f"/api/v1/org/weddings/{w1_id}/invitations",
        headers=_h(org_a_tok),
        json={"invite_type": "groom", "intended_name": "Vikram", "intended_email": "vikram@couple.test"},
    ).json()["access_token"] if False else client.post(
        f"/api/v1/org/weddings/{w1_id}/invitations",
        headers=_h(org_a_tok),
        json={"invite_type": "groom", "intended_name": "Vikram", "intended_email": "vikram@couple.test"},
    ).json()["access_code"]

    client.post("/api/v1/auth/otp/request", json={"destination": "+919810000001", "channel": "sms", "purpose": "bride_onboard", "access_code": bride_code})
    bride_tok = client.post("/api/v1/auth/couple/onboard", json={"access_code": bride_code, "destination": "+919810000001", "channel": "sms", "otp_code": otp_spy.sent[-1].code}).json()["access_token"]

    client.post("/api/v1/auth/otp/request", json={"destination": "vikram@couple.test", "channel": "email", "purpose": "groom_onboard", "access_code": groom_code})
    groom_tok = client.post("/api/v1/auth/couple/onboard", json={"access_code": groom_code, "destination": "vikram@couple.test", "channel": "email", "otp_code": otp_spy.sent[-1].code}).json()["access_token"]

    # Bride adds 4 guests (2 in FAM-01, 2 in FAM-02) & submits a seating preference; Groom sees identical shared data!
    gp1 = client.post(f"/api/v1/couple/weddings/{w1_id}/guests", headers=_h(bride_tok), json={"solver_guest_id": 1, "full_name": "Rajesh Uncle", "phone": "+919810000010", "family_id": "FAM-01"}).json()["guest"]["id"]
    client.post(f"/api/v1/couple/weddings/{w1_id}/guests", headers=_h(bride_tok), json={"solver_guest_id": 2, "full_name": "Sunita Auntie", "phone": "+919810000011", "family_id": "FAM-01"})
    gp3 = client.post(f"/api/v1/couple/weddings/{w1_id}/guests", headers=_h(bride_tok), json={"solver_guest_id": 3, "full_name": "Other Guest", "phone": "+919810000099", "family_id": "FAM-02"}).json()["guest"]["id"]
    client.post(f"/api/v1/couple/weddings/{w1_id}/guests", headers=_h(bride_tok), json={"solver_guest_id": 4, "full_name": "Fourth Guest", "phone": "+919810000098", "family_id": "FAM-02"})

    pref = client.post(
        f"/api/v1/couple/weddings/{w1_id}/seating-preferences",
        headers=_h(bride_tok),
        json={"guest_profile_id": gp1, "guest_name": "Rajesh Uncle", "elderly_comfort": True, "family_grouping_note": "Keep FAM-01 together"},
    )
    assert pref.status_code == 201

    groom_ws = client.get(f"/api/v1/couple/weddings/{w1_id}/workspace", headers=_h(groom_tok))
    assert groom_ws.status_code == 200
    assert len(groom_ws.json()["guests"]) == 4
    assert len(groom_ws.json()["seating_preferences"]) == 1
    # Groom blocked from Wedding 2
    assert client.get(f"/api/v1/couple/weddings/{w2_id}/workspace", headers=_h(groom_tok)).status_code == 403

    # Org runs existing CP-SAT solver directly on W1 and persists seating!
    solve_res = client.post(f"/api/v1/org/weddings/{w1_id}/seating/solve", headers=_h(org_a_tok), json={"solver": "cpsat"})
    assert solve_res.status_code == 200
    assert solve_res.json()["summary"]["feasible"] is True
    assert len(solve_res.json()["assignments"]) == 4

    # Org posts two announcements: one for 'guests', one for 'staff' only
    assert client.post(f"/api/v1/org/weddings/{w1_id}/announcements", headers=_h(org_a_tok), json={"title": "Shuttle Info", "body": "Departs at 7 PM", "audience": "guests"}).status_code == 201
    assert client.post(f"/api/v1/org/weddings/{w1_id}/announcements", headers=_h(org_a_tok), json={"title": "Staff Briefing", "body": "Internal only", "audience": "staff"}).status_code == 201

    # --- D6: GUEST PRIVACY-SAFE EXPERIENCE ---
    g1_code = client.post(f"/api/v1/couple/weddings/{w1_id}/invitations/guest", headers=_h(bride_tok), json={"intended_name": "Rajesh Uncle", "intended_phone": "+919810000010", "guest_profile_id": gp1}).json()["access_code"]
    g3_code = client.post(f"/api/v1/couple/weddings/{w1_id}/invitations/guest", headers=_h(bride_tok), json={"intended_name": "Other Guest", "intended_phone": "+919810000099", "guest_profile_id": gp3}).json()["access_code"]

    client.post("/api/v1/auth/otp/request", json={"destination": "+919810000010", "channel": "sms", "purpose": "guest_onboard", "access_code": g1_code})
    g1_tok = client.post("/api/v1/auth/guest/onboard", json={"access_code": g1_code, "destination": "+919810000010", "channel": "sms", "otp_code": otp_spy.sent[-1].code}).json()["access_token"]

    client.post("/api/v1/auth/otp/request", json={"destination": "+919810000099", "channel": "sms", "purpose": "guest_onboard", "access_code": g3_code})
    g3_tok = client.post("/api/v1/auth/guest/onboard", json={"access_code": g3_code, "destination": "+919810000099", "channel": "sms", "otp_code": otp_spy.sent[-1].code}).json()["access_token"]

    g1_exp = client.get(f"/api/v1/guest/weddings/{w1_id}/experience", headers=_h(g1_tok))
    assert g1_exp.status_code == 200
    exp_body = g1_exp.json()
    assert exp_body["seating"]["assigned_table_id"] is not None
    # Privacy check: ONLY FAM-01 members (Rajesh Uncle & Sunita Auntie) shown; Other Guest NOT leaked; staff announcement NOT visible!
    fam_names = {m["full_name"] for m in exp_body["seating"]["family_members"]}
    assert fam_names == {"Rajesh Uncle", "Sunita Auntie"}
    assert "Other Guest" not in str(exp_body)
    assert "+919810000011" not in str(exp_body)
    ann_titles = [a["title"] for a in exp_body["announcements"]]
    assert "Shuttle Info" in ann_titles
    assert "Staff Briefing" not in ann_titles

    # --- D7: CENTRAL SUPPORT TICKET SYSTEM & STRICT PERMISSIONS ---
    t1 = client.post(
        "/api/v1/support/tickets",
        headers=_h(g1_tok),
        json={"wedding_id": w1_id, "category": "food_catering", "priority": "high", "subject": "Jain meal option", "description": "Please ensure Jain meal counter near table."},
    )
    assert t1.status_code == 201
    t1_id = t1.json()["ticket"]["id"]

    # Guest 3 CANNOT view or reply to Guest 1's ticket (403)
    assert client.get(f"/api/v1/support/tickets/{t1_id}", headers=_h(g3_tok)).status_code == 403
    assert client.post(f"/api/v1/support/tickets/{t1_id}/messages", headers=_h(g3_tok), json={"message": "Snooping"}).status_code == 403

    # Bride can view wedding ticket & reply, but CANNOT assign or change status (403)
    assert client.get(f"/api/v1/support/tickets/{t1_id}", headers=_h(bride_tok)).status_code == 200
    assert client.patch(f"/api/v1/support/tickets/{t1_id}", headers=_h(bride_tok), json={"status": "resolved"}).status_code == 403

    # Unassigned Employee 2 CANNOT view or update ticket (403)
    assert client.get(f"/api/v1/support/tickets/{t1_id}", headers=_h(emp2_tok)).status_code == 403

    # Org A reassigns ticket to Employee 2 -> Employee 2 can now reply & resolve it!
    assert client.patch(f"/api/v1/support/tickets/{t1_id}", headers=_h(org_a_tok), json={"assigned_employee_user_id": emp2["user_id"]}).status_code == 200
    assert client.post(f"/api/v1/support/tickets/{t1_id}/messages", headers=_h(emp2_tok), json={"message": "Jain counter confirmed!"}).status_code == 201
    resolved = client.patch(f"/api/v1/support/tickets/{t1_id}", headers=_h(emp2_tok), json={"status": "resolved"})
    assert resolved.status_code == 200
    assert resolved.json()["ticket"]["status"] == "resolved"

    # Org B CANNOT view Org A's ticket (403); Admin CAN monitor all tickets (200)
    assert client.get(f"/api/v1/support/tickets/{t1_id}", headers=_h(org_b_tok)).status_code == 403
    assert client.get("/api/v1/support/tickets", headers=_h(admin_tok)).json()["total"] == 1

    # --- D8: PERSISTED NOTIFICATIONS & ISOLATION ---
    g1_notifs = client.get("/api/v1/notifications", headers=_h(g1_tok))
    assert g1_notifs.status_code == 200
    assert g1_notifs.json()["unread_count"] >= 1
    first_notif_id = g1_notifs.json()["notifications"][0]["id"]

    # Guest 3 CANNOT mark Guest 1's notification read (403)
    assert client.post(f"/api/v1/notifications/{first_notif_id}/read", headers=_h(g3_tok)).status_code == 403
    assert client.post(f"/api/v1/notifications/{first_notif_id}/read", headers=_h(g1_tok)).status_code == 200
    assert client.post("/api/v1/notifications/read-all", headers=_h(g1_tok)).status_code == 200
    assert client.get("/api/v1/notifications", headers=_h(g1_tok)).json()["unread_count"] == 0
