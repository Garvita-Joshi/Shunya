"""Deterministic Phase 2 automated tests: dynamic reallocation, minimum movement, rollback, idempotency."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.app import app
from shaadi_solver import (
    Guest,
    PHASE2_DEFAULT_WEIGHTS,
    ReallocationEvent,
    ReallocationService,
    SeatingProblem,
    SolverWeights,
    Table,
    solve_cpsat,
    solve_greedy,
    validate_hard_constraints,
)

client = TestClient(app)


def _auth_headers() -> dict[str, str]:
    tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "org@shunya.test", "password": "12345"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _base_two_table_problem() -> SeatingProblem:
    """8 guests seated across 2 tables of capacity 5 (2 free buffer seats)."""
    return SeatingProblem(
        name="Base 8 guests, 2x5 tables",
        weights=SolverWeights(family_split=100, elderly_no_heater=50, guest_movement=200),
        guests=[
            Guest(id=1, name="G1", family_id="F1", elderly=True),
            Guest(id=2, name="G2", family_id="F1"),
            Guest(id=3, name="G3", family_id="F1"),
            Guest(id=4, name="G4", family_id="F1"),
            Guest(id=5, name="G5", family_id="F2"),
            Guest(id=6, name="G6", family_id="F2"),
            Guest(id=7, name="G7", family_id="F2"),
            Guest(id=8, name="G8", family_id="F2"),
        ],
        tables=[
            Table(id=1, capacity=5, near_heater=True, accessible=True),
            Table(id=2, capacity=5, near_heater=False, accessible=False),
        ],
    )


# 1. New guest accommodated without moving existing guests
def test_p2_new_guest_accommodated_with_zero_movement():
    svc = ReallocationService()
    session, _ = svc.create_session(_base_two_table_problem())

    res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-new-zero-move",
            event_type="add_guests",
            payload={"guests": [{"id": 9, "name": "New Arrival", "family_id": "F1"}]},
        ),
        mode="lexicographic",
    )

    assert res.committed is True
    assert res.rolled_back is False
    assert res.relocated_guest_ids == []
    assert len(res.retained_guest_ids) == 8
    assert res.cpsat["breakdown"]["guests_moved"] == 0
    assert res.cpsat["breakdown"]["guests_retained"] == 8
    assert res.cpsat["proven_minimum_movement"] is True
    assert res.cpsat["validation"]["all_passed"] is True


# 2. New guest requiring movement (minimal movement = 1)
def test_p2_new_guest_requiring_minimal_movement():
    # Table 1 (cap 2, accessible) is full with non-wheelchair G1, G2.
    # Table 2 (cap 2, not accessible) has G3 (1 free seat).
    # New guest G4 conflicts with G3 -> G4 MUST sit at Table 1, requiring moving exactly 1 of {G1, G2} to Table 2!
    problem = SeatingProblem(
        weights=PHASE2_DEFAULT_WEIGHTS,
        guests=[
            Guest(id=1, name="G1", previous_table=1),
            Guest(id=2, name="G2", previous_table=1),
            Guest(id=3, name="G3", previous_table=2),
        ],
        tables=[
            Table(id=1, capacity=2, accessible=True, near_heater=True),
            Table(id=2, capacity=2, accessible=False, near_heater=False),
        ],
    )
    svc = ReallocationService()
    session, _ = svc.create_session(problem)
    # Ensure initial state matches Table 1 = {1,2}, Table 2 = {3}
    session.assignments = {1: 1, 2: 1, 3: 2}

    res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-conflict-arrival",
            event_type="add_guests",
            payload={"guests": [{"id": 4, "name": "Conflicting New", "conflicts": [3]}]},
        ),
        mode="lexicographic",
    )

    assert res.committed is True
    assert res.after_assignments[4] == 1
    assert res.after_assignments[3] == 2
    assert len(res.relocated_guest_ids) == 1
    assert len(res.retained_guest_ids) == 2
    assert res.cpsat["proven_minimum_movement"] is True
    assert res.cpsat["validation"]["all_passed"] is True


# 3. Wheelchair guest arriving unexpectedly
def test_p2_wheelchair_guest_arriving_unexpectedly():
    # Table 1 (accessible, cap 2) is full with non-wheelchair G1, G2.
    # Table 2 (not accessible, cap 2) has 1 free seat (G3 seated).
    # Unexpected wheelchair guest G4 arrives -> must take Table 1, displacing exactly 1 guest to Table 2.
    problem = SeatingProblem(
        weights=PHASE2_DEFAULT_WEIGHTS,
        guests=[
            Guest(id=1, name="G1", previous_table=1),
            Guest(id=2, name="G2", previous_table=1),
            Guest(id=3, name="G3", previous_table=2),
        ],
        tables=[
            Table(id=1, capacity=2, accessible=True),
            Table(id=2, capacity=2, accessible=False),
        ],
    )
    svc = ReallocationService()
    session, _ = svc.create_session(problem)
    session.assignments = {1: 1, 2: 1, 3: 2}

    res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-wc-arrival",
            event_type="add_guests",
            payload={"guests": [{"id": 4, "name": "Wheelchair Guest", "wheelchair": True}]},
        ),
        mode="lexicographic",
    )

    assert res.committed is True
    assert res.after_assignments[4] == 1  # Accessible table
    assert len(res.relocated_guest_ids) == 1
    assert res.cpsat["proven_minimum_movement"] is True
    assert res.cpsat["validation"]["all_passed"] is True


# 4. Guest cancellation (excluded from allocation, not counted as moved)
def test_p2_guest_cancellation_excluded_and_not_counted_as_moved():
    svc = ReallocationService()
    session, _ = svc.create_session(_base_two_table_problem())

    res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-cancel-2",
            event_type="cancel_guest",
            payload={"guest_id": 2},
        ),
        mode="lexicographic",
    )

    assert res.committed is True
    assert 2 not in res.after_assignments
    assert res.cpsat["allocated_count"] == 7
    assert res.cpsat["breakdown"]["guests_moved"] == 0
    assert res.cpsat["breakdown"]["guests_retained"] == 7
    assert res.cpsat["validation"]["all_passed"] is True
    cancelled_check = next(
        c for c in res.cpsat["validation"]["checks"] if c["id"] == "cancelled_excluded"
    )
    assert cancelled_check["passed"] is True


# 5. Locked guest remaining at the same table
def test_p2_locked_guest_remains_at_same_table():
    problem = SeatingProblem(
        weights=PHASE2_DEFAULT_WEIGHTS,
        guests=[
            Guest(id=1, name="G1", previous_table=1),
            Guest(id=2, name="G2", previous_table=1),
            Guest(id=3, name="G3", previous_table=2),
        ],
        tables=[
            Table(id=1, capacity=2, accessible=True),
            Table(id=2, capacity=2, accessible=False),
        ],
    )
    svc = ReallocationService()
    session, _ = svc.create_session(problem)
    session.assignments = {1: 1, 2: 1, 3: 2}

    # Lock G1 to Table 1
    lock_res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-lock-1",
            event_type="set_guest_lock",
            payload={"guest_id": 1, "locked": True},
        ),
    )
    assert lock_res.committed is True

    # Now wheelchair guest arrives -> Table 1 is full, G1 is LOCKED, so G2 MUST be the one who moves!
    wc_res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-wc-with-lock",
            event_type="add_guests",
            payload={"guests": [{"id": 4, "name": "Wheelchair G4", "wheelchair": True}]},
        ),
    )

    assert wc_res.committed is True
    assert wc_res.after_assignments[1] == 1  # Locked G1 stayed
    assert wc_res.after_assignments[4] == 1  # Wheelchair got accessible Table 1
    assert wc_res.after_assignments[2] == 2  # Unlocked G2 moved
    assert wc_res.relocated_guest_ids == [2]


# 6. Locked guest assigned to an unavailable table -> INFEASIBLE + rollback
def test_p2_locked_guest_on_unavailable_table_infeasible_and_rolls_back():
    svc = ReallocationService()
    session, _ = svc.create_session(_base_two_table_problem())
    g1_table = session.assignments[1]

    svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-lock-g1",
            event_type="set_guest_lock",
            payload={"guest_id": 1, "locked": True},
        ),
    )
    saved_before = dict(session.assignments)

    # Mark G1's table unavailable while G1 is locked to it
    fail_res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-disable-locked-table",
            event_type="set_table_availability",
            payload={"table_id": g1_table, "available": False},
        ),
    )

    assert fail_res.committed is False
    assert fail_res.rolled_back is True
    assert fail_res.preserved_plan_valid_for_requested_change is False
    assert fail_res.cpsat["status"] == "INFEASIBLE"
    assert fail_res.cpsat["proves_infeasibility"] is True
    assert session.assignments == saved_before
    assert len(fail_res.unresolved_events) == 1


# 7. Table removal and reallocation of only affected guests
def test_p2_table_removal_reallocates_only_affected_guests():
    problem = SeatingProblem(
        weights=PHASE2_DEFAULT_WEIGHTS,
        guests=[
            Guest(id=1, name="T1-A"),
            Guest(id=2, name="T1-B"),
            Guest(id=3, name="T2-A"),
            Guest(id=4, name="T2-B"),
            Guest(id=5, name="T3-A"),
            Guest(id=6, name="T3-B"),
        ],
        tables=[
            Table(id=1, capacity=4, available=True),
            Table(id=2, capacity=4, available=True),
            Table(id=3, capacity=4, available=True),
        ],
    )
    svc = ReallocationService()
    session, _ = svc.create_session(problem)
    session.assignments = {1: 1, 2: 1, 3: 2, 4: 2, 5: 3, 6: 3}

    res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-remove-t3",
            event_type="set_table_availability",
            payload={"table_id": 3, "available": False},
        ),
        mode="lexicographic",
    )

    assert res.committed is True
    assert sorted(res.relocated_guest_ids) == [5, 6]
    assert sorted(res.retained_guest_ids) == [1, 2, 3, 4]
    assert res.after_assignments[5] in (1, 2)
    assert res.after_assignments[6] in (1, 2)
    assert res.cpsat["proven_minimum_movement"] is True
    assert res.cpsat["validation"]["all_passed"] is True


# 8. Insufficient capacity on arrival -> INFEASIBLE + rollback
def test_p2_insufficient_capacity_rolls_back():
    svc = ReallocationService()
    prob = _base_two_table_problem()
    prob.event_config.allocation_mode = "strict"
    session, _ = svc.create_session(prob)
    saved = dict(session.assignments)

    # Only 2 free seats exist (8/10), try adding 3 guests
    res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-overflow-3",
            event_type="add_guests",
            payload={"count": 3, "seed": 99},
        ),
    )

    assert res.committed is False
    assert res.rolled_back is True
    assert res.preserved_plan_valid_for_requested_change is False
    assert res.cpsat["status"] == "INFEASIBLE"
    assert session.assignments == saved
    assert len(session.problem.guests) == 8  # Candidate changes rolled back


# 9. Conflicting guests enforced across dynamic arrival
def test_p2_conflicting_guests_separated():
    svc = ReallocationService()
    session, _ = svc.create_session(_base_two_table_problem())
    g1_table = session.assignments[1]

    res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-rival-of-1",
            event_type="add_guests",
            payload={"guests": [{"id": 99, "name": "Rival of G1", "conflicts": [1]}]},
        ),
    )

    assert res.committed is True
    assert res.after_assignments[99] != res.after_assignments[1]
    assert res.after_assignments[1] == g1_table
    assert res.cpsat["validation"]["all_passed"] is True


# 10. Duplicate arrival event (idempotency) + duplicate guest ID rejection
def test_p2_duplicate_arrival_event_idempotency_and_duplicate_id_guard():
    svc = ReallocationService()
    session, _ = svc.create_session(_base_two_table_problem())

    evt = ReallocationEvent(
        event_id="evt-idempotent-1",
        event_type="add_guests",
        payload={"guests": [{"id": 50, "name": "Late Cousin"}]},
    )
    first = svc.apply_event(session.session_id, evt)
    second = svc.apply_event(session.session_id, evt)

    assert first.committed is True
    assert first.idempotent_replay is False
    assert second.committed is True
    assert second.idempotent_replay is True
    assert len(session.problem.guests) == 9  # Not added twice!

    # Distinct event_id trying to reuse Guest ID 50 must be rejected cleanly
    dup_id_res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-dup-guest-id",
            event_type="add_guests",
            payload={"guests": [{"id": 50, "name": "Duplicate ID Guest"}]},
        ),
    )
    assert dup_id_res.committed is False
    assert dup_id_res.rolled_back is True
    assert dup_id_res.diagnostics[0].code == "DUPLICATE_GUEST_ID"
    assert len(session.problem.guests) == 9


# 11. Failed reallocation preserves previous plan and clearly flags unresolved event
def test_p2_failed_reallocation_preserves_plan_and_tracks_unresolved():
    svc = ReallocationService()
    prob = _base_two_table_problem()
    prob.event_config.allocation_mode = "strict"
    session, _ = svc.create_session(prob)
    before = dict(session.assignments)

    # Adding 20 guests to a 10-seat venue fails
    fail = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="evt-impossible-20",
            event_type="add_guests",
            payload={"count": 20, "seed": 7},
        ),
    )

    assert fail.committed is False
    assert fail.rolled_back is True
    assert fail.preserved_plan_valid_for_requested_change is False
    assert fail.after_assignments == before
    assert session.assignments == before
    assert any(u["event_id"] == "evt-impossible-20" for u in fail.unresolved_events)


# 12. Weighted vs Lexicographic minimum movement optimality on known small case
def test_p2_weighted_vs_lexicographic_minimum_movement_optimality():
    # Setup: 2 tables of cap 3.
    # Previously seated:
    #   Table 1: F1a (id=1), F2a (id=3)
    #   Table 2: F1b (id=2), F2b (id=4)
    # Both families F1 and F2 are currently split across T1 and T2 (2 splits).
    # Notice:
    # - Moving 0 guests keeps T1={1,3}, T2={2,4} (0 moves, 2 splits).
    # - Swapping id=2 and id=3 moves 2 guests to fix BOTH splits (2 moves, 0 splits).
    # With weights: family_split=150, guest_movement=100:
    #   - 0 moves => penalty = 2 * 150 = 300
    #   - 2 moves => penalty = 2 * 100 = 200 -> WEIGHTED mode chooses to move 2 guests!
    #   - LEXICOGRAPHIC mode strictly minimises movement FIRST -> proves 0 moves OPTIMAL!
    problem = SeatingProblem(
        weights=SolverWeights(family_split=150, elderly_no_heater=50, guest_movement=100),
        guests=[
            Guest(id=1, name="F1a", family_id="F1", previous_table=1),
            Guest(id=2, name="F1b", family_id="F1", previous_table=2),
            Guest(id=3, name="F2a", family_id="F2", previous_table=1),
            Guest(id=4, name="F2b", family_id="F2", previous_table=2),
        ],
        tables=[
            Table(id=1, capacity=3, near_heater=True, accessible=True),
            Table(id=2, capacity=3, near_heater=True, accessible=True),
        ],
    )

    weighted = solve_cpsat(problem, mode="weighted")
    lexico = solve_cpsat(problem, mode="lexicographic")

    assert weighted.status == "OPTIMAL"
    assert weighted.breakdown.guests_moved == 2
    assert weighted.breakdown.family_splits == 0
    assert weighted.breakdown.total_penalty == 200

    assert lexico.status == "OPTIMAL"
    assert lexico.movement_stage_status == "OPTIMAL"
    assert lexico.proven_minimum_movement is True
    assert lexico.breakdown.guests_moved == 0
    assert lexico.breakdown.guests_retained == 4
    assert lexico.optimality_gap == 0.0


# 13. Independent validator detects cancelled guest violation explicitly
def test_p2_independent_validator_flags_cancelled_and_unavailable_and_locked():
    problem = SeatingProblem(
        guests=[
            Guest(id=1, name="Locked", previous_table=1, locked=True),
            Guest(id=2, name="Cancelled", cancelled=True),
        ],
        tables=[
            Table(id=1, capacity=2, available=True),
            Table(id=2, capacity=2, available=False),
        ],
    )
    # Deliberately invalid assignment: Locked moved to unavailable Table 2 + Cancelled assigned!
    bad_assignments = {1: 2, 2: 1}
    report = validate_hard_constraints(problem, bad_assignments, include_phase2=True)
    assert report["all_passed"] is False
    checks = {c["id"]: c["passed"] for c in report["checks"]}
    assert checks["locked_seating"] is False
    assert checks["table_availability"] is False
    assert checks["cancelled_excluded"] is False


# 14. FastAPI Phase 2 endpoints end-to-end lifecycle test
def test_p2_api_lifecycle_init_events_add_table_reset():
    headers = _auth_headers()
    sc_res = client.get("/api/phase2/scenarios")
    assert sc_res.status_code == 200
    ids = [s["id"] for s in sc_res.json()["scenarios"]]
    assert "p2_small_20" in ids
    assert "p2_grand_400" in ids

    init = client.post(
        "/api/phase2/session/init",
        headers=headers,
        json={"scenario_id": "p2_small_20", "mode": "lexicographic"},
    )
    assert init.status_code == 200
    body = init.json()
    sid = body["session_id"]
    assert body["cpsat"]["validation"]["all_passed"] is True

    # Add 1 unexpected guest
    e1 = client.post(
        f"/api/phase2/session/{sid}/event",
        headers=headers,
        json={
            "event_id": "api-evt-1",
            "event_type": "add_guests",
            "payload": {"count": 1, "seed": 123},
            "mode": "lexicographic",
        },
    )
    assert e1.status_code == 200
    assert e1.json()["committed"] is True
    assert e1.json()["cpsat"]["allocated_count"] == 21

    # Add a new table
    e2 = client.post(
        f"/api/phase2/session/{sid}/event",
        headers=headers,
        json={
            "event_id": "api-evt-table",
            "event_type": "add_table",
            "payload": {"capacity": 8, "near_heater": True, "accessible": True},
        },
    )
    assert e2.status_code == 200
    assert e2.json()["committed"] is True
    assert len(e2.json()["problem"]["tables"]) == 4

    # Reset back to initial 20 guests, 3 tables
    rst = client.post(
        f"/api/phase2/session/{sid}/reset",
        headers=headers,
        json={"mode": "lexicographic"},
    )
    assert rst.status_code == 200
    assert len(rst.json()["problem"]["guests"]) == 20
    assert len(rst.json()["problem"]["tables"]) == 3
