"""Deterministic tests for the updated priority seating rules in CP-SAT and Greedy."""

from __future__ import annotations

from shaadi_solver.cpsat_solver import solve_cpsat
from shaadi_solver.greedy_solver import solve_greedy
from shaadi_solver.models import (
    ConstraintConfig,
    DiplomacyRule,
    EventConfig,
    Guest,
    RelationshipEdge,
    SeatingProblem,
    SolverWeights,
    Table,
)


def test_priority_family_beats_soft_diplomacy_conflict() -> None:
    """Priority order: Wheelchair > Elderly+Heater > Family > Diplomacy."""
    # Table 1 (Zone Front, cap 3), Table 2 (Zone Back, cap 3)
    # Family F1 has 3 members: g1, g2, g3.
    # Diplomacy rule tries to force g1 to Front and (indirectly via F1 size 3) could split if weighted alone.
    # Another rule: soft must_stay_separate between g1 (source) and g2 (target) with huge weight 300.
    # Priority rule requires Family F1 stays together (0 splits) over soft Diplomacy!
    guests = [
        Guest(id=1, name="Aarav", family_id="F1", wheelchair=True),
        Guest(id=2, name="Meera", family_id="F1", elderly=True),
        Guest(id=3, name="Rohan", family_id="F1"),
        Guest(id=4, name="Kavya", family_id="F2"),
    ]
    tables = [
        Table(id=1, capacity=3, near_heater=True, accessible=True, zone="Front", distance_from_stage=1),
        Table(id=2, capacity=3, near_heater=False, accessible=False, zone="Back", distance_from_stage=2),
    ]
    prob = SeatingProblem(
        name="Priority Order Check",
        guests=guests,
        tables=tables,
        diplomacy_rules=[
            DiplomacyRule(
                id="dip-sep",
                rule_type="must_stay_separate",
                label="Soft separate 1 and 3",
                enforcement="soft",
                weight=350,
                source_guest_ids=[1],
                target_guest_ids=[3],
            )
        ],
    )

    for solver_fn in (solve_cpsat, solve_greedy):
        sol = solver_fn(prob)
        assert sol.feasible is True
        # Priority 1 & 2: Wheelchair g1 and Elderly g2 share accessible+heater Table 1
        assert sol.assignments[1] == 1
        assert sol.assignments[2] == 1
        # Priority 3 over 4: Family F1 (1,2,3) stays unsplit at Table 1 despite Diplomacy weight 350
        assert sol.breakdown.family_splits == 0
        assert sol.assignments[3] == 1


def test_dual_accessible_heater_table_groups_wheelchair_and_elderly_and_known_elderly() -> None:
    """Dual accessible+heater tables co-locate wheelchair + elderly and group known elderly together."""
    guests = [
        Guest(id=1, name="Wheelchair Uncle", wheelchair=True, family_id="F_A"),
        Guest(id=2, name="Dadi Asha", elderly=True, family_id="F_ELD", social_groups=["satsang"]),
        Guest(id=3, name="Dadi Bina", elderly=True, family_id="F_ELD", social_groups=["satsang"]),
        Guest(id=4, name="Young Guest 1", family_id="F_Y"),
        Guest(id=5, name="Young Guest 2", family_id="F_Y"),
        Guest(id=6, name="Young Guest 3", family_id="F_Y"),
    ]
    tables = [
        Table(id=1, capacity=4, near_heater=True, accessible=True),
        Table(id=2, capacity=4, near_heater=False, accessible=False),
    ]
    prob = SeatingProblem(name="Dual Co-Location", guests=guests, tables=tables)

    for solver_fn in (solve_cpsat, solve_greedy):
        sol = solver_fn(prob)
        assert sol.feasible is True
        assert sol.assignments[1] == 1
        assert sol.assignments[2] == 1
        assert sol.assignments[3] == 1
        assert sol.breakdown.elderly_without_heater == 0


def test_scarce_heaters_prioritize_elderly_by_bride_groom_proximity_without_unseating() -> None:
    """When heated seats are fewer than elderly guests, bride/groom-close elderly get heaters & none go unseated."""
    guests = [
        Guest(
            id=1,
            name="Distant Elder 1",
            elderly=True,
            family_id="Distant1",
        ),
        Guest(
            id=2,
            name="Distant Elder 2",
            elderly=True,
            family_id="Distant2",
        ),
        Guest(
            id=3,
            name="Bride Nani",
            elderly=True,
            family_id="BrideImmediate",
            vip=True,
            vip_priority=3,
        ),
        Guest(id=4, name="Other Guest"),
    ]
    # Only 1 heated table of 2 seats + 1 regular table of 4 seats (plenty of chairs overall)
    tables = [
        Table(id=1, capacity=2, near_heater=True, accessible=False),
        Table(id=2, capacity=4, near_heater=False, accessible=False),
    ]
    prob = SeatingProblem(
        name="Scarce Heaters Bride Proximity",
        guests=guests,
        tables=tables,
        constraints=ConstraintConfig(grandparent_comfort=False),
        event_config=EventConfig(allocation_mode="best_possible", available_movable_heaters=0),
    )

    for solver_fn in (solve_cpsat, solve_greedy):
        sol = solver_fn(prob)
        assert sol.feasible is True
        # No guest left unseated because total chairs (6) >= total guests (4)
        assert len(sol.assignments) == 4
        assert sol.breakdown.unallocated_count == 0
        # Bride Nani (closest to Bride & Groom) MUST get the heated Table 1
        assert sol.assignments[3] == 1


def test_insufficient_tables_and_chairs_shows_deficit_and_prioritizes_family_proximity() -> None:
    """Short tables & chairs still produce valid plan sorted by proximity to family + exact deficit counts."""
    guests = [
        # Core family of 4 (highest family proximity)
        Guest(id=1, name="Fam Core 1", family_id="CoreFam", vip=True),
        Guest(id=2, name="Fam Core 2", family_id="CoreFam"),
        Guest(id=3, name="Fam Core 3", family_id="CoreFam"),
        Guest(id=4, name="Fam Core 4", family_id="CoreFam"),
        # Acquaintance solos with no family proximity
        Guest(id=5, name="Solo 5"),
        Guest(id=6, name="Solo 6"),
        Guest(id=7, name="Solo 7"),
        Guest(id=8, name="Solo 8"),
    ]
    tables = [Table(id=1, capacity=5, near_heater=False, accessible=False)]
    prob = SeatingProblem(
        name="Insufficient Capacity Family Priority",
        guests=guests,
        tables=tables,
        relationships=[
            RelationshipEdge(guest_a=1, guest_b=2, relation_type="immediate_family", weight=10),
        ],
        event_config=EventConfig(allocation_mode="best_possible"),
    )

    sol = solve_cpsat(prob)
    assert sol.feasible is True
    assert sol.allocation_status == "partial"
    assert len(sol.assignments) == 5
    # All 4 CoreFam members must be seated ahead of unattached solos
    for gid in (1, 2, 3, 4):
        assert gid in sol.assignments
    assert sol.resource_summary["chairs_short"] == 3
    assert sol.resource_summary["tables_short"] == 1
    assert any(
        "insufficient" in r["title"].lower() and "3 chair" in r["title"].lower()
        for r in sol.resource_summary["recommendations"]
    )


def test_mixed_families_never_steal_heated_seats_from_other_elderly() -> None:
    """Replicates large-wedding mixed family scenario: 10 heated seats & 10 elderly + 30 young across 4 tables.
    Even though whole families (1 elderly + 3 young) would fill Table 1 with 7 young guests,
    BOTH CP-SAT and Greedy must yield 0 elderly without a heater.
    """
    guests: list[Guest] = []
    gid = 1
    for fam_idx in range(10):
        fid = f"Fam_{fam_idx}"
        guests.append(Guest(id=gid, name=f"Elder {fam_idx}", family_id=fid, elderly=True))
        gid += 1
        for k in range(3):
            guests.append(Guest(id=gid, name=f"Young {fam_idx}_{k}", family_id=fid))
            gid += 1

    tables = [
        Table(id=1, capacity=10, near_heater=True, accessible=False),
        Table(id=2, capacity=10, near_heater=False, accessible=False),
        Table(id=3, capacity=10, near_heater=False, accessible=False),
        Table(id=4, capacity=10, near_heater=False, accessible=False),
    ]
    prob = SeatingProblem(name="40 Guest Mixed Families 1 Heated Table", guests=guests, tables=tables)

    for solver_fn in (solve_cpsat, solve_greedy):
        sol = solver_fn(prob)
        assert sol.feasible is True
        assert len(sol.assignments) == 40
        assert sol.breakdown.elderly_without_heater == 0

