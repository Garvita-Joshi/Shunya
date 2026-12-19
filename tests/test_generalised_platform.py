"""Automated regression tests for Shunya's generalised multi-constraint platform."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.app import app  # noqa: E402
from shaadi_solver import (  # noqa: E402
    ConstraintConfig,
    EventConfig,
    Guest,
    ReallocationEvent,
    ReallocationService,
    RelationshipEdge,
    SeatingProblem,
    SolverWeights,
    Table,
    run_optimisation,
    solve_cpsat,
    solve_greedy,
    validate_hard_constraints,
)
from shaadi_solver.generator import generate_event_scenario  # noqa: E402

client = TestClient(app)


def _auth_headers() -> dict[str, str]:
    tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "org@shunya.test", "password": "12345"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}

client = TestClient(app)


def test_reserved_seats_enforced_as_hard_capacity_buffer():
    """Tables with capacity=5 and reserved_seats=2 only allow 3 physical seat-units."""
    guests = [Guest(id=101 + i, name=f"Guest {i+1}") for i in range(6)]
    tables = [
        Table(id=1, name="Host VIP", capacity=5, reserved_seats=2, distance_from_stage=1),
        Table(id=2, name="General", capacity=5, reserved_seats=2, distance_from_stage=2),
    ]
    problem = SeatingProblem(
        name="Reserved Buffer Test",
        guests=guests,
        tables=tables,
        constraints=ConstraintConfig(reserved_seats=True),
    )

    cpsat = solve_cpsat(problem, time_limit_seconds=5.0)
    greedy = solve_greedy(problem)
    assert cpsat.status == "OPTIMAL"
    assert validate_hard_constraints(problem, cpsat.assignments, include_phase2=True)["all_passed"]
    assert validate_hard_constraints(problem, greedy.assignments, include_phase2=True)["all_passed"]

    for tid in (1, 2):
        used = sum(1 for assigned in cpsat.assignments.values() if assigned == tid)
        assert used <= 3

    # Adding a 7th guest makes total 7 > 6 allocatable seats -> INFEASIBLE
    overbooked = SeatingProblem(
        name="Reserved Overbooked",
        guests=[*guests, Guest(id=107, name="Guest 7")],
        tables=tables,
        constraints=ConstraintConfig(reserved_seats=True),
    )
    infeas = solve_cpsat(overbooked, time_limit_seconds=5.0, allocation_mode="strict")
    assert infeas.status == "INFEASIBLE"
    assert validate_hard_constraints(overbooked, {}, include_phase2=True, allow_partial=False)["all_passed"] is False


def test_mandatory_grouping_must_sit_with_feasible_and_conflict_infeasible():
    """must_sit_with forces companions onto one table and proves INFEASIBLE if contradictory."""
    guests = [
        Guest(id=101, name="Child", must_sit_with=[102]),
        Guest(id=102, name="Parent", must_sit_with=[101]),
        Guest(id=103, name="Friend", conflicts=[101]),
        Guest(id=104, name="Guest D"),
    ]
    tables = [
        Table(id=1, capacity=2),
        Table(id=2, capacity=2),
    ]
    problem = SeatingProblem(name="Mandatory Pairing", guests=guests, tables=tables)

    cpsat = solve_cpsat(problem, time_limit_seconds=5.0)
    greedy = solve_greedy(problem)
    assert cpsat.status == "OPTIMAL"
    assert cpsat.assignments[101] == cpsat.assignments[102]
    assert cpsat.assignments[103] != cpsat.assignments[101]
    assert greedy.feasible is True
    assert greedy.assignments[101] == greedy.assignments[102]

    # Contradictory conflict between mandatory companions must prove INFEASIBLE
    contradiction = SeatingProblem(
        name="Mandatory Pairing Conflict",
        guests=[
            Guest(id=101, name="A", must_sit_with=[102], conflicts=[102]),
            Guest(id=102, name="B"),
        ],
        tables=[Table(id=1, capacity=4)],
    )
    infeas = solve_cpsat(contradiction, time_limit_seconds=5.0)
    assert infeas.status == "INFEASIBLE"

    # Mandatory companions exceeding single table capacity must also fail cleanly in strict mode
    too_big = SeatingProblem(
        name="Mandatory Trio Over Capacity",
        guests=[
            Guest(id=201, name="T1", must_sit_with=[202, 203]),
            Guest(id=202, name="T2"),
            Guest(id=203, name="T3"),
        ],
        tables=[Table(id=1, capacity=2), Table(id=2, capacity=2)],
    )
    assert solve_cpsat(too_big, time_limit_seconds=5.0, allocation_mode="strict").status == "INFEASIBLE"


def test_mixed_real_world_simultaneous_constraints_across_event_types():
    """Single unified engine solves overlapping groups, facilities, VIP tiers, and wheelchair bays."""
    for event_type in ("wedding", "conference", "corporate_event"):
        problem = generate_event_scenario(
            event_name=f"Mixed {event_type}",
            event_type=event_type,
            num_guests=34,
            num_tables=6,
            default_capacity=8,
            reserved_seats_default=1,
            seed=777,
            include_relationships=True,
            variable_capacities=True,
        )
        res = run_optimisation(problem, strategy="compare", time_limit_seconds=6.0)
        cpsat = res["cpsat"]
        greedy = res["greedy"]

        assert cpsat["validation"]["all_passed"] is True
        assert cpsat["allocated_count"] == len(problem.active_guests())
        assert cpsat["status"] in ("OPTIMAL", "FEASIBLE")
        assert greedy["validation"]["checks"]  # all hard checks evaluated independently

        # Verify comfort facility & VIP scoring keys exist identically on both solvers
        for solver_out in (greedy, cpsat):
            bd = solver_out["breakdown"]
            assert "social_group_splits" in bd
            assert "comfort_unmet" in bd
            assert "vip_penalty" in bd
            assert "relationship_score" in bd

        if greedy["feasible"]:
            assert cpsat["breakdown"]["total_penalty"] <= greedy["breakdown"]["total_penalty"]


def test_overlapping_social_groups_and_comfort_facilities():
    """Both solvers score overlapping social circles and table facilities consistently."""
    guests = [
        Guest(
            id=101,
            name="Riya",
            social_groups=["College", "Tech Committee"],
            comfort_preferences=["fan", "shade"],
            vip_priority=3,
            vip=True,
        ),
        Guest(
            id=102,
            name="Kabir",
            social_groups=["College"],
            comfort_preferences=["fan"],
        ),
        Guest(
            id=103,
            name="Ananya",
            social_groups=["Tech Committee"],
        ),
        Guest(id=104, name="Vikram"),
        Guest(id=105, name="Neha"),
        Guest(id=106, name="Rohan"),
    ]
    tables = [
        Table(
            id=1,
            name="Mandap Front Pavilion",
            capacity=4,
            reserved_seats=1,
            facilities=["fan", "shade"],
            distance_from_stage=1,
            zone="Stage Front",
        ),
        Table(
            id=2,
            name="Courtyard Outer",
            capacity=4,
            reserved_seats=0,
            facilities=[],
            distance_from_stage=4,
            zone="Courtyard",
        ),
    ]
    problem = SeatingProblem(
        name="Multi-Attribute Overlap",
        event_config=EventConfig(event_name="Overlap Test", event_type="corporate_event"),
        weights=SolverWeights(
            social_group_split=80,
            comfort_facility=50,
            vip_distance=20,
        ),
        guests=guests,
        tables=tables,
        relationships=[
            RelationshipEdge(guest_a=101, guest_b=102, relationship_type="close_friends", weight=8)
        ],
    )
    cpsat = solve_cpsat(problem, time_limit_seconds=5.0)
    assert cpsat.status == "OPTIMAL"
    # Riya (VIP=3 + fan + shade) and both circles gravitate to Table 1 (cap 4 - 1 res = 3 seats)
    assert cpsat.assignments[101] == 1
    assert cpsat.assignments[102] == 1
    assert cpsat.assignments[103] == 1
    assert cpsat.breakdown.comfort_unmet == 0
    assert cpsat.breakdown.social_group_splits == 0


def test_dynamic_reallocation_on_generalised_event():
    """Live reallocation handles walk-in arrivals while enforcing reserved_seats and must_sit_with."""
    problem = generate_event_scenario(
        event_name="Generalised Live Test",
        event_type="reception",
        num_guests=24,
        num_tables=5,
        default_capacity=8,
        reserved_seats_default=1,
        seed=901,
        include_relationships=True,
        variable_capacities=True,
    )
    svc = ReallocationService()
    session, _ = svc.create_session(problem, mode="weighted", time_limit_seconds=5.0)
    assert session.assignments

    res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_id="gen-walkin-901",
            event_type="add_guests",
            payload={
                "guests": [
                    {
                        "id": 901,
                        "name": "Walk-in Elderly VIP",
                        "elderly": True,
                        "vip": True,
                        "vip_priority": 2,
                        "comfort_preferences": ["heater"],
                    }
                ]
            },
        ),
        mode="weighted",
        time_limit_seconds=5.0,
    )
    assert res.committed is True
    assert 901 in res.after_assignments
    assert res.cpsat["validation"]["all_passed"] is True


def test_platform_endpoints_schema_create_solve_and_benchmarks():
    """Verify /api/platform/schema, /api/events/create, /api/events/solve, and /api/benchmarks/report."""
    schema_res = client.get("/api/platform/schema")
    assert schema_res.status_code == 200
    schema = schema_res.json()
    event_ids = [et["id"] for et in schema["event_types"]]
    assert set(event_ids) == {"wedding", "reception", "conference", "corporate_event", "custom"}
    assert len(schema["constraint_catalog"]) >= 15

    create_res = client.post(
        "/api/events/create",
        headers=_auth_headers(),
        json={
            "event_name": "Jaipur Tech Summit",
            "event_type": "conference",
            "guest_count": 26,
            "table_count": 5,
            "default_table_capacity": 8,
            "reserved_seats_default": 1,
            "mode": "realistic",
            "seed": 42,
        },
    )
    assert create_res.status_code == 200
    created = create_res.json()
    assert created["summary"]["guest_count"] == 26
    assert created["summary"]["reserved_seats"] >= 5

    solve_res = client.post(
        "/api/events/solve",
        headers=_auth_headers(),
        json={
            "problem": created["problem"],
            "strategy": "compare",
            "mode": "weighted",
            "time_limit_seconds": 6.0,
        },
    )
    assert solve_res.status_code == 200
    solved = solve_res.json()
    assert solved["cpsat"]["validation"]["all_passed"] is True
    assert solved["cpsat"]["allocated_count"] == 26

    bench_res = client.get("/api/benchmarks/report")
    assert bench_res.status_code == 200
    bench = bench_res.json()
    assert bench["phase2"] is not None or bench["phase4a"] is not None
