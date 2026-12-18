"""End-to-end automated tests for the 5-role RBAC Wedding Management Platform & Customer Support."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.app import app  # noqa: E402
from backend.db import init_and_seed_db, set_db_path  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_rbac_db(tmp_path: Path):
    """Run every RBAC test against a fresh seeded temporary SQLite database."""
    db_file = tmp_path / "test_shunya_rbac.db"
    set_db_path(db_file)
    init_and_seed_db()
    yield


client = TestClient(app)


def _login(email: str, password: str) -> dict[str, str]:
    res = client.post("/api/platform/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_unauthenticated_access_blocked():
    for path in (
        "/api/platform/auth/me",
        "/api/platform/admin/overview",
        "/api/platform/org/overview",
        "/api/platform/employee/dashboard",
        "/api/platform/couple/wedding",
        "/api/platform/guest/dashboard",
        "/api/platform/support/tickets",
        "/api/platform/notifications",
    ):
        res = client.get(path)
        assert res.status_code == 401, f"Expected 401 for {path}, got {res.status_code}"


def test_role_1_admin_full_platform_control():
    headers = _login("admin@shunya.in", "Admin@123")

    ov = client.get("/api/platform/admin/overview", headers=headers)
    assert ov.status_code == 200
    body = ov.json()
    assert body["metrics"]["total_weddings"] == 4
    assert body["metrics"]["ongoing_weddings"] >= 1
    assert body["metrics"]["upcoming_weddings"] >= 1
    assert body["metrics"]["completed_weddings"] >= 1
    assert body["metrics"]["total_organisations"] == 2
    assert len(body["activities"]) >= 1

    # Admin creates a new organisation and user, updates settings
    org_res = client.post(
        "/api/platform/admin/organisations",
        headers=headers,
        json={"name": "Jaipur Royal Planners", "city": "Jaipur", "contact_email": "ops@jaipurroyal.in", "plan": "Enterprise"},
    )
    assert org_res.status_code == 200

    usr_res = client.post(
        "/api/platform/admin/users",
        headers=headers,
        json={
            "email": "newstaff@jaipurroyal.in",
            "password": "Password123",
            "full_name": "Neha Staff",
            "role": "employee",
            "organisation_id": org_res.json()["organisation"]["id"],
        },
    )
    assert usr_res.status_code == 200
    new_uid = usr_res.json()["user"]["id"]

    upd_res = client.patch(
        f"/api/platform/admin/users/{new_uid}",
        headers=headers,
        json={"role": "organisation", "active": False},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["user"]["role"] == "organisation"
    assert upd_res.json()["user"]["active"] == 0

    # Deactivated user cannot sign in
    blocked = client.post(
        "/api/platform/auth/login",
        json={"email": "newstaff@jaipurroyal.in", "password": "Password123"},
    )
    assert blocked.status_code == 403

    set_res = client.patch(
        "/api/platform/admin/settings",
        headers=headers,
        json={"settings": {"default_solver_time_limit": "12.0"}},
    )
    assert set_res.status_code == 200
    assert set_res.json()["settings"]["default_solver_time_limit"] == "12.0"


def test_role_2_organisation_weddings_calendar_and_isolation():
    org1 = _login("org@royalbandhan.in", "Org@123")

    # Forbidden from Admin console
    assert client.get("/api/platform/admin/overview", headers=org1).status_code == 403

    ov = client.get("/api/platform/org/overview", headers=org1)
    assert ov.status_code == 200
    body = ov.json()
    # Org 1 only sees its own 3 weddings, NOT Org 2's wedding #4
    wedding_ids = [w["id"] for w in body["weddings"]]
    assert 1 in wedding_ids and 2 in wedding_ids and 3 in wedding_ids
    assert 4 not in wedding_ids

    # Cannot access Org 2's wedding #4 seating
    assert client.get("/api/platform/weddings/4/seating", headers=org1).status_code == 403

    # Central calendar returns functions with assigned staff & responsibilities
    cal = client.get("/api/platform/org/calendar", headers=org1)
    assert cal.status_code == 200
    events = cal.json()["calendar_events"]
    assert len(events) >= 5
    assert any(len(ev["assigned_employees"]) > 0 for ev in events)

    # Create employee & assign to Wedding #2
    emp_res = client.post(
        "/api/platform/org/employees",
        headers=org1,
        json={"full_name": "Karan Coordinator", "email": "karan@royalbandhan.in", "phone": "+91 98290 99999"},
    )
    assert emp_res.status_code == 200
    emp_id = emp_res.json()["employee"]["id"]

    asgn_res = client.post(
        "/api/platform/org/assignments",
        headers=org1,
        json={
            "wedding_id": 2,
            "employee_user_id": emp_id,
            "assignment_role": "head",
            "responsibility": "Sangeet Stage & VIP Seating Head",
            "schedule_notes": "Arrive 17:00",
        },
    )
    assert asgn_res.status_code == 200


def test_role_3_employee_schedule_head_member_and_scoping():
    rohit = _login("rohit@royalbandhan.in", "Emp@123")

    # Blocked from Admin & Org endpoints
    assert client.get("/api/platform/admin/overview", headers=rohit).status_code == 403
    assert client.get("/api/platform/org/overview", headers=rohit).status_code == 403

    dash = client.get("/api/platform/employee/dashboard", headers=rohit)
    assert dash.status_code == 200
    body = dash.json()
    assert body["stats"]["total_weddings_handled"] == 3
    assert body["stats"]["as_head_count"] >= 2
    assert body["stats"]["as_member_count"] >= 1
    assert len(body["schedule"]) >= 3

    # Rohit CAN view assigned wedding #1 seating, CANNOT view unassigned Org2 wedding #4
    assert client.get("/api/platform/weddings/1/seating", headers=rohit).status_code == 200
    assert client.get("/api/platform/weddings/4/seating", headers=rohit).status_code == 403

    # Update assignment status
    first_aid = body["schedule"][0]["id"]
    upd = client.patch(
        f"/api/platform/employee/assignments/{first_aid}",
        headers=rohit,
        json={"status": "completed"},
    )
    assert upd.status_code == 200
    assert upd.json()["assignment"]["status"] == "completed"


def test_role_4_couple_manage_guests_preferences_and_cpsat_solve():
    couple = _login("couple@sharmaverma.in", "Couple@123")

    # Blocked from Admin/Org/Employee endpoints and other couple's wedding #2
    assert client.get("/api/platform/admin/overview", headers=couple).status_code == 403
    assert client.get("/api/platform/couple/wedding?wedding_id=2", headers=couple).status_code == 403

    w_res = client.get("/api/platform/couple/wedding", headers=couple)
    assert w_res.status_code == 200
    w_body = w_res.json()
    assert w_body["wedding"]["id"] == 1
    initial_count = len(w_body["problem"]["guests"])
    assert initial_count == 50

    # Add a new relative with elderly & warm preferences
    add_res = client.post(
        "/api/platform/couple/wedding/1/guests",
        headers=couple,
        json={
            "name": "Mausi Sunanda Sharma",
            "family_id": "F01",
            "elderly": True,
            "prefers_warm": True,
            "conflicts": [115],
        },
    )
    assert add_res.status_code == 200
    new_gid = add_res.json()["guest_id"]
    assert len(add_res.json()["problem"]["guests"]) == 51

    # Update preferences
    upd_res = client.patch(
        f"/api/platform/couple/wedding/1/guests/{new_gid}",
        headers=couple,
        json={"grandparent": True},
    )
    assert upd_res.status_code == 200

    # Solve with integrated Greedy + OR-Tools CP-SAT engine
    solve_res = client.post(
        "/api/platform/weddings/1/solve",
        headers=couple,
        json={"mode": "weighted", "time_limit_seconds": 6.0},
    )
    assert solve_res.status_code == 200
    s_body = solve_res.json()
    assert s_body["cpsat"]["feasible"] is True
    assert s_body["cpsat"]["allocated_count"] == 51
    assert s_body["cpsat"]["validation"]["all_passed"] is True


def test_role_5_guest_invitation_family_check_and_support_notifications():
    dadi = _login("dadi@sharmaverma.in", "Guest@123")
    rohit = _login("rohit@royalbandhan.in", "Emp@123")

    # Guest strictly blocked from Admin, Org, Employee, Couple, and Wedding Seating Solver endpoints
    assert client.get("/api/platform/admin/overview", headers=dadi).status_code == 403
    assert client.get("/api/platform/couple/wedding", headers=dadi).status_code == 403
    assert client.get("/api/platform/weddings/1/seating", headers=dadi).status_code == 403

    # Guest dashboard shows invitation, assigned table, seat, and family all seated together
    dash = client.get("/api/platform/guest/dashboard", headers=dadi)
    assert dash.status_code == 200
    invs = dash.json()["invitations"]
    assert len(invs) == 1
    inv = invs[0]
    assert inv["guest"]["id"] == 101
    assert inv["assigned_table"] is not None
    assert inv["assigned_table"]["accessible"] is True
    assert inv["assigned_table"]["near_heater"] is True
    assert inv["seat_number"] >= 1
    assert inv["family_id"] == "F01"
    assert inv["all_family_together"] is True

    # Guest raises a new seating concern -> auto-assigned to Head Employee (Rohit) + notification sent
    t_res = client.post(
        "/api/platform/support/tickets",
        headers=dadi,
        json={
            "wedding_id": 1,
            "category": "elderly_comfort",
            "subject": "Request extra shawl near Table",
            "description": "Please keep an extra shawl at our table for tonight.",
            "priority": "low",
        },
    )
    assert t_res.status_code == 200
    tid = t_res.json()["ticket"]["id"]
    assert t_res.json()["ticket"]["assigned_employee_name"] == "Rohit Verma"

    # Guest cannot see Couple's private ticket #2, only their own tickets
    dadi_tickets = client.get("/api/platform/support/tickets", headers=dadi).json()["tickets"]
    assert all(t["guest_name"] == "Dadi Savitri Sharma" for t in dadi_tickets)

    # Assigned employee replies and marks ticket resolved -> Guest receives notification
    rep = client.post(
        f"/api/platform/support/tickets/{tid}/messages",
        headers=rohit,
        json={"message": "Of course Dadi ji, arranging warm shawls at your table now!"},
    )
    assert rep.status_code == 200
    assert len(rep.json()["ticket"]["messages"]) == 2

    res_status = client.patch(
        f"/api/platform/support/tickets/{tid}/status",
        headers=rohit,
        json={"status": "resolved"},
    )
    assert res_status.status_code == 200
    assert res_status.json()["ticket"]["status"] == "resolved"

    # Verify Guest received resolution notification
    notifs = client.get("/api/platform/notifications", headers=dadi).json()
    assert any(f"Ticket #{tid}" in n["title"] for n in notifs["notifications"])
