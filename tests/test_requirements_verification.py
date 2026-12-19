"""Automated verification of all 6 wedding seating requirements on 50-guest CSV and 400-guest scale."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from shaadi_solver import (  # noqa: E402
    ConstraintConfig,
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


def _parse_bool(val: str) -> bool:
    return str(val).strip().lower() in ("true", "1", "yes")


def _load_50_guest_csv_problem() -> SeatingProblem:
    guests: list[Guest] = []
    with (ROOT_DIR / "data" / "wedding_50_guests.csv").open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            conflicts = [
                int(x)
                for x in row["conflicts"].replace(";", ",").split(",")
                if x.strip()
            ]
            guests.append(
                Guest(
                    id=int(row["id"]),
                    name=row["name"].strip(),
                    family_id=row["family_id"].strip() or None,
                    grandparent=_parse_bool(row["grandparent"]),
                    elderly=_parse_bool(row["elderly"]),
                    wheelchair=_parse_bool(row["wheelchair"]),
                    space_required=int(row["space_required"]),
                    prefers_warm=_parse_bool(row["prefers_warm"]),
                    vip=_parse_bool(row["vip"]),
                    conflicts=conflicts,
                )
            )

    tables: list[Table] = []
    with (ROOT_DIR / "data" / "wedding_50_tables.csv").open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            tables.append(
                Table(
                    id=int(row["id"]),
                    capacity=int(row["capacity"]),
                    near_heater=_parse_bool(row["near_heater"]),
                    draught_free=_parse_bool(row["draught_free"]),
                    accessible=_parse_bool(row["accessible"]),
                    wheelchair_spots=int(row["wheelchair_spots"]),
                    distance_from_stage=int(row["distance_from_stage"]),
                    available=_parse_bool(row["available"]),
                )
            )

    return SeatingProblem(
        name="Wedding 50 Guests — Full Constraint Verification",
        weights=SolverWeights(
            family_split=100,
            elderly_no_heater=50,
            guest_movement=200,
            vip_distance=0,
            warm_preference=15,
        ),
        guests=guests,
        tables=tables,
        constraints=ConstraintConfig(grandparent_comfort=True),
    )


def test_50_guest_csv_all_hard_and_soft_constraints():
    problem = _load_50_guest_csv_problem()
    assert len(problem.guests) == 50
    assert len(problem.tables) == 7

    greedy = solve_greedy(problem)
    cpsat = solve_cpsat(problem, time_limit_seconds=10.0)
    validation = validate_hard_constraints(problem, cpsat.assignments, include_phase2=True)

    # 1. All 50 guests allocated & all hard constraints pass
    assert cpsat.status == "OPTIMAL"
    assert cpsat.feasible is True
    assert validation["all_passed"] is True
    assert validation["allocated_count"] == 50

    tmap = problem.table_map()
    gmap = problem.guest_map()

    # 2. Grandparents guaranteed warm AND draught-free
    grandparents = [g for g in problem.guests if g.grandparent]
    assert len(grandparents) == 6
    for gp in grandparents:
        t = tmap[cpsat.assignments[gp.id]]
        assert t.near_heater is True
        assert t.draught_free is True

    # 3. Wheelchair physical space (2 seat-units each + max wheelchair_spots per table)
    wc_guests = [g for g in problem.guests if g.wheelchair]
    assert len(wc_guests) == 4
    for t in problem.tables:
        seated = [gmap[gid] for gid, tid in cpsat.assignments.items() if tid == t.id]
        used_space = sum(g.space_required for g in seated)
        wc_count = sum(1 for g in seated if g.wheelchair)
        assert used_space <= t.capacity
        if t.wheelchair_spots is not None:
            assert wc_count <= t.wheelchair_spots

    # 4. Two feuding uncles strictly separated
    assert cpsat.assignments[107] != cpsat.assignments[115]
    for a, b in problem.symmetric_conflicts():
        assert cpsat.assignments[a] != cpsat.assignments[b]

    # 5. Individual warm preferences optimised (50 warm seat-units, 54 total seat-units -> at most 46 warm guests)
    assert cpsat.breakdown is not None
    assert cpsat.breakdown.family_splits == 0
    assert cpsat.breakdown.elderly_without_heater == 0
    assert cpsat.breakdown.warm_pref_unmet == 4
    assert cpsat.breakdown.total_penalty <= greedy.breakdown.total_penalty


def test_grandparent_draught_free_is_strict_hard_constraint():
    # Even if a table is warm, if draught_free=False a grandparent CANNOT be seated there when mandatory
    problem = SeatingProblem(
        guests=[
            Guest(id=1, name="Dadi", grandparent=True, elderly=True),
            Guest(id=2, name="Guest 2"),
        ],
        tables=[
            Table(id=1, capacity=4, near_heater=True, draught_free=False, accessible=True),
        ],
        constraints=ConstraintConfig(grandparent_comfort=True),
    )
    sol = solve_cpsat(problem, allocation_mode="strict")
    assert sol.status == "INFEASIBLE"
    assert sol.feasible is False


def test_wheelchair_physical_space_and_bays_strictly_enforced():
    # 3 wheelchair guests each needing 2 seat-units (6 units) with only 2 physical bays -> INFEASIBLE in strict mode
    problem = SeatingProblem(
        guests=[
            Guest(id=1, name="WC1", wheelchair=True, space_required=2),
            Guest(id=2, name="WC2", wheelchair=True, space_required=2),
            Guest(id=3, name="WC3", wheelchair=True, space_required=2),
        ],
        tables=[
            Table(id=1, capacity=10, accessible=True, wheelchair_spots=2),
        ],
    )
    sol = solve_cpsat(problem, allocation_mode="strict")
    assert sol.status == "INFEASIBLE"
    assert sol.feasible is False


def test_50_guest_csv_last_minute_rsvp_zero_unnecessary_movement():
    problem = _load_50_guest_csv_problem()
    problem.event_config.allocation_mode = "strict"
    svc = ReallocationService()
    session, init_payload = svc.create_session(
        problem, mode="lexicographic", time_limit_seconds=8.0
    )
    assert init_payload["cpsat"]["allocated_count"] == 50

    # Add 5 unexpected RSVP guests
    rsvp_res = svc.apply_event(
        session.session_id,
        ReallocationEvent(event_type="add_guests", payload={"count": 5}),
        mode="lexicographic",
        time_limit_seconds=8.0,
    )
    assert rsvp_res.committed is True
    assert rsvp_res.cpsat["validation"]["all_passed"] is True
    assert rsvp_res.cpsat["allocated_count"] == 55
    assert len(rsvp_res.relocated_guest_ids) == 0
    assert rsvp_res.cpsat["proven_minimum_movement"] is True


def test_400_guest_scale_allocation():
    prob400 = generate_wedding_scenario(
        num_guests=400, num_tables=44, table_capacity=10, seed=4004
    )
    sol400 = solve_cpsat(prob400, time_limit_seconds=8.0)
    val400 = validate_hard_constraints(prob400, sol400.assignments, include_phase2=True)
    assert sol400.feasible is True
    assert val400["all_passed"] is True
    assert val400["allocated_count"] == 400


def test_2000_plus_guest_grand_wedding_allocation_and_reallocation():
    prob2500 = generate_wedding_scenario(
        num_guests=2500, num_tables=275, table_capacity=10, seed=2500
    )
    svc = ReallocationService()
    session, init_payload = svc.create_session(
        prob2500, mode="lexicographic", time_limit_seconds=8.0
    )
    assert init_payload["cpsat"]["feasible"] is True
    assert init_payload["cpsat"]["validation"]["all_passed"] is True
    assert init_payload["cpsat"]["allocated_count"] == 2500
    assert init_payload["cpsat"]["breakdown"]["family_splits"] == 0

    # Add +50 unexpected arrivals with 0 existing guests relocated
    arr_res = svc.apply_event(
        session.session_id,
        ReallocationEvent(event_type="add_guests", payload={"count": 50, "seed": 9901}),
        mode="lexicographic",
        time_limit_seconds=8.0,
    )
    assert arr_res.committed is True
    assert arr_res.cpsat["validation"]["all_passed"] is True
    assert arr_res.cpsat["allocated_count"] == 2550
    assert len(arr_res.relocated_guest_ids) == 0
    assert arr_res.cpsat["proven_minimum_movement"] is True

    # Disable a table and verify valid minimal reallocation
    outage_res = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_type="set_table_availability",
            payload={"table_id": 275, "available": False},
        ),
        mode="lexicographic",
        time_limit_seconds=8.0,
    )
    assert outage_res.committed is True
    assert outage_res.cpsat["validation"]["all_passed"] is True
    assert outage_res.cpsat["allocated_count"] == 2550
