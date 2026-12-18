"""End-to-end tests for standalone (self-managed) Bride/Groom couples without a wedding organisation."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app import app
from backend.core.database import Base, build_engine, build_session_factory, get_db
from backend.models import seed_roles_and_permissions
from backend.services.dev_seed import seed_dev_test_accounts


@pytest.fixture()
def standalone_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "standalone_couple.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)

    engine = build_engine(db_url)
    Base.metadata.create_all(bind=engine)
    session_factory = build_session_factory(engine)
    with session_factory() as db:
        seed_roles_and_permissions(db)
        db.commit()
        seed_dev_test_accounts(db)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    yield client

    app.dependency_overrides.pop(get_db, None)
    engine.dispose()


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_standalone_couple_full_self_managed_lifecycle_and_isolation(standalone_client: TestClient) -> None:
    client = standalone_client

    # 1. Standalone Bride registers without an organisation
    reg = client.post(
        "/api/v1/auth/couple/register",
        json={
            "role": "bride",
            "full_name": "Meera SelfPlanned",
            "email": "meera.solo@shunya.test",
            "password": "Password123!",
            "wedding_title": "Meera & Kabir Self-Planned Shaadi",
            "couple_names": "Meera & Kabir",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_body = reg.json()
    bride_tok = reg_body["access_token"]
    wid = reg_body["wedding_id"]
    assert reg_body["user"]["is_standalone_couple"] is True

    # Workspace exposes is_self_managed=True and starter ceremony
    ws = client.get(f"/api/v1/couple/weddings/{wid}/workspace", headers=_hdr(bride_tok))
    assert ws.status_code == 200
    ws_body = ws.json()
    assert ws_body["wedding"]["is_self_managed"] is True
    assert len(ws_body["functions"]) >= 1

    # 2. Standalone Bride can manage venues, ceremonies, vendors, budget, and announcements
    v_res = client.post(
        f"/api/v1/ops/weddings/{wid}/venues",
        headers=_hdr(bride_tok),
        json={"name": "Lotus Courtyard", "venue_type": "Banquet Lawn", "capacity": 250},
    )
    assert v_res.status_code == 201, v_res.text

    f_res = client.post(
        f"/api/v1/ops/weddings/{wid}/functions",
        headers=_hdr(bride_tok),
        json={
            "name": "Mehendi Afternoon",
            "event_date": "2026-12-20",
            "start_time": "14:00",
            "end_time": "17:00",
            "venue": "Lotus Courtyard",
        },
    )
    assert f_res.status_code == 201, f_res.text

    vend_res = client.post(
        f"/api/v1/ops/weddings/{wid}/vendors",
        headers=_hdr(bride_tok),
        json={"name": "Jaipur Caterers", "category": "caterer", "agreed_amount_inr": 250000},
    )
    assert vend_res.status_code == 201, vend_res.text

    bud_res = client.put(
        f"/api/v1/ops/weddings/{wid}/budget",
        headers=_hdr(bride_tok),
        json={"total_planned_budget_inr": 1500000, "currency": "INR", "notes": "Self-funded"},
    )
    assert bud_res.status_code == 200, bud_res.text

    item_res = client.post(
        f"/api/v1/ops/weddings/{wid}/budget/items",
        headers=_hdr(bride_tok),
        json={"category": "caterer", "title": "Dinner Banquet", "planned_amount_inr": 250000, "actual_amount_inr": 250000},
    )
    assert item_res.status_code == 201, item_res.text

    # 3. Add guests (including wheelchair/grandparent/VIP flags directly) and run CP-SAT seating solver
    guest_specs = [
        (101, "Dadi Sharma", "FAM-01", {"wheelchair": True, "grandparent": True, "elderly": True, "prefers_warm": True, "vip": True}),
        (102, "Rajesh Sharma", "FAM-01", {"vip": True}),
        (103, "Neha Verma", "FAM-02", {}),
        (104, "Rohan Verma", "FAM-02", {}),
    ]
    created_guest_ids = {}
    for idx, name, fam, flags in guest_specs:
        g_add = client.post(
            f"/api/v1/couple/weddings/{wid}/guests",
            headers=_hdr(bride_tok),
            json={"solver_guest_id": idx, "full_name": name, "family_id": fam, **flags},
        )
        assert g_add.status_code == 201, g_add.text
        g_body = g_add.json()["guest"]
        created_guest_ids[idx] = g_body["id"]
        assert g_body["wheelchair"] is bool(flags.get("wheelchair", False))
        assert g_body["grandparent"] is bool(flags.get("grandparent", False))
        assert g_body["vip"] is bool(flags.get("vip", False))

    # Toggle comfort/accessibility flags on an existing guest via PATCH
    patch_res = client.patch(
        f"/api/v1/couple/weddings/{wid}/guests/{created_guest_ids[103]}",
        headers=_hdr(bride_tok),
        json={"wheelchair": True, "prefers_warm": True},
    )
    assert patch_res.status_code == 200, patch_res.text
    assert patch_res.json()["guest"]["wheelchair"] is True
    assert patch_res.json()["guest"]["prefers_warm"] is True

    # Submit a couple seating preference linked by guest_profile_id (auto-applied for standalone couple)
    pref_res = client.post(
        f"/api/v1/couple/weddings/{wid}/seating-preferences",
        headers=_hdr(bride_tok),
        json={
            "guest_profile_id": created_guest_ids[104],
            "guest_name": "Rohan Verma",
            "elderly_comfort": True,
            "wheelchair_accessible": False,
            "family_grouping_note": "Seat near heater with FAM-02",
        },
    )
    assert pref_res.status_code == 201, pref_res.text
    assert pref_res.json()["preference"]["status"] == "applied"

    seat_get = client.get(f"/api/v1/org/weddings/{wid}/seating", headers=_hdr(bride_tok))
    assert seat_get.status_code == 200, seat_get.text
    prob_guests = {g["id"]: g for g in seat_get.json()["problem"]["guests"]}
    assert prob_guests[101]["wheelchair"] is True
    assert prob_guests[101]["grandparent"] is True
    assert prob_guests[101]["vip"] is True
    assert prob_guests[103]["wheelchair"] is True
    assert prob_guests[103]["prefers_warm"] is True
    assert prob_guests[104]["elderly"] is True
    assert prob_guests[104]["prefers_warm"] is True

    seat_solve = client.post(
        f"/api/v1/org/weddings/{wid}/seating/solve",
        headers=_hdr(bride_tok),
        json={"solver": "cpsat", "time_limit_seconds": 6.0},
    )
    assert seat_solve.status_code == 200, seat_solve.text
    assert seat_solve.json()["summary"]["feasible"] is True
    assert len(seat_solve.json()["assignments"]) == 4

    # Verify wheelchair guests 101 and 103 were seated at accessible tables & grandparent 101 at warm/draught-free
    ws_after = client.get(f"/api/v1/couple/weddings/{wid}/workspace", headers=_hdr(bride_tok))
    assert ws_after.status_code == 200
    ws_after_body = ws_after.json()
    assert len(ws_after_body["seating_assignments"]) == 4
    assert len(ws_after_body["seating_problem"]["tables"]) >= 1
    tables_by_id = {t["id"]: t for t in ws_after_body["seating_problem"]["tables"]}
    t101 = tables_by_id[ws_after_body["seating_assignments"]["101"]]
    t103 = tables_by_id[ws_after_body["seating_assignments"]["103"]]
    assert t101["accessible"] is True and t101["near_heater"] is True and t101["draught_free"] is True
    assert t103["accessible"] is True

    ops_solve = client.post(
        f"/api/v1/ops/weddings/{wid}/seating/solve",
        headers=_hdr(bride_tok),
        json={"solver": "cpsat", "time_limit_seconds": 6.0},
    )
    assert ops_solve.status_code == 200, ops_solve.text
    assert ops_solve.json()["summary"]["feasible"] is True

    ann_res = client.post(
        f"/api/v1/org/weddings/{wid}/announcements",
        headers=_hdr(bride_tok),
        json={"title": "Welcome!", "body": "Seating is now live!", "audience": "all"},
    )
    assert ann_res.status_code == 201, ann_res.text

    # 4. Invite Groom Partner to co-manage the standalone wedding
    p_inv = client.post(
        f"/api/v1/couple/weddings/{wid}/invitations/partner",
        headers=_hdr(bride_tok),
        json={"intended_name": "Kabir Partner", "intended_email": "kabir.solo@shunya.test"},
    )
    assert p_inv.status_code == 201, p_inv.text
    assert p_inv.json()["partner_role"] == "groom"
    partner_code = p_inv.json()["access_code"]

    p_onb = client.post(
        "/api/v1/auth/couple/onboard",
        json={
            "access_code": partner_code,
            "destination": "kabir.solo@shunya.test",
            "channel": "email",
            "password": "Password123!",
            "full_name": "Kabir Partner",
        },
    )
    assert p_onb.status_code == 200, p_onb.text
    groom_tok = p_onb.json()["access_token"]
    assert p_onb.json()["user"]["is_standalone_couple"] is True

    # Groom can also load and solve seating on the shared standalone wedding
    g_seat = client.get(f"/api/v1/org/weddings/{wid}/seating", headers=_hdr(groom_tok))
    assert g_seat.status_code == 200

    # 5. Security boundary: Org-managed couple (RBE) MUST remain blocked (403)
    org_bride_login = client.post(
        "/api/v1/auth/couple/login",
        json={"identifier": "bride@shunya.test", "password": "12345"},
    )
    assert org_bride_login.status_code == 200
    org_bride_tok = org_bride_login.json()["access_token"]
    assert org_bride_login.json()["user"]["is_standalone_couple"] is False
    org_bride_wid = client.get("/api/v1/couple/dashboard", headers=_hdr(org_bride_tok)).json()["weddings"][0]["id"]

    assert (
        client.post(
            f"/api/v1/org/weddings/{org_bride_wid}/seating/solve",
            headers=_hdr(org_bride_tok),
            json={"solver": "cpsat", "time_limit_seconds": 4.0},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/couple/weddings/{org_bride_wid}/invitations/partner",
            headers=_hdr(org_bride_tok),
            json={"intended_name": "Blocked Partner", "intended_email": "x@y.com"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/ops/weddings/{org_bride_wid}/venues",
            headers=_hdr(org_bride_tok),
            json={"name": "Blocked Venue"},
        ).status_code
        == 403
    )

    # 6. Cross-wedding isolation: Another standalone couple CANNOT touch Meera's wedding
    other_reg = client.post(
        "/api/v1/auth/couple/register",
        json={
            "role": "groom",
            "full_name": "Other Groom",
            "email": "other.solo@shunya.test",
            "password": "Password123!",
        },
    )
    assert other_reg.status_code == 201
    other_tok = other_reg.json()["access_token"]
    assert client.get(f"/api/v1/org/weddings/{wid}/seating", headers=_hdr(other_tok)).status_code == 403
    assert (
        client.post(
            f"/api/v1/ops/weddings/{wid}/venues",
            headers=_hdr(other_tok),
            json={"name": "Intruder Venue"},
        ).status_code
        == 403
    )
