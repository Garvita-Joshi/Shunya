"""Phase E Comprehensive End-to-End Wedding Operations, Scale, Financial Privacy & RBAC Tests."""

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
def phase_e_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "phase_e_ops.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("OTP_PROVIDER", "console")
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    monkeypatch.setenv("OTP_MAX_REQUESTS_PER_HOUR", "200")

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


def _onboard_otp_role(
    client: TestClient,
    otp_spy: InMemoryOTPProvider,
    endpoint: str,
    access_code: str,
    phone: str,
    purpose: str,
) -> str:
    req = client.post(
        "/api/v1/auth/otp/request",
        json={"destination": phone, "channel": "sms", "purpose": purpose, "access_code": access_code},
    )
    assert req.status_code == 200, req.text
    otp_code = otp_spy.sent[-1].code
    res = client.post(
        endpoint,
        json={
            "access_code": access_code,
            "destination": phone,
            "channel": "sms",
            "otp_code": otp_code,
        },
    )
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_phase_e_complete_wedding_operations_scale_and_security(phase_e_env) -> None:
    client, otp_spy = phase_e_env

    # 1. Admin login & register + approve Org A and Org B
    admin_tok = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "admin@shunya.test", "password": "AdminStrong123"},
    ).json()["access_token"]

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
            "name": "Udaipur Heritage Weddings",
            "org_code": "UHW",
            "owner_name": "Dev",
            "email": "dev@uhw.test",
            "password": "OrgPassword123",
            "city": "Udaipur",
        },
    ).json()["organisation"]["id"]

    assert client.post(
        f"/api/v1/admin/organisations/{org_a_id}/decision",
        headers=_h(admin_tok),
        json={"decision": "APPROVED"},
    ).status_code == 200
    assert client.post(
        f"/api/v1/admin/organisations/{org_b_id}/decision",
        headers=_h(admin_tok),
        json={"decision": "APPROVED"},
    ).status_code == 200

    org_a_tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "meera@rbe.test", "password": "OrgPassword123"},
    ).json()["access_token"]
    org_b_tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "dev@uhw.test", "password": "OrgPassword123"},
    ).json()["access_token"]

    # 2. Org A creates a wedding + employee, assigns employee, and invites bride + guest
    w_res = client.post(
        "/api/v1/org/weddings",
        headers=_h(org_a_tok),
        json={
            "title": "Tara & Arjun Royal Wedding",
            "couple_names": "Tara & Arjun",
            "city": "Jaipur",
            "venue": "Rambagh Palace",
            "start_date": "2026-11-20",
            "end_date": "2026-11-23",
        },
    )
    assert w_res.status_code == 201, w_res.text
    wedding_id = w_res.json()["wedding"]["id"]

    emp_res = client.post(
        "/api/v1/org/employees",
        headers=_h(org_a_tok),
        json={
            "full_name": "Karan Coordinator",
            "designation": "Operations Lead",
            "phone": "+919822001100",
            "password": "EmpPassword123",
        },
    )
    assert emp_res.status_code == 201, emp_res.text
    emp_code = emp_res.json()["employee"]["employee_code"]
    emp_user_id = emp_res.json()["employee"]["user_id"]

    assert client.post(
        f"/api/v1/org/weddings/{wedding_id}/assignments",
        headers=_h(org_a_tok),
        json={
            "employee_user_id": emp_user_id,
            "assignment_role": "head",
            "responsibility": "Operations & Logistics",
        },
    ).status_code == 201

    emp_tok = client.post(
        "/api/v1/auth/employee/login",
        json={"employee_code": emp_code, "password": "EmpPassword123"},
    ).json()["access_token"]

    bride_inv = client.post(
        f"/api/v1/org/weddings/{wedding_id}/invitations",
        headers=_h(org_a_tok),
        json={"invite_type": "bride", "intended_name": "Tara", "intended_phone": "+919811110001"},
    )
    assert bride_inv.status_code in (200, 201), bride_inv.text
    bride_tok = _onboard_otp_role(
        client, otp_spy, "/api/v1/auth/couple/onboard", bride_inv.json()["access_code"], "+919811110001", "bride_onboard"
    )

    gp_ramesh = client.post(
        f"/api/v1/couple/weddings/{wedding_id}/guests",
        headers=_h(bride_tok),
        json={"solver_guest_id": 1001, "full_name": "Ramesh Mama", "phone": "+919811110009", "family_id": "FAM-MAMA"},
    )
    assert gp_ramesh.status_code == 201, gp_ramesh.text
    ramesh_gp_id_init = gp_ramesh.json()["guest"]["id"]

    guest_inv_res = client.post(
        f"/api/v1/couple/weddings/{wedding_id}/invitations/guest",
        headers=_h(bride_tok),
        json={
            "intended_name": "Ramesh Mama",
            "intended_phone": "+919811110009",
            "guest_profile_id": ramesh_gp_id_init,
        },
    )
    assert guest_inv_res.status_code in (200, 201), guest_inv_res.text
    guest_tok = _onboard_otp_role(
        client,
        otp_spy,
        "/api/v1/auth/guest/onboard",
        guest_inv_res.json()["access_code"],
        "+919811110009",
        "guest_onboard",
    )

    # 3. E1 Wedding Lifecycle: invalid transition rejected & couple blocked from archiving
    assert (
        client.patch(
            f"/api/v1/ops/weddings/{wedding_id}/lifecycle",
            headers=_h(bride_tok),
            json={"archive": True},
        ).status_code
        == 403
    )
    lc_ok = client.patch(
        f"/api/v1/ops/weddings/{wedding_id}/lifecycle",
        headers=_h(org_a_tok),
        json={
            "status": "upcoming",
            "description": "3-day heritage celebration in Jaipur",
            "contact_email": "concierge@rbe.test",
            "operational_notes": "VIP airport pickup arranged",
        },
    )
    assert lc_ok.status_code == 200
    assert lc_ok.json()["wedding"]["status"] == "upcoming"

    lc_ongoing = client.patch(
        f"/api/v1/ops/weddings/{wedding_id}/lifecycle",
        headers=_h(org_a_tok),
        json={"status": "ongoing"},
    )
    assert lc_ongoing.status_code == 200
    # ongoing -> planning is disallowed
    assert (
        client.patch(
            f"/api/v1/ops/weddings/{wedding_id}/lifecycle",
            headers=_h(org_a_tok),
            json={"status": "planning"},
        ).status_code
        == 400
    )

    # 4. E3 & E2 & E9 Venues, Capacity Warnings & Overlapping Schedule Conflicts
    v1 = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/venues",
        headers=_h(org_a_tok),
        json={
            "name": "Surya Courtyard",
            "address": "Jaipur Old City",
            "venue_type": "Courtyard",
            "capacity": 200,
            "facilities": ["Ramp", "AV Stage"],
            "accessibility_info": "Step-free access",
        },
    )
    assert v1.status_code == 201
    venue_id = v1.json()["venue"]["id"]

    # Out-of-window date rejected
    assert (
        client.post(
            f"/api/v1/ops/weddings/{wedding_id}/functions",
            headers=_h(org_a_tok),
            json={
                "name": "Pre-Party",
                "event_date": "2026-11-10",
                "start_time": "18:00",
                "end_time": "22:00",
            },
        ).status_code
        == 400
    )

    fn1 = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/functions",
        headers=_h(org_a_tok),
        json={
            "name": "Sangeet Gala",
            "event_date": "2026-11-21",
            "start_time": "19:00",
            "end_time": "22:30",
            "venue_id": venue_id,
            "expected_attendance": 250,  # exceeds venue capacity 200 -> warning
        },
    )
    assert fn1.status_code == 201, fn1.text
    fn1_id = fn1.json()["function"]["id"]
    assert any("Capacity warning" in w for w in fn1.json()["warnings"])

    fn2 = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/functions",
        headers=_h(org_a_tok),
        json={
            "name": "Mehendi Cocktail",
            "event_date": "2026-11-21",
            "start_time": "21:00",  # overlaps with fn1 19:00-22:30
            "end_time": "23:30",
            "venue_id": venue_id,
            "expected_attendance": 120,
        },
    )
    assert fn2.status_code == 201, fn2.text
    fn2_id = fn2.json()["function"]["id"]
    assert any("Schedule overlap" in w for w in fn2.json()["warnings"])

    cal = client.get(f"/api/v1/ops/weddings/{wedding_id}/calendar", headers=_h(emp_tok))
    assert cal.status_code == 200
    assert len(cal.json()["conflicts"]) >= 1

    # 5. E4 & E5 Family Group + 400-Guest Bulk CSV Preview/Commit + Pagination + Function RSVPs
    fam = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/families",
        headers=_h(bride_tok),
        json={
            "code": "FAM-KAPOOR",
            "family_name": "Kapoor Joint Family",
            "representative_name": "Raj Kapoor",
            "seating_preference_note": "Keep elderly together near stage",
        },
    )
    assert fam.status_code == 201

    csv_lines = ["full_name,family_id,phone,relationship_category,dietary_preference,accessibility_needs,rsvp_status"]
    for i in range(1, 401):
        acc = "wheelchair" if i % 40 == 0 else ""
        fam_code = f"FAM-{(i - 1) // 5 + 1:02d}"
        csv_lines.append(
            f"Guest {i},{fam_code},+9199{i:08d},relative,veg,{acc},accepted"
        )
    csv_payload = "\n".join(csv_lines)

    prev = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/guests/import-csv",
        headers=_h(bride_tok),
        json={"csv_text": csv_payload, "preview": True},
    )
    assert prev.status_code == 200
    assert prev.json()["valid_count"] == 400
    assert prev.json()["errors"] == []

    imp = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/guests/import-csv",
        headers=_h(org_a_tok),
        json={"csv_text": csv_payload, "preview": False},
    )
    assert imp.status_code == 200
    assert imp.json()["imported_count"] == 400

    page1 = client.get(
        f"/api/v1/ops/weddings/{wedding_id}/guests?page=1&page_size=25",
        headers=_h(bride_tok),
    )
    assert page1.status_code == 200
    assert page1.json()["total"] == 401  # 400 CSV + 1 Ramesh Mama
    assert len(page1.json()["guests"]) == 25

    # Find Ramesh Mama's guest_profile.id and a subset of guests for function 1
    ramesh_row = client.get(
        f"/api/v1/ops/weddings/{wedding_id}/guests?search=Ramesh",
        headers=_h(org_a_tok),
    ).json()["guests"][0]
    ramesh_gp_id = ramesh_row["id"]
    first_24_ids = [g["id"] for g in page1.json()["guests"][:24]]

    # Invite Ramesh + 23 others to Sangeet (fn1), NOT to Mehendi Cocktail (fn2)
    inv_fn1 = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/functions/{fn1_id}/invitations",
        headers=_h(bride_tok),
        json={"guest_profile_ids": list({ramesh_gp_id, *first_24_ids})},
    )
    assert inv_fn1.status_code == 201
    assert inv_fn1.json()["total_invited"] >= 24

    # Guest lists own per-function RSVPs -> sees fn1 only
    g_rsvps = client.get(
        f"/api/v1/ops/guest/weddings/{wedding_id}/function-rsvps",
        headers=_h(guest_tok),
    )
    assert g_rsvps.status_code == 200
    assert len(g_rsvps.json()["function_rsvps"]) == 1
    assert g_rsvps.json()["function_rsvps"][0]["function_id"] == fn1_id

    # Guest updates RSVP for fn1 (invited) -> 200, fn2 (NOT invited) -> 403
    assert (
        client.patch(
            f"/api/v1/ops/guest/functions/{fn1_id}/rsvp",
            headers=_h(guest_tok),
            json={"rsvp_status": "accepted", "accompanying_count": 2, "dietary_note": "Jain meal"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/ops/guest/functions/{fn2_id}/rsvp",
            headers=_h(guest_tok),
            json={"rsvp_status": "accepted", "accompanying_count": 0},
        ).status_code
        == 403
    )

    # 6. E6 Extended Task Lifecycle (blocked + notes + progress)
    t_res = client.post(
        f"/api/v1/org/weddings/{wedding_id}/tasks",
        headers=_h(org_a_tok),
        json={
            "title": "Confirm valet parking",
            "assigned_to_user_id": emp_user_id,
            "priority": "high",
            "due_date": "2026-11-19",
        },
    )
    assert t_res.status_code == 201
    task_id = t_res.json()["task"]["id"]

    t_upd = client.patch(
        f"/api/v1/ops/tasks/{task_id}",
        headers=_h(emp_tok),
        json={"status": "blocked", "blocker_note": "Awaiting palace security pass"},
    )
    assert t_upd.status_code == 200
    assert t_upd.json()["task"]["status"] == "blocked"
    assert "security pass" in t_upd.json()["task"]["blocker_note"]

    # 7. E7 & E8 Vendors, Budget & STRICT Financial Isolation
    vend = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/vendors",
        headers=_h(org_a_tok),
        json={
            "name": "Jaipur Royal Catering",
            "category": "caterer",
            "contact_person": "Mahesh",
            "booking_status": "booked",
            "payment_status": "advance_paid",
            "agreed_amount_inr": 600000,
            "advance_amount_inr": 200000,
            "payment_due_date": "2026-11-18",
        },
    )
    assert vend.status_code == 201
    vendor_id = vend.json()["vendor"]["id"]

    # Budget upsert + item
    b_put = client.put(
        f"/api/v1/ops/weddings/{wedding_id}/budget",
        headers=_h(org_a_tok),
        json={"total_planned_budget_inr": 1000000, "currency": "INR"},
    )
    assert b_put.status_code == 200

    b_item = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/budget/items",
        headers=_h(org_a_tok),
        json={
            "vendor_id": vendor_id,
            "category": "catering",
            "title": "Royal Feast",
            "planned_amount_inr": 600000,
            "estimated_amount_inr": 600000,
            "actual_amount_inr": 650000,
            "advance_paid_inr": 200000,
            "payment_status": "advance_paid",
        },
    )
    assert b_item.status_code == 201

    b_couple = client.get(f"/api/v1/ops/weddings/{wedding_id}/budget", headers=_h(bride_tok))
    assert b_couple.status_code == 200
    assert b_couple.json()["budget"]["total_actual_inr"] == 650000
    assert b_couple.json()["budget"]["outstanding_inr"] == 450000
    assert b_couple.json()["budget"]["remaining_budget_inr"] == 350000

    # STRICT SECURITY: Employee & Guest get 403 on budget and financial reports; employee gets redacted vendor response
    assert client.get(f"/api/v1/ops/weddings/{wedding_id}/budget", headers=_h(emp_tok)).status_code == 403
    assert client.get(f"/api/v1/ops/weddings/{wedding_id}/budget", headers=_h(guest_tok)).status_code == 403
    assert client.get(f"/api/v1/ops/weddings/{wedding_id}/vendors", headers=_h(guest_tok)).status_code == 403
    assert client.get(f"/api/v1/ops/weddings/{wedding_id}/guests", headers=_h(guest_tok)).status_code == 403

    emp_v = client.get(f"/api/v1/ops/weddings/{wedding_id}/vendors", headers=_h(emp_tok))
    assert emp_v.status_code == 200
    assert "agreed_amount_inr" not in emp_v.json()["vendors"][0]
    assert "advance_amount_inr" not in emp_v.json()["vendors"][0]

    # Cross-org isolation: Org B gets 403 on Org A's wedding ops
    assert client.get(f"/api/v1/ops/weddings/{wedding_id}/budget", headers=_h(org_b_tok)).status_code == 403
    assert client.get(f"/api/v1/ops/weddings/{wedding_id}/guests", headers=_h(org_b_tok)).status_code == 403

    # 8. E10 Real Progress (non-financial for employee, with budget for bride)
    prog_emp = client.get(f"/api/v1/ops/weddings/{wedding_id}/progress", headers=_h(emp_tok))
    assert prog_emp.status_code == 200
    assert "budget" not in prog_emp.json()
    assert prog_emp.json()["guests"]["total"] == 401

    prog_bride = client.get(f"/api/v1/ops/weddings/{wedding_id}/progress", headers=_h(bride_tok))
    assert prog_bride.status_code == 200
    assert prog_bride.json()["budget"]["utilization_pct"] == 65

    # 9. E11 Function-scoped CP-SAT Seating Solve (uses existing protected solver unmodified)
    solve_fn = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/seating/solve",
        headers=_h(org_a_tok),
        json={"solver": "cpsat", "function_id": fn1_id, "time_limit_seconds": 8.0},
    )
    assert solve_fn.status_code == 200, solve_fn.text
    assert solve_fn.json()["summary"]["feasible"] is True
    assert solve_fn.json()["summary"]["function_id"] == fn1_id
    assert solve_fn.json()["summary"]["guest_count"] >= 24

    # Full-roster 401-guest solve
    solve_all = client.post(
        f"/api/v1/ops/weddings/{wedding_id}/seating/solve",
        headers=_h(org_a_tok),
        json={"solver": "greedy", "time_limit_seconds": 8.0},
    )
    assert solve_all.status_code == 200, solve_all.text
    assert solve_all.json()["summary"]["guest_count"] == 401
    assert len(solve_all.json()["assignments"]) == 401

    # 10. E12 Authorised CSV Report Exports + Financial Report RBAC
    rep_guests = client.get(f"/api/v1/ops/weddings/{wedding_id}/reports/guests", headers=_h(bride_tok))
    assert rep_guests.status_code == 200
    assert "text/csv" in rep_guests.headers["content-type"]
    assert "Ramesh Mama" in rep_guests.text

    rep_budget_org = client.get(f"/api/v1/ops/weddings/{wedding_id}/reports/budget", headers=_h(org_a_tok))
    assert rep_budget_org.status_code == 200
    assert "Royal Feast" in rep_budget_org.text

    # Employee blocked from budget & vendor reports; guest blocked from all reports
    assert client.get(f"/api/v1/ops/weddings/{wedding_id}/reports/budget", headers=_h(emp_tok)).status_code == 403
    assert client.get(f"/api/v1/ops/weddings/{wedding_id}/reports/vendors", headers=_h(emp_tok)).status_code == 403
    assert client.get(f"/api/v1/ops/weddings/{wedding_id}/reports/guests", headers=_h(guest_tok)).status_code == 403
