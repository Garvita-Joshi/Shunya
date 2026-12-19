"""Unit & integration tests for Shaadi Seating Solver (Phase 1: 10–20 guests + edge cases)."""

from __future__ import annotations

from pathlib import Path

import pytest

from shaadi_solver import (
    Guest,
    SeatingProblem,
    SolverWeights,
    Table,
    solve_cpsat,
    solve_greedy,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


# ---------------------------------------------------------------------------
# 1. Core Test Cases from Project Starting Guide (Section 6)
# ---------------------------------------------------------------------------


def test_10_guests_10_seats_succeeds():
    """10 guests, 10 seats -> Successful allocation."""
    problem = SeatingProblem.from_json_file(DATA_DIR / "level1_basic_10.json")

    greedy = solve_greedy(problem)
    cpsat = solve_cpsat(problem)

    assert greedy.feasible is True
    assert len(greedy.assignments) == 10
    assert greedy.hard_violations == []

    assert cpsat.feasible is True
    assert cpsat.status == "OPTIMAL"
    assert len(cpsat.assignments) == 10
    assert cpsat.hard_violations == []
    assert cpsat.breakdown is not None
    assert cpsat.breakdown.family_splits == 0


def test_11_guests_10_seats_infeasible_with_diagnostic():
    """11 guests, 10 seats -> Infeasible arrangement with actionable suggestion."""
    guests = [Guest(id=i, name=f"Guest {i}") for i in range(1, 12)]
    tables = [Table(id=1, capacity=5), Table(id=2, capacity=5)]
    problem = SeatingProblem(guests=guests, tables=tables)

    for solver in (solve_greedy, solve_cpsat):
        sol = solver(problem, allocation_mode="strict")
        assert sol.feasible is False
        assert sol.status == "INFEASIBLE"
        codes = {d.code for d in sol.diagnostics}
        assert "INSUFFICIENT_CAPACITY" in codes


def test_two_conflicting_guests_different_tables():
    """Two conflicting guests -> Different tables (even if only listed on one side)."""
    guests = [
        Guest(id=1, name="Uncle A", conflicts=[2]),
        Guest(id=2, name="Uncle B", conflicts=[]),  # asymmetric input must still be enforced symmetrically
        Guest(id=3, name="Guest C"),
        Guest(id=4, name="Guest D"),
    ]
    tables = [Table(id=1, capacity=2), Table(id=2, capacity=2)]
    problem = SeatingProblem(guests=guests, tables=tables)

    for solver in (solve_greedy, solve_cpsat):
        sol = solver(problem)
        assert sol.feasible is True
        assert sol.assignments[1] != sol.assignments[2]
        assert sol.hard_violations == []


def test_four_family_members_same_table_when_feasible():
    """Four family members -> Same table, if feasible."""
    guests = [
        Guest(id=1, name="Fam 1", family_id="F01"),
        Guest(id=2, name="Fam 2", family_id="F01"),
        Guest(id=3, name="Fam 3", family_id="F01"),
        Guest(id=4, name="Fam 4", family_id="F01"),
        Guest(id=5, name="Solo 1"),
        Guest(id=6, name="Solo 2"),
    ]
    tables = [Table(id=1, capacity=4), Table(id=2, capacity=4)]
    problem = SeatingProblem(guests=guests, tables=tables)

    cpsat = solve_cpsat(problem)
    assert cpsat.feasible is True
    assert cpsat.breakdown is not None
    assert cpsat.breakdown.family_splits == 0
    fam_tables = {cpsat.assignments[i] for i in (1, 2, 3, 4)}
    assert len(fam_tables) == 1


def test_wheelchair_guest_gets_accessible_table():
    """Wheelchair guest -> Accessible seating."""
    guests = [
        Guest(id=1, name="Dadi Ji", wheelchair=True),
        Guest(id=2, name="Guest 2"),
        Guest(id=3, name="Guest 3"),
    ]
    tables = [
        Table(id=1, capacity=5, accessible=False, near_heater=True),
        Table(id=2, capacity=5, accessible=True, near_heater=False),
    ]
    problem = SeatingProblem(guests=guests, tables=tables)

    for solver in (solve_greedy, solve_cpsat):
        sol = solver(problem)
        assert sol.feasible is True
        assert sol.assignments[1] == 2


def test_no_accessible_seats_infeasible_with_diagnostic():
    """No accessible seats available -> Infeasible arrangement with suggestion."""
    guests = [
        Guest(id=1, name="Wheelchair Guest", wheelchair=True),
        Guest(id=2, name="Guest 2"),
    ]
    tables = [
        Table(id=1, capacity=5, accessible=False),
        Table(id=2, capacity=5, accessible=False),
    ]
    problem = SeatingProblem(guests=guests, tables=tables)

    for solver in (solve_greedy, solve_cpsat):
        sol = solver(problem, allocation_mode="strict")
        assert sol.feasible is False
        assert sol.status == "INFEASIBLE"
        codes = {d.code for d in sol.diagnostics}
        assert "INSUFFICIENT_ACCESSIBLE_CAPACITY" in codes


def test_elderly_guest_seated_near_heater():
    """Elderly guest prefers table near heater when feasible."""
    guests = [
        Guest(id=1, name="Nana Ji", elderly=True),
        Guest(id=2, name="Young Guest"),
    ]
    tables = [
        Table(id=1, capacity=1, near_heater=False),
        Table(id=2, capacity=1, near_heater=True),
    ]
    problem = SeatingProblem(guests=guests, tables=tables)

    cpsat = solve_cpsat(problem)
    assert cpsat.feasible is True
    assert cpsat.assignments[1] == 2
    assert cpsat.breakdown is not None
    assert cpsat.breakdown.elderly_without_heater == 0


def test_five_unexpected_guests_minimum_movement():
    """15 seated guests + 5 unexpected guests -> Allocation with minimum movement."""
    guests: list[Guest] = []
    # 15 previously seated guests across 3 tables of capacity 7 (5 per table)
    for t_idx in range(1, 4):
        for offset in range(1, 6):
            gid = t_idx * 10 + offset
            guests.append(
                Guest(
                    id=gid,
                    name=f"Seated {gid}",
                    family_id=f"F0{t_idx}",
                    previous_table=t_idx,
                )
            )
    # 5 unexpected new guests with no previous table (can fit into the 6 free seats)
    for idx in range(1, 6):
        guests.append(Guest(id=100 + idx, name=f"Unexpected {idx}", previous_table=None))

    tables = [
        Table(id=1, capacity=7, near_heater=True, accessible=True),
        Table(id=2, capacity=7, near_heater=True, accessible=False),
        Table(id=3, capacity=7, near_heater=False, accessible=False),
    ]
    problem = SeatingProblem(guests=guests, tables=tables)

    cpsat = solve_cpsat(problem)
    assert cpsat.feasible is True
    assert cpsat.status == "OPTIMAL"
    assert cpsat.breakdown is not None
    assert cpsat.breakdown.guests_moved == 0


def test_unavailable_table_reallocates_only_affected_guests():
    """One table becomes unavailable -> Reallocate only affected guests with zero disruption to others."""
    guests = [
        # Table 1 guests (stays open)
        Guest(id=1, name="G1", previous_table=1),
        Guest(id=2, name="G2", previous_table=1),
        Guest(id=3, name="G3", previous_table=1),
        # Table 2 guests (stays open)
        Guest(id=4, name="G4", previous_table=2),
        Guest(id=5, name="G5", previous_table=2),
        Guest(id=6, name="G6", previous_table=2),
        # Table 3 guests (Table 3 becomes unavailable!)
        Guest(id=7, name="G7", previous_table=3),
        Guest(id=8, name="G8", previous_table=3),
    ]
    tables = [
        Table(id=1, capacity=5, available=True),
        Table(id=2, capacity=5, available=True),
        Table(id=3, capacity=5, available=False),
    ]
    problem = SeatingProblem(guests=guests, tables=tables)

    cpsat = solve_cpsat(problem)
    assert cpsat.feasible is True
    assert cpsat.breakdown is not None
    # Only guests 7 and 8 had to move; guests 1..6 remain untouched
    assert cpsat.breakdown.guests_moved == 2
    for gid in range(1, 4):
        assert cpsat.assignments[gid] == 1
    for gid in range(4, 7):
        assert cpsat.assignments[gid] == 2
    assert cpsat.assignments[7] in (1, 2)
    assert cpsat.assignments[8] in (1, 2)


def test_locked_guest_cannot_move_even_if_moving_would_lower_penalty():
    """Locked seating hard constraint keeps guest fixed even if moving improves family score."""
    guests = [
        Guest(id=1, name="Locked Elder", family_id="F01", previous_table=1, locked=True),
        Guest(id=2, name="Family Member 2", family_id="F01", previous_table=2, locked=False),
        Guest(id=3, name="Family Member 3", family_id="F01", previous_table=2, locked=False),
        # Fill remaining seat at Table 1 with another locked guest
        Guest(id=4, name="Other Locked", previous_table=1, locked=True),
    ]
    tables = [
        Table(id=1, capacity=2, available=True),
        Table(id=2, capacity=4, available=True),
    ]
    problem = SeatingProblem(
        guests=guests,
        tables=tables,
        weights=SolverWeights(family_split=500, guest_movement=10),
    )

    cpsat = solve_cpsat(problem)
    assert cpsat.feasible is True
    assert cpsat.assignments[1] == 1
    assert cpsat.assignments[4] == 1


def test_conflict_clique_infeasible_detected_by_cpsat():
    """3 mutually conflicting guests with only 2 tables -> CP-SAT detects infeasibility."""
    guests = [
        Guest(id=1, name="A", conflicts=[2, 3]),
        Guest(id=2, name="B", conflicts=[1, 3]),
        Guest(id=3, name="C", conflicts=[1, 2]),
    ]
    tables = [Table(id=1, capacity=5), Table(id=2, capacity=5)]
    problem = SeatingProblem(guests=guests, tables=tables)

    cpsat = solve_cpsat(problem, allocation_mode="strict")
    assert cpsat.feasible is False
    assert cpsat.status == "INFEASIBLE"
    assert len(cpsat.diagnostics) >= 1


# ---------------------------------------------------------------------------
# 2. Level 2 Dataset Integration Tests (18–20 guests)
# ---------------------------------------------------------------------------


def test_level2_20_guests_constraints():
    """Level 2 (20 guests) dataset: strict preserves weighted tradeoff; best_possible prioritizes comfort."""
    problem = SeatingProblem.from_json_file(DATA_DIR / "level2_constraints_20.json")

    greedy = solve_greedy(problem, allocation_mode="strict")
    cpsat = solve_cpsat(problem, allocation_mode="strict")

    assert cpsat.feasible is True
    assert cpsat.status == "OPTIMAL"
    assert cpsat.hard_violations == []
    assert cpsat.breakdown is not None
    assert cpsat.breakdown.family_splits == 0

    if greedy.feasible and greedy.breakdown is not None:
        assert cpsat.breakdown.total_penalty < greedy.breakdown.total_penalty

    best_cpsat = solve_cpsat(problem, allocation_mode="best_possible")
    assert best_cpsat.feasible is True
    assert best_cpsat.breakdown is not None
    assert best_cpsat.breakdown.elderly_without_heater == 0


def test_level2_dynamic_reallocation_dataset():
    """Dynamic reallocation dataset (15 seated + 3 unexpected) respects lock and minimises disruption."""
    problem = SeatingProblem.from_json_file(DATA_DIR / "level2_reallocation_18.json")

    cpsat = solve_cpsat(problem)
    assert cpsat.feasible is True
    assert cpsat.status == "OPTIMAL"
    assert cpsat.hard_violations == []
    # Locked guest 201 stays at Table 1
    assert cpsat.assignments[201] == 1
    # Wheelchair new guest 216 must sit at accessible Table 1, and conflicting 205 must move out of Table 1
    assert cpsat.assignments[216] == 1
    assert cpsat.assignments[205] != 1


# ---------------------------------------------------------------------------
# 3. Demonstrating CP-SAT Superiority over Greedy Baseline
# ---------------------------------------------------------------------------


def test_cpsat_finds_feasible_or_strictly_better_where_greedy_struggles():
    """Constructed tight scenario where Greedy makes a suboptimal local choice and CP-SAT finds 0-penalty optimal."""
    # Table 1: cap 4 (accessible=True, near_heater=True)
    # Table 2: cap 4 (accessible=False, near_heater=True)
    # Optimal 0-penalty partition: Table 1 = F3(2) + F2(2) = 4, Table 2 = F1(3) + Solo(1) = 4.
    # Because F1 Elder (id=3) is elderly and placed before F3 Partner (id=2), Greedy puts F1 Elder
    # on Table 1 (lower table ID tie-break), causing a family split when capacities tighten.
    guests = [
        Guest(id=1, name="W1 (F3)", family_id="F3", wheelchair=True, elderly=True, conflicts=[10]),
        Guest(id=2, name="F3 Partner", family_id="F3"),
        Guest(id=3, name="F1 Elder", family_id="F1", elderly=True),
        Guest(id=4, name="F1 Member 2", family_id="F1"),
        Guest(id=5, name="F1 Member 3", family_id="F1"),
        Guest(id=6, name="F2 Member 1", family_id="F2"),
        Guest(id=7, name="F2 Member 2", family_id="F2"),
        Guest(id=10, name="Solo Conflict", conflicts=[1]),
    ]
    tables = [
        Table(id=1, capacity=4, accessible=True, near_heater=True),
        Table(id=2, capacity=4, accessible=False, near_heater=True),
    ]
    problem = SeatingProblem(
        guests=guests,
        tables=tables,
        weights=SolverWeights(family_split=100, elderly_no_heater=50),
    )

    greedy = solve_greedy(problem)
    cpsat = solve_cpsat(problem)

    assert cpsat.feasible is True
    assert cpsat.status == "OPTIMAL"
    assert cpsat.breakdown is not None
    assert cpsat.breakdown.total_penalty == 0  # Zero splits, zero cold elderly!

    # Greedy is either infeasible or strictly worse than CP-SAT's 0 penalty
    if greedy.feasible and greedy.breakdown is not None:
        assert cpsat.breakdown.total_penalty < greedy.breakdown.total_penalty
