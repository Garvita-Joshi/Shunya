"""Comprehensive regression tests for Task 1 (resource-constrained optimization),
Task 2 (production forgot/reset password), and Task 3 (empty workspace & tenant isolation).
"""

from __future__ import annotations

import logging
import sys
import time
import uuid
from datetime import timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from backend.app import app  # noqa: E402
from backend.core.database import build_engine, build_session_factory, get_db  # noqa: E402
from backend.models import AuthSession, PasswordResetToken, User, Wedding  # noqa: E402
from backend.routers.auth_v1 import router as auth_v1_router  # noqa: E402
from backend.services.auth_service import (  # noqa: E402
    create_auth_session,
    register_couple,
    register_organisation,
    utc_now,
)
from backend.services.redis_runtime import result_cache  # noqa: E402
from shaadi_solver import (  # noqa: E402
    ConstraintConfig,
    EventConfig,
    Guest,
    ReallocationEvent,
    ReallocationService,
    SeatingProblem,
    SolverWeights,
    Table,
    solve_cpsat,
    solve_greedy,
    validate_hard_constraints,
)
from shaadi_solver.generator import generate_wedding_scenario  # noqa: E402


# ---------------------------------------------------------------------------
# TASK 1: Resource-Constrained Optimization & Graceful Degradation
# ---------------------------------------------------------------------------


def test_more_elderly_than_heated_capacity_graceful_best_possible() -> None:
    """8 elderly guests with only 1 heated 4-seat table still seats everyone safely & maximizes warmth."""
    guests = [
        Guest(id=i, name=f"Elder {i}", family_id=f"F{(i - 1) // 4 + 1}", elderly=True)
        for i in range(1, 9)
    ]
    tables = [
        Table(id=1, capacity=4, near_heater=True, accessible=True),
        Table(id=2, capacity=4, near_heater=False, accessible=False),
    ]
    problem = SeatingProblem(
        name="Elderly Heat Shortage",
        guests=guests,
        tables=tables,
        event_config=EventConfig(allocation_mode="best_possible", available_movable_heaters=0),
    )

    for solver in (solve_greedy, solve_cpsat):
        sol = solver(problem)
        assert sol.feasible is True
        assert sol.allocation_status == "complete"
        assert len(sol.assignments) == 8
        assert sol.hard_violations == []
        assert sol.breakdown is not None
        assert sol.breakdown.elderly_warm_requested == 8
        assert sol.breakdown.elderly_warm_satisfied == 4
        assert sol.breakdown.elderly_warm_unmet == 4
        assert sol.resource_summary["elderly_warm_satisfied"] == 4
        assert sol.resource_summary["comfort_preferences_unmet"] == 4
        assert any("heater" in rec["title"].lower() for rec in sol.resource_summary["recommendations"])


def test_more_wheelchair_than_bays_best_possible_vs_strict() -> None:
    """5 wheelchair guests with 2 wheelchair bays safely seat 2 wheelchair + general guests in best_possible."""
    guests = [
        Guest(id=1, name="WC 1", wheelchair=True),
        Guest(id=2, name="WC 2", wheelchair=True),
        Guest(id=3, name="WC 3", wheelchair=True),
        Guest(id=4, name="WC 4", wheelchair=True),
        Guest(id=5, name="WC 5", wheelchair=True),
        Guest(id=6, name="Gen 1"),
        Guest(id=7, name="Gen 2"),
    ]
    tables = [
        Table(id=1, capacity=4, accessible=True, wheelchair_spots=2),
        Table(id=2, capacity=4, accessible=False, wheelchair_spots=0),
    ]
    problem = SeatingProblem(
        guests=guests,
        tables=tables,
        event_config=EventConfig(allocation_mode="best_possible"),
    )

    for solver in (solve_greedy, solve_cpsat):
        sol = solver(problem)
        assert sol.feasible is True
        assert sol.allocation_status == "partial"
        assert sol.hard_violations == []
        assert sol.resource_summary["wheelchair_requested"] == 5
        assert sol.resource_summary["wheelchair_accommodated"] == 2
        assert sol.resource_summary["wheelchair_bays_used"] == 2
        assert sol.resource_summary["wheelchair_bays_available"] == 2
        assert sol.resource_summary["unallocated_guests_count"] == 3
        # Verify the 2 seated wheelchair guests sit strictly at accessible Table 1
        seated_wc = [gid for gid in (1, 2, 3, 4, 5) if gid in sol.assignments]
        assert len(seated_wc) == 2
        assert all(sol.assignments[gid] == 1 for gid in seated_wc)
        # Unallocated guests have clear wheelchair reason
        assert all("wheelchair" in item["reason"].lower() for item in sol.unallocated_guests)

        val = validate_hard_constraints(problem, sol.assignments, include_phase2=True, allow_partial=True)
        assert val["all_passed"] is True

    strict_sol = solve_cpsat(problem, allocation_mode="strict")
    assert strict_sol.status == "INFEASIBLE"
    assert strict_sol.feasible is False


def test_combined_wheelchair_and_warmth_no_double_counting() -> None:
    """Guests with elderly+grandparent+prefers_warm count once for warm demand; bays never double-count."""
    guests = [
        Guest(id=1, name="Dadi", family_id="F1", wheelchair=True, elderly=True, grandparent=True, prefers_warm=True, space_required=2),
        Guest(id=2, name="Bua", family_id="F1", wheelchair=True, space_required=2),
        Guest(id=3, name="Nana", family_id="F2", elderly=True, grandparent=True, prefers_warm=True),
        Guest(id=4, name="Young", family_id="F2"),
    ]
    tables = [
        Table(id=1, capacity=4, accessible=True, wheelchair_spots=2, near_heater=True, draught_free=True),
        Table(id=2, capacity=4, accessible=False, near_heater=False, draught_free=True),
    ]
    problem = SeatingProblem(
        guests=guests,
        tables=tables,
        constraints=ConstraintConfig(grandparent_comfort=False),
        event_config=EventConfig(allocation_mode="best_possible"),
    )
    sol = solve_cpsat(problem)
    assert sol.status == "OPTIMAL"
    assert sol.allocation_status == "complete"
    assert sol.assignments[1] == 1
    assert sol.assignments[2] == 1
    assert sol.resource_summary["wheelchair_accommodated"] == 2
    assert sol.resource_summary["elderly_and_warm_requested"] == 2  # Dadi + Nana counted ONCE each!
    assert sol.resource_summary["wheelchair_bays_used"] == 2


def test_zero_heaters_and_zero_wheelchair_bays() -> None:
    """Zero fixed/movable heaters + zero wheelchair bays behave cleanly for both soft and mandatory flags."""
    # Case A: Zero heaters, soft elderly + 1 mandatory medical warmth guest
    prob_no_heat = SeatingProblem(
        guests=[
            Guest(id=1, name="Soft Elder", elderly=True),
            Guest(id=2, name="Medical Warm", mandatory_requirements=["medical_warmth"]),
            Guest(id=3, name="General"),
        ],
        tables=[Table(id=1, capacity=5, near_heater=False, movable_heater_eligible=False)],
        event_config=EventConfig(allocation_mode="best_possible", available_movable_heaters=0),
    )
    sol_heat = solve_cpsat(prob_no_heat)
    assert sol_heat.feasible is True
    assert sol_heat.allocation_status == "partial"
    assert 1 in sol_heat.assignments  # soft elderly seated safely
    assert 3 in sol_heat.assignments
    assert 2 not in sol_heat.assignments  # mandatory medical warmth protected, never forced onto cold table

    # Case B: Zero wheelchair bays
    prob_no_wc = SeatingProblem(
        guests=[
            Guest(id=1, name="WC User", wheelchair=True),
            Guest(id=2, name="Gen 1"),
        ],
        tables=[Table(id=1, capacity=4, accessible=False, wheelchair_spots=0)],
        event_config=EventConfig(allocation_mode="best_possible"),
    )
    sol_wc = solve_cpsat(prob_no_wc)
    assert sol_wc.feasible is True
    assert sol_wc.allocation_status == "partial"
    assert sol_wc.assignments == {2: 1}
    assert sol_wc.resource_summary["wheelchair_accommodated"] == 0
    assert sol_wc.resource_summary["wheelchair_requested"] == 1


def test_movable_heater_inventory_conservation_and_unneeded_avoidance() -> None:
    """Movable heaters respect physical unit inventory and stay off when unneeded."""
    # 1 movable heater unit (covers 1 table), 2 cold tables with elderly at 1 table and young at the other
    prob = SeatingProblem(
        guests=[
            Guest(id=1, name="Elder A", elderly=True, family_id="F1"),
            Guest(id=2, name="Elder B", elderly=True, family_id="F1"),
            Guest(id=3, name="Young C", family_id="F2"),
            Guest(id=4, name="Young D", family_id="F2"),
        ],
        tables=[
            Table(id=1, capacity=2, near_heater=False, movable_heater_eligible=True),
            Table(id=2, capacity=2, near_heater=False, movable_heater_eligible=True),
            Table(id=3, capacity=2, near_heater=False, movable_heater_eligible=True),
        ],
        weights=SolverWeights(family_split=100, elderly_no_heater=50, heater_unit_cost=15),
        event_config=EventConfig(
            allocation_mode="best_possible",
            available_movable_heaters=2,
            heater_tables_per_unit=1,
        ),
    )
    sol = solve_cpsat(prob)
    assert sol.status == "OPTIMAL"
    assert sol.hard_violations == []
    # Both elders sit together on 1 table -> CP-SAT activates ONLY 1 movable heater (not 2!)
    assert len(sol.heater_assignments) == 1
    assert sol.breakdown.movable_heaters_used == 1
    assert sol.breakdown.elderly_without_heater == 0

    # With 0 warm guests, CP-SAT activates 0 movable heaters despite inventory=2
    prob_young = SeatingProblem(
        guests=[Guest(id=10, name="Y1"), Guest(id=11, name="Y2")],
        tables=[Table(id=1, capacity=4, near_heater=False, movable_heater_eligible=True)],
        weights=SolverWeights(heater_unit_cost=15),
        event_config=EventConfig(allocation_mode="best_possible", available_movable_heaters=2),
    )
    sol_young = solve_cpsat(prob_young)
    assert sol_young.heater_assignments == []
    assert sol_young.breakdown.movable_heaters_used == 0


def test_sufficient_resources_and_mandatory_conflict_preservation() -> None:
    """Sufficient resources achieve complete optimal solution; conflicts & capacity never relax."""
    guests = [
        Guest(id=1, name="Conf A", conflicts=[2]),
        Guest(id=2, name="Conf B", conflicts=[1]),
        Guest(id=3, name="Conf C", conflicts=[1, 2]),
        Guest(id=4, name="Normal"),
    ]
    tables = [
        Table(id=1, capacity=2, near_heater=True, accessible=True),
        Table(id=2, capacity=2, near_heater=True, accessible=True),
    ]
    prob = SeatingProblem(
        guests=guests,
        tables=tables,
        event_config=EventConfig(allocation_mode="best_possible"),
    )
    sol = solve_cpsat(prob)
    # Only 2 tables with a 3-clique -> 2 conflicting seated at different tables + Conf remaining unallocated cleanly
    assert sol.feasible is True
    assert sol.allocation_status == "partial"
    assert sol.hard_violations == []
    seated_clique = [gid for gid in (1, 2, 3) if gid in sol.assignments]
    assert len(seated_clique) == 2
    assert sol.assignments[seated_clique[0]] != sol.assignments[seated_clique[1]]
    assert len(sol.assignments) == 3

    # Adding 3rd table accommodates everyone completely
    prob.tables.append(Table(id=3, capacity=2))
    sol_ok = solve_cpsat(prob)
    assert sol_ok.status == "OPTIMAL"
    assert sol_ok.allocation_status == "complete"
    assert len(sol_ok.assignments) == 4


def test_2000_guest_partial_allocation_and_timeout_handling() -> None:
    """2,000-guest wedding with resource deficit produces fast, valid partial seating under EC2 budget."""
    base = generate_wedding_scenario(
        num_guests=2000,
        num_tables=200,
        table_capacity=10,
        seed=2000,
        name="2000 Guest Partial Scale Test",
    )
    # Create intentional capacity & accessible shortage (remove 15 tables, mark extra wheelchair guests)
    base.tables = base.tables[:185]
    for idx in range(0, 10):
        base.guests[idx].wheelchair = True
    base.event_config.allocation_mode = "best_possible"

    t0 = time.perf_counter()
    sol = solve_cpsat(base, time_limit_seconds=8.0, num_workers=2)
    elapsed_s = time.perf_counter() - t0

    assert elapsed_s < 8.5
    assert sol.feasible is True
    assert sol.status in ("OPTIMAL", "FEASIBLE")
    assert sol.allocation_status == "partial"
    assert sol.hard_violations == []
    assert len(sol.assignments) > 1700
    assert sol.resource_summary["unallocated_guests_count"] > 0

    val = validate_hard_constraints(base, sol.assignments, include_phase2=True, allow_partial=True)
    assert val["all_passed"] is True

    # Explicit timeout / UNKNOWN test using tiny budget on tight graph problem
    tight = SeatingProblem(
        guests=[Guest(id=i, name=f"G{i}", family_id=f"F{i % 5}") for i in range(1, 25)],
        tables=[Table(id=t, capacity=6) for t in range(1, 5)],
        event_config=EventConfig(allocation_mode="best_possible"),
    )
    timed = solve_cpsat(tight, time_limit_seconds=0.05, num_workers=1)
    assert timed.status in ("OPTIMAL", "FEASIBLE", "UNKNOWN")
    assert timed.status != "INFEASIBLE"


def test_dynamic_reallocation_with_resource_shortage() -> None:
    """Dynamic reallocation preserves seated guests & safely flags overflow in best_possible mode."""
    prob = SeatingProblem(
        guests=[
            Guest(id=1, name="Host 1"),
            Guest(id=2, name="Guest 2"),
            Guest(id=3, name="Guest 3"),
            Guest(id=4, name="Guest 4"),
        ],
        tables=[
            Table(id=1, capacity=2, accessible=True, wheelchair_spots=1),
            Table(id=2, capacity=2, accessible=False, wheelchair_spots=0),
        ],
        event_config=EventConfig(allocation_mode="best_possible"),
    )
    svc = ReallocationService()
    session, init = svc.create_session(prob, mode="lexicographic")
    assert init["cpsat"]["allocated_count"] == 4
    lock_res = svc.apply_event(
        session.session_id,
        ReallocationEvent(event_type="set_guest_lock", payload={"guest_id": 1, "locked": True}),
    )
    assert lock_res.committed is True
    host_locked_table = session.assignments[1]

    # Urgent wheelchair guest arrives -> safely accommodates within 1 wheelchair bay while keeping locked host put
    res1 = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_type="add_guests",
            payload={"guests": [{"id": 91, "name": "WC Urgent", "wheelchair": True}]},
        ),
        mode="lexicographic",
    )
    assert res1.committed is True
    assert res1.cpsat["hard_violation_count"] == 0
    assert res1.after_assignments[1] == host_locked_table


# ---------------------------------------------------------------------------
# TASK 2: Forgot Password & Reset Password Production Flow
# ---------------------------------------------------------------------------


def test_production_forgot_reset_password_full_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog) -> None:
    """Covers SMTP dispatch, trusted PUBLIC_APP_URL, hashed tokens, expiry, replay, failure & login."""
    db_file = tmp_path / "reset_prod.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-production-jwt-secret-key-at-least-32-chars!!")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("OTP_PROVIDER", "email")
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("EMAIL_FROM", "support@shunya.test")
    monkeypatch.setenv("PUBLIC_APP_URL", "https://13.204.53.154")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "smtp-user")
    monkeypatch.setenv("SMTP_PASSWORD", "super-secret-smtp-password")

    alembic_cfg = AlembicConfig(str(REPO_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    alembic_cfg.attributes["database_url"] = db_url
    command.upgrade(alembic_cfg, "head")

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

    with session_factory() as db:
        _, owner = register_organisation(
            db,
            name="Jaipur Events",
            org_code="JPEV",
            owner_name="Kavya",
            email="kavya@jpev.test",
            password="InitialPassword123",
        )
        # Create active session that MUST be invalidated upon password reset
        _, _, _, active_sess = create_auth_session(db, user=owner)
        sess_id = active_sess.id

    sent_messages = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=10):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self):
            pass

        def login(self, user, pwd):
            assert user == "smtp-user"
            assert pwd == "super-secret-smtp-password"

        def send_message(self, msg):
            sent_messages.append(msg)

    # 1. Unknown email returns generic 200 without sending email or creating tokens
    unk_res = client.post("/api/v1/auth/password-reset/request", json={"email": "nobody@unknown.test"})
    assert unk_res.status_code == 200
    assert sent_messages == []

    # 2. SMTP failure returns sanitized 503 WITHOUT leaking token or SMTP password
    with patch("backend.services.recovery_service.smtplib.SMTP", side_effect=OSError("smtp-user / super-secret-smtp-password down")):
        caplog.clear()
        with caplog.at_level(logging.ERROR):
            fail_res = client.post("/api/v1/auth/password-reset/request", json={"email": "kavya@jpev.test"})
        assert fail_res.status_code == 503
        assert "super-secret-smtp-password" not in fail_res.text
        assert "token=" not in fail_res.text
        assert "super-secret-smtp-password" not in caplog.text

    # 3. Successful SMTP reset request sends single-use token & stores only hash
    with patch("backend.services.recovery_service.smtplib.SMTP", FakeSMTP):
        ok_res = client.post(
            "/api/v1/auth/password-reset/request",
            headers={"Host": "evil-attacker.com"},
            json={"email": "kavya@jpev.test"},
        )
    assert ok_res.status_code == 200
    assert "token" not in ok_res.json()
    assert len(sent_messages) == 1
    body_text = sent_messages[0].get_body(preferencelist=("plain",)).get_content()
    assert "single-use reset token" in body_text
    assert "evil-attacker.com" not in body_text
    lines = [ln.strip() for ln in body_text.splitlines() if ln.strip()]
    token_hdr_idx = next(i for i, ln in enumerate(lines) if "single-use reset token" in ln)
    raw_token = lines[token_hdr_idx + 1]

    with session_factory() as db:
        tok_rows = db.scalars(select(PasswordResetToken)).all()
        # First failed dispatch was revoked; active token stored ONLY as hash
        assert all(r.token_hash != raw_token for r in tok_rows)
        active_tok = [r for r in tok_rows if r.used_at is None and r.revoked_at is None]
        assert len(active_tok) == 1

    # 4. Invalid token fails cleanly
    assert client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": "invalid-garbage-token", "new_password": "NewStrongPassword123"},
    ).status_code == 400

    # 5. Successful confirm resets password, invalidates old sessions, and blocks replay
    confirm_res = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "NewStrongPassword123"},
    )
    assert confirm_res.status_code == 200

    replay_res = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "AnotherPassword123"},
    )
    assert replay_res.status_code == 400

    with session_factory() as db:
        db_sess = db.get(AuthSession, sess_id)
        assert db_sess is not None and db_sess.revoked_at is not None

    # 6. Login fails with old password, succeeds with new password
    assert client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "kavya@jpev.test", "password": "InitialPassword123"},
    ).status_code in (400, 401)
    assert client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "kavya@jpev.test", "password": "NewStrongPassword123"},
    ).status_code == 200

    # 7. Expired token test
    with patch("backend.services.recovery_service.smtplib.SMTP", FakeSMTP):
        client.post("/api/v1/auth/password-reset/request", json={"email": "kavya@jpev.test"})
    body_2 = sent_messages[1].get_body(preferencelist=("plain",)).get_content()
    lines_2 = [ln.strip() for ln in body_2.splitlines() if ln.strip()]
    raw_token_2 = lines_2[next(i for i, ln in enumerate(lines_2) if "single-use reset token" in ln) + 1]
    with session_factory() as db:
        latest_tok = db.scalars(
            select(PasswordResetToken).where(PasswordResetToken.revoked_at.is_(None), PasswordResetToken.used_at.is_(None))
        ).first()
        assert latest_tok is not None
        latest_tok.expires_at = utc_now() - timedelta(minutes=5)
        db.commit()

    exp_res = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token_2, "new_password": "ExpiredTryPassword123"},
    )
    assert exp_res.status_code == 400

    engine.dispose()


# ---------------------------------------------------------------------------
# TASK 3: New User Empty Workspace & Multi-Tenant Cache/Data Isolation
# ---------------------------------------------------------------------------


def test_new_user_starts_empty_and_tenant_isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """New orgs & couples start with zero sample guests/tables/seating and cannot access others."""
    client = TestClient(app)
    uniq = uuid.uuid4().hex[:6]

    # Register two completely separate organisations
    org_a = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": f"Fresh Org A {uniq}",
            "owner_name": "Owner A",
            "email": f"ownera_{uniq}@shunya.test",
            "password": "Password1234",
            "city": "Jaipur",
        },
    )
    assert org_a.status_code == 201, org_a.text
    tok_a = org_a.json()["access_token"]
    hdr_a = {"Authorization": f"Bearer {tok_a}"}

    org_b = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": f"Fresh Org B {uniq}",
            "owner_name": "Owner B",
            "email": f"ownerb_{uniq}@shunya.test",
            "password": "Password1234",
            "city": "Udaipur",
        },
    )
    assert org_b.status_code == 201, org_b.text
    tok_b = org_b.json()["access_token"]
    hdr_b = {"Authorization": f"Bearer {tok_b}"}

    # Org A starts with ZERO weddings
    assert client.get("/api/v1/org/dashboard", headers=hdr_a).json()["weddings"] == []

    # Org A creates a fresh empty wedding -> NO 24 sample guests/tables created!
    w_res = client.post(
        "/api/v1/org/weddings",
        headers=hdr_a,
        json={"title": "Empty Test Wedding", "couple_names": "X & Y", "start_date": "2027-01-10", "end_date": "2027-01-11"},
    )
    assert w_res.status_code == 201
    wid_a = w_res.json()["wedding"]["id"]

    seating_a = client.get(f"/api/v1/org/weddings/{wid_a}/seating", headers=hdr_a)
    assert seating_a.status_code == 200
    assert seating_a.json()["problem"]["guests"] == []
    assert seating_a.json()["problem"]["tables"] == []
    assert seating_a.json()["assignments"] == {}

    # Org B is strictly blocked (403) from Org A's wedding
    assert client.get(f"/api/v1/org/weddings/{wid_a}/seating", headers=hdr_b).status_code == 403

    # Register fresh standalone couple -> empty seating/guests until user adds them
    cpl = client.post(
        "/api/v1/auth/couple/register",
        json={
            "role": "bride",
            "full_name": "Fresh Bride",
            "email": f"fresh_bride_{uniq}@shunya.test",
            "password": "Password1234",
        },
    )
    assert cpl.status_code == 201, cpl.text
    cpl_wid = cpl.json()["wedding_id"]
    cpl_hdr = {"Authorization": f"Bearer {cpl.json()['access_token']}"}
    cpl_seating = client.get(f"/api/v1/org/weddings/{cpl_wid}/seating", headers=cpl_hdr)
    assert cpl_seating.status_code == 200
    assert cpl_seating.json()["problem"]["guests"] == []
    assert cpl_seating.json()["problem"]["tables"] == []

    # Solver result cache keys are tenant-scoped across orgs/users
    sample_prob = SeatingProblem(
        guests=[Guest(id=1, name="A")],
        tables=[Table(id=1, capacity=2)],
    ).to_dict()
    key_a = result_cache.build_key("compare", sample_prob, {"tenant_org_id": org_a.json()["user"]["organisation"]["id"], "tenant_user_id": org_a.json()["user"]["id"]})
    key_b = result_cache.build_key("compare", sample_prob, {"tenant_org_id": org_b.json()["user"]["organisation"]["id"], "tenant_user_id": org_b.json()["user"]["id"]})
    assert key_a != key_b

    # Existing legitimate wedding records remain preserved (seeded dev org remains accessible)
    seeded = client.post("/api/v1/auth/organisation/login", json={"email": "org@shunya.test", "password": "12345"})
    assert seeded.status_code == 200
    seeded_weddings = client.get("/api/v1/org/dashboard", headers={"Authorization": f"Bearer {seeded.json()['access_token']}"}).json()["weddings"]
    assert len(seeded_weddings) >= 1
