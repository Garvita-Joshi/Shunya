"""Deterministic Phase 1 test scenarios with fixed shared soft-constraint weights."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .constraints import EventConfig
from .models import Guest, SeatingProblem, SolverWeights, Table
from .relationships import DEFAULT_RELATIONSHIP_WEIGHTS, RelationshipEdge, RelationshipGroup

# Fixed default weights shared identically by Greedy and CP-SAT in Phase 1
PHASE1_WEIGHTS = SolverWeights(
    family_split=100,
    elderly_no_heater=50,
    guest_movement=0,
    vip_distance=0,
)


def _phase1_problem_dict(problem: SeatingProblem) -> dict[str, Any]:
    """Export only Phase 1 guest/table fields plus fixed Phase 1 weights."""
    return {
        "name": problem.name,
        "weights": {
            "family_split": PHASE1_WEIGHTS.family_split,
            "elderly_no_heater": PHASE1_WEIGHTS.elderly_no_heater,
            "guest_movement": 0,
            "vip_distance": 0,
        },
        "guests": [
            {
                "id": g.id,
                "name": g.name,
                "family_id": g.family_id,
                "elderly": g.elderly,
                "wheelchair": g.wheelchair,
                "conflicts": list(g.conflicts),
            }
            for g in problem.guests
        ],
        "tables": [
            {
                "id": t.id,
                "capacity": t.capacity,
                "near_heater": t.near_heater,
                "accessible": t.accessible,
            }
            for t in problem.tables
        ],
    }


def normalize_phase1_problem(data: dict[str, Any]) -> SeatingProblem:
    """Parse a Phase 1 payload while enforcing fixed Phase 1 default weights and no Phase 2 features."""
    raw_guests = data.get("guests", [])
    raw_tables = data.get("tables", [])

    guests = [
        Guest(
            id=int(g["id"]),
            name=str(g.get("name", f"Guest {g['id']}")),
            family_id=(str(g["family_id"]).strip() or None) if g.get("family_id") is not None else None,
            elderly=bool(g.get("elderly", False)),
            wheelchair=bool(g.get("wheelchair", False)),
            vip=False,
            conflicts=[int(c) for c in g.get("conflicts", [])],
            previous_table=None,
            locked=False,
            grandparent=bool(g.get("grandparent", False)),
            prefers_warm=bool(g.get("prefers_warm", False)),
            space_required=max(1, int(g.get("space_required", 1) or 1)),
        )
        for g in raw_guests
    ]

    tables = [
        Table(
            id=int(t["id"]),
            capacity=int(t["capacity"]),
            near_heater=bool(t.get("near_heater", False)),
            accessible=bool(t.get("accessible", False)),
            distance_from_stage=1,
            available=True,
            draught_free=bool(t.get("draught_free", True)),
            wheelchair_spots=(
                int(t["wheelchair_spots"]) if t.get("wheelchair_spots") is not None else None
            ),
        )
        for t in raw_tables
    ]

    raw_weights = data.get("weights") if isinstance(data.get("weights"), dict) else {}
    warm_pref_weight = int(raw_weights.get("warm_preference", PHASE1_WEIGHTS.warm_preference))
    rel_scale = max(0, int(raw_weights.get("relationship_scale", 1)))

    raw_type_weights = data.get("relationship_type_weights")
    merged_type_weights = dict(DEFAULT_RELATIONSHIP_WEIGHTS)
    if isinstance(raw_type_weights, dict):
        for k, v in raw_type_weights.items():
            if k in merged_type_weights and v is not None:
                merged_type_weights[str(k)] = int(v)

    raw_ev = data.get("event_config") if isinstance(data.get("event_config"), dict) else {}
    raw_alloc_mode = str(raw_ev.get("allocation_mode") or "strict").strip().lower()
    if raw_alloc_mode not in ("best_possible", "strict"):
        raw_alloc_mode = "strict"

    return SeatingProblem(
        name=str(data.get("name", "Custom Pre-Event Scenario")),
        event_config=EventConfig(
            event_name=str(data.get("name", "Custom Pre-Event Scenario")),
            allocation_mode=raw_alloc_mode,
        ),
        weights=SolverWeights(
            family_split=PHASE1_WEIGHTS.family_split,
            elderly_no_heater=PHASE1_WEIGHTS.elderly_no_heater,
            guest_movement=0,
            vip_distance=0,
            warm_preference=warm_pref_weight,
            relationship_scale=rel_scale,
        ),
        guests=guests,
        tables=tables,
        relationships=[
            RelationshipEdge.from_dict(r) for r in data.get("relationships", [])
        ],
        relationship_groups=[
            RelationshipGroup.from_dict(rg) for rg in data.get("relationship_groups", [])
        ],
        relationship_type_weights=merged_type_weights,
    )


def get_phase1_scenarios(data_dir: Path) -> list[dict[str, Any]]:
    """Return the 7 deterministic Phase 1 test scenarios."""
    # 1. Basic allocation — 10 guests, 2 tables, 5 seats each
    s1 = SeatingProblem.from_json_file(data_dir / "level1_basic_10.json")
    s1.name = "1. Basic Allocation (10 guests, 2 tables of 5)"

    # 2. Family grouping — 12 guests with multiple family groups
    # Families: F01(4), F02(3), F03(3), F04(2) across 2 tables of 6 -> exact 0-split partition (4+2, 3+3)
    s2 = SeatingProblem(
        name="2. Family Grouping (12 guests, 4 families)",
        weights=PHASE1_WEIGHTS,
        guests=[
            Guest(id=101, name="Rajesh Sharma", family_id="F01"),
            Guest(id=102, name="Sunita Sharma", family_id="F01"),
            Guest(id=103, name="Aarav Sharma", family_id="F01"),
            Guest(id=104, name="Kavya Sharma", family_id="F01"),
            Guest(id=105, name="Vikram Verma", family_id="F02"),
            Guest(id=106, name="Ananya Verma", family_id="F02"),
            Guest(id=107, name="Nani Verma", family_id="F02", elderly=True),
            Guest(id=108, name="Mahesh Kapoor", family_id="F03"),
            Guest(id=109, name="Nisha Kapoor", family_id="F03"),
            Guest(id=110, name="Rhea Kapoor", family_id="F03"),
            Guest(id=111, name="Dada Mehta", family_id="F04", elderly=True),
            Guest(id=112, name="Dadi Mehta", family_id="F04", elderly=True),
        ],
        tables=[
            Table(id=1, capacity=6, near_heater=True, accessible=True),
            Table(id=2, capacity=6, near_heater=False, accessible=False),
        ],
    )

    # 3. Accessibility — guests requiring accessible tables
    s3 = SeatingProblem(
        name="3. Accessibility (10 guests, 3 wheelchair users)",
        weights=PHASE1_WEIGHTS,
        guests=[
            Guest(id=101, name="Dadi Savitri", family_id="F01", elderly=True, wheelchair=True),
            Guest(id=102, name="Rohan Sharma", family_id="F01"),
            Guest(id=103, name="Nana Harish", family_id="F02", elderly=True, wheelchair=True),
            Guest(id=104, name="Meera Verma", family_id="F02"),
            Guest(id=105, name="Buaji Rekha", family_id="F03", elderly=True, wheelchair=True),
            Guest(id=106, name="Kabir Kapoor", family_id="F03"),
            Guest(id=107, name="Suresh Mehta", family_id="F04"),
            Guest(id=108, name="Pooja Mehta", family_id="F04"),
            Guest(id=109, name="Neha Joshi"),
            Guest(id=110, name="Arjun Nair"),
        ],
        tables=[
            Table(id=1, capacity=5, near_heater=True, accessible=True),
            Table(id=2, capacity=5, near_heater=False, accessible=False),
        ],
    )

    # 4. Guest conflicts — specified guests must sit separately
    s4 = SeatingProblem(
        name="4. Guest Conflicts (10 guests, bipartite conflict graph)",
        weights=PHASE1_WEIGHTS,
        guests=[
            Guest(id=101, name="Amit Sharma", family_id="F01", conflicts=[102, 106]),
            Guest(id=102, name="Deepak Verma", family_id="F02", conflicts=[101, 103]),
            Guest(id=103, name="Kiran Kapoor", family_id="F01", conflicts=[102, 104]),
            Guest(id=104, name="Vivek Mehta", family_id="F02", conflicts=[103, 105]),
            Guest(id=105, name="Priya Gupta", family_id="F01", conflicts=[104]),
            Guest(id=106, name="Samir Rao", family_id="F02", conflicts=[101]),
            Guest(id=107, name="Anjali Patel", family_id="F03", conflicts=[108]),
            Guest(id=108, name="Nikhil Desai", family_id="F04", conflicts=[107]),
            Guest(id=109, name="Diya Sen", family_id="F03", conflicts=[110]),
            Guest(id=110, name="Pranav Iyer", family_id="F04", conflicts=[109]),
        ],
        tables=[
            Table(id=1, capacity=5, near_heater=True, accessible=True),
            Table(id=2, capacity=5, near_heater=True, accessible=False),
        ],
    )

    # 5. Combined constraints — 20 guests with multiple requirements
    s5 = SeatingProblem.from_json_file(data_dir / "level2_constraints_20.json")
    s5.name = "5. Combined Constraints (20 guests, 3 tables)"

    # 6. Insufficient capacity — 11 guests, only 10 seats
    s6 = SeatingProblem(
        name="6. Insufficient Capacity (11 guests, 10 seats)",
        weights=PHASE1_WEIGHTS,
        guests=[
            Guest(id=100 + i, name=f"Guest {i}", family_id=f"F{(i - 1) // 3 + 1:02d}")
            for i in range(1, 12)
        ],
        tables=[
            Table(id=1, capacity=5, near_heater=True, accessible=True),
            Table(id=2, capacity=5, near_heater=False, accessible=False),
        ],
    )

    # 7. Accessibility failure — wheelchair guest with no accessible table
    s7 = SeatingProblem(
        name="7. Accessibility Failure (wheelchair guest, 0 accessible tables)",
        weights=PHASE1_WEIGHTS,
        guests=[
            Guest(id=101, name="Dadi Savitri", family_id="F01", elderly=True, wheelchair=True),
            Guest(id=102, name="Rajesh Sharma", family_id="F01"),
            Guest(id=103, name="Sunita Sharma", family_id="F01"),
            Guest(id=104, name="Vikram Verma", family_id="F02"),
            Guest(id=105, name="Ananya Verma", family_id="F02"),
            Guest(id=106, name="Neha Joshi"),
        ],
        tables=[
            Table(id=1, capacity=5, near_heater=True, accessible=False),
            Table(id=2, capacity=5, near_heater=False, accessible=False),
        ],
    )

    return [
        {
            "id": "basic_allocation",
            "title": "1. Basic allocation — 10 guests, 2 tables (5 seats each)",
            "expected": "Both Greedy and CP-SAT allocate all 10 guests cleanly.",
            "problem": _phase1_problem_dict(s1),
        },
        {
            "id": "family_grouping",
            "title": "2. Family grouping — 12 guests with multiple family groups",
            "expected": "CP-SAT groups all 4 families intact (0 splits) while placing elderly near the heater.",
            "problem": _phase1_problem_dict(s2),
        },
        {
            "id": "accessibility",
            "title": "3. Accessibility — guests requiring accessible tables",
            "expected": "All 3 wheelchair guests must be seated at accessible Table 1.",
            "problem": _phase1_problem_dict(s3),
        },
        {
            "id": "guest_conflicts",
            "title": "4. Guest conflicts — specified guests must sit separately",
            "expected": "All conflicting guest pairs must sit at different tables.",
            "problem": _phase1_problem_dict(s4),
        },
        {
            "id": "combined_constraints",
            "title": "5. Combined constraints — 20 guests with multiple requirements",
            "expected": "CP-SAT achieves 0 family splits and lower total penalty than Greedy.",
            "problem": _phase1_problem_dict(s5),
        },
        {
            "id": "insufficient_capacity",
            "title": "6. Insufficient capacity — 11 guests, only 10 seats",
            "expected": "CP-SAT proves INFEASIBLE; no fake seating arrangement generated.",
            "problem": _phase1_problem_dict(s6),
        },
        {
            "id": "accessibility_failure",
            "title": "7. Accessibility failure — wheelchair guest with no accessible table",
            "expected": "CP-SAT proves INFEASIBLE due to 0 accessible seats.",
            "problem": _phase1_problem_dict(s7),
        },
    ]
