"""Deterministic automated tests for Phase 4A: Social Relationship Graph, WHY Engine, and Counterfactuals."""

from __future__ import annotations

import copy
from fastapi.testclient import TestClient

from backend.app import app
from shaadi_solver import (
    Guest,
    ReallocationEvent,
    ReallocationService,
    RelationshipEdge,
    RelationshipGroup,
    SeatingProblem,
    SolverWeights,
    Table,
    build_relationship_graph_payload,
    evaluate_solution,
    explain_alternative_table,
    explain_guest_seat,
    explain_relocated_guest,
    solve_cpsat,
    solve_greedy,
    validate_hard_constraints,
)


def test_positive_relationships_seat_friends_together() -> None:
    """Guests linked by positive social relationships should be grouped at the same table."""
    problem = SeatingProblem(
        name="Positive Friends Grouping",
        guests=[
            Guest(id=1, name="Aarav"),
            Guest(id=2, name="Rohan"),
            Guest(id=3, name="Priya"),
            Guest(id=4, name="Ananya"),
        ],
        tables=[
            Table(id=1, capacity=2),
            Table(id=2, capacity=2),
        ],
        relationships=[
            RelationshipEdge(guest_a=1, guest_b=2, relationship_type="close_friends"),   # +8
            RelationshipEdge(guest_a=3, guest_b=4, relationship_type="immediate_family"),  # +10 (no family_id)
        ],
    )

    cpsat_sol = solve_cpsat(problem)
    greedy_sol = solve_greedy(problem)

    assert cpsat_sol.status == "OPTIMAL"
    assert cpsat_sol.assignments[1] == cpsat_sol.assignments[2]
    assert cpsat_sol.assignments[3] == cpsat_sol.assignments[4]
    assert cpsat_sol.breakdown.relationship_score == 18
    assert cpsat_sol.breakdown.relationship_penalty == 0
    assert cpsat_sol.breakdown.positive_relationships_satisfied == 2
    assert cpsat_sol.objective_value == 0.0

    assert greedy_sol.feasible
    assert greedy_sol.assignments[1] == greedy_sol.assignments[2]
    assert greedy_sol.assignments[3] == greedy_sol.assignments[4]
    assert greedy_sol.breakdown.relationship_score == 18


def test_negative_relationships_separate_when_feasible_and_penalise_when_forced() -> None:
    """Negative relationships (-5, -10) are separated when feasible, or soft-penalised when forced together."""
    guests = [
        Guest(id=1, name="Vikram"),
        Guest(id=2, name="Kabir"),
    ]
    rels = [RelationshipEdge(guest_a=1, guest_b=2, relationship_type="strong_dislike")]  # -10

    # Case A: Two tables available -> separated with 0 penalty
    two_table_problem = SeatingProblem(
        guests=copy.deepcopy(guests),
        tables=[Table(id=1, capacity=3), Table(id=2, capacity=3)],
        relationships=copy.deepcopy(rels),
    )
    sol_sep = solve_cpsat(two_table_problem)
    assert sol_sep.status == "OPTIMAL"
    assert sol_sep.assignments[1] != sol_sep.assignments[2]
    assert sol_sep.breakdown.negative_relationships_avoided == 1
    assert sol_sep.breakdown.relationship_penalty == 0
    assert sol_sep.breakdown.relationship_score == 0

    # Case B: Only one table -> soft preference compromised (still FEASIBLE/OPTIMAL, unlike strict_conflict)
    one_table_problem = SeatingProblem(
        guests=copy.deepcopy(guests),
        tables=[Table(id=1, capacity=2)],
        relationships=copy.deepcopy(rels),
    )
    sol_forced = solve_cpsat(one_table_problem)
    assert sol_forced.status == "OPTIMAL"
    assert sol_forced.feasible
    assert sol_forced.assignments[1] == sol_forced.assignments[2] == 1
    assert sol_forced.breakdown.negative_relationships_violated == 1
    assert sol_forced.breakdown.relationship_penalty == 10
    assert sol_forced.breakdown.relationship_score == -10
    assert sol_forced.objective_value == 10.0


def test_graph_strict_conflict_remains_hard_constraint() -> None:
    """A `strict_conflict` edge in the social graph must never be relaxed, even on a single table."""
    problem = SeatingProblem(
        guests=[Guest(id=1, name="Guest A"), Guest(id=2, name="Guest B")],
        tables=[Table(id=1, capacity=4)],
        relationships=[
            RelationshipEdge(guest_a=1, guest_b=2, relationship_type="strict_conflict"),
        ],
    )

    sol = solve_cpsat(problem, allocation_mode="strict")
    assert sol.status == "INFEASIBLE"
    assert not sol.feasible

    # In best_possible mode, seats 1 safely without violating the strict conflict
    sol_partial = solve_cpsat(problem, allocation_mode="best_possible")
    assert sol_partial.feasible is True
    assert sol_partial.allocation_status == "partial"
    assert len(sol_partial.assignments) == 1

    # Even if an invalid assignment puts them together, independent validator flags H4 FAIL
    val = validate_hard_constraints(problem, {1: 1, 2: 1})
    assert not val["all_passed"]
    conflict_check = next(c for c in val["checks"] if c["id"] == "guest_conflicts")
    assert conflict_check["passed"] is False


def test_duplicate_symmetric_edges_and_anti_double_counting_with_family_id() -> None:
    """Symmetric duplicate edges must deduplicate cleanly, and same-family positive edges must not double-count."""
    problem = SeatingProblem(
        guests=[
            Guest(id=1, name="A", family_id="F1"),
            Guest(id=2, name="B", family_id="F1"),
            Guest(id=3, name="C", family_id="F2"),
            Guest(id=4, name="D", family_id="F3"),
        ],
        tables=[Table(id=1, capacity=3), Table(id=2, capacity=3)],
        weights=SolverWeights(family_split=100, relationship_scale=5),
        relationships=[
            # Same family F1 positive edge -> superseded by family_split so F1 isn't double-counted
            RelationshipEdge(guest_a=1, guest_b=2, relationship_type="immediate_family"),
            # Symmetric duplicate edges between (3, 4) -> should count ONCE (+8 * scale 5 = +40)
            RelationshipEdge(guest_a=3, guest_b=4, relationship_type="close_friends"),
            RelationshipEdge(guest_a=4, guest_b=3, relationship_type="close_friends"),
        ],
        relationship_groups=[
            # Group containing (3, 4) with weaker weight (+4) -> explicit close_friends (+8) wins
            RelationshipGroup(
                id="G1",
                name="Office",
                relationship_type="colleagues",
                member_ids=[3, 4],
            )
        ],
    )

    resolved, _, _ = problem.resolved_relationship_graph()
    assert len(resolved) == 2

    rel_12 = next(r for r in resolved if (r.guest_a, r.guest_b) == (1, 2))
    assert rel_12.superseded_by_family_group is True
    assert rel_12.effective_objective_weight == 0

    rel_34 = next(r for r in resolved if (r.guest_a, r.guest_b) == (3, 4))
    assert rel_34.relationship_type == "close_friends"
    assert rel_34.effective_objective_weight == 8

    sol = solve_cpsat(problem)
    assert sol.status == "OPTIMAL"
    assert sol.assignments[1] == sol.assignments[2]
    assert sol.assignments[3] == sol.assignments[4]
    # Only (3, 4) contributes to relationship_score: 8 * relationship_scale(5) = 40
    assert sol.breakdown.relationship_score == 40
    assert sol.breakdown.total_penalty == 0

    # Verify exact CP-SAT objective equivalence when (3, 4) are split across tables
    viols, split_bd = evaluate_solution(problem, {1: 1, 2: 1, 3: 1, 4: 2})
    assert not viols
    assert split_bd.relationship_penalty == 40
    assert split_bd.relationship_score == 0


def test_relationship_aware_dynamic_reallocation_preserves_minimum_movement() -> None:
    """New guest with a positive friend link sits with their friend without moving existing guests."""
    initial = SeatingProblem(
        guests=[
            Guest(id=101, name="Meera", family_id="F1"),
            Guest(id=102, name="Dev", family_id="F1"),
            Guest(id=103, name="Arjun"),
            Guest(id=104, name="Diya"),
        ],
        tables=[
            Table(id=1, capacity=3),
            Table(id=2, capacity=3),
        ],
    )
    svc = ReallocationService()
    session, _ = svc.create_session(initial, mode="lexicographic")
    arjun_table = session.assignments[103]

    # 1) Add unexpected guest #105 arriving WITH a declared friendship with Arjun (#103):
    #    Because #105 is new (previous_table=None), lexicographic mode seats #105 with Arjun with 0 moves!
    res_add = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_type="add_guests",
            payload={
                "guests": [{"id": 105, "name": "Kabir (Friend of Arjun)"}],
                "relationships": [
                    {"guest_a": 103, "guest_b": 105, "relationship_type": "close_friends"}
                ],
            },
        ),
        mode="lexicographic",
    )
    assert res_add.committed
    assert res_add.after_assignments[103] == arjun_table
    assert res_add.after_assignments[105] == arjun_table
    assert len(res_add.relocated_guest_ids) == 0
    assert res_add.after_relationship_score == 8

    # 2) Also verify dynamic upsert_relationship event on an active session
    res_rel = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_type="upsert_relationship",
            payload={
                "guest_a": 101,
                "guest_b": 104,
                "relationship_type": "prefer_to_avoid",
            },
        ),
        mode="lexicographic",
    )
    assert res_rel.committed


def test_why_engine_guest_explanation_and_counterfactual_isolation() -> None:
    """WHY Engine reports verified facts, and counterfactual simulation never mutates original problem."""
    problem = SeatingProblem(
        guests=[
            Guest(
                id=101,
                name="Dada Ramesh",
                family_id="F1",
                elderly=True,
                wheelchair=True,
                previous_table=1,
            ),
            Guest(id=102, name="Sunita", family_id="F1", previous_table=1),
            Guest(id=103, name="Mohan", conflicts=[101], previous_table=2),
            Guest(id=104, name="Kiran", previous_table=2),
        ],
        tables=[
            Table(id=1, capacity=2, accessible=True, near_heater=True),
            Table(id=2, capacity=2, accessible=False, near_heater=False),
            Table(id=3, capacity=2, accessible=True, near_heater=False),
        ],
        relationships=[
            RelationshipEdge(guest_a=102, guest_b=104, relationship_type="prefer_to_avoid"),
        ],
    )
    snapshot_before = copy.deepcopy(problem.to_dict())
    sol = solve_cpsat(problem, mode="weighted")
    assert sol.status == "OPTIMAL"
    assert sol.assignments[101] == 1

    # 1. Guest-level "Why this seat?"
    exp = explain_guest_seat(problem, sol.assignments, guest_id=101, solver_status=sol.status)
    assert exp["assigned_table_id"] == 1
    assert exp["all_hard_constraints_satisfied"] is True
    codes = {c["code"] for c in exp["hard_constraints_satisfied"]}
    assert "H3_ACCESSIBILITY" in codes
    assert "H4_STRICT_CONFLICTS" in codes
    assert len(exp["family_grouping"]["at_same_table"]) == 1

    # 2. "Why not Table 2?" for wheelchair Guest 101 -> INVALID_HARD_CONSTRAINT (inaccessible)
    cf_inacc = explain_alternative_table(
        problem,
        sol.assignments,
        guest_id=101,
        target_table_id=2,
        baseline_solver_status=sol.status,
    )
    assert cf_inacc["classification"] == "INVALID_HARD_CONSTRAINT"
    assert cf_inacc["feasible"] is False

    # 3. "Why not Table 3?" for Guest 101 -> feasible, no heater (+50) + movement (+200) + family split (+100)
    cf_t3 = explain_alternative_table(
        problem,
        sol.assignments,
        guest_id=101,
        target_table_id=3,
        baseline_solver_status=sol.status,
    )
    assert cf_t3["feasible"] is True
    assert cf_t3["deltas"]["delta_total_penalty"] > 0

    # Original problem state must remain 100% untouched after counterfactual simulations
    assert problem.to_dict() == snapshot_before


def test_full_table_counterfactual_relocates_occupant_instead_of_claiming_impossible() -> None:
    """A currently full table must NOT be declared impossible when an unlocked occupant can shift."""
    problem = SeatingProblem(
        guests=[
            Guest(id=1, name="A1", family_id="FA"),
            Guest(id=2, name="A2", family_id="FA"),
            Guest(id=3, name="Solo_At_T1"),
            Guest(id=4, name="Solo_At_T2"),
        ],
        tables=[
            Table(id=1, capacity=3, near_heater=True),
            Table(id=2, capacity=2, near_heater=False),
        ],
    )
    # Current arrangement has Table 1 FULL (3/3 seats: guests 1, 2, 3) and Guest 4 at Table 2 (1/2 seats)
    current_assignments = {1: 1, 2: 1, 3: 1, 4: 2}

    cf = explain_alternative_table(
        problem,
        current_assignments,
        guest_id=4,
        target_table_id=1,
        mode="weighted",
        baseline_solver_status="OPTIMAL",
    )
    assert cf["feasible"] is True
    assert cf["can_move_without_relocating_others"] is False
    assert len(cf["displaced_guests"]) >= 1
    assert cf["classification"] in ("EQUALLY_GOOD_ALTERNATIVE", "FEASIBLE_WORSE_OBJECTIVE")


def test_relocated_guest_mandatory_vs_tradeoff_explanations() -> None:
    """`explain_relocated_guest` distinguishes mandatory moves (offline table) from optimisation trade-offs."""
    # Case 1: Previous Table 1 is now unavailable -> MATHEMATICALLY_MANDATORY_MOVE
    mandatory_problem = SeatingProblem(
        guests=[
            Guest(id=1, name="Priya", previous_table=1),
            Guest(id=2, name="Neha", previous_table=2),
        ],
        tables=[
            Table(id=1, capacity=2, available=False),
            Table(id=2, capacity=2, available=True),
        ],
    )
    sol_m = solve_cpsat(mandatory_problem, mode="lexicographic")
    assert sol_m.feasible
    reloc_m = explain_relocated_guest(mandatory_problem, sol_m.assignments, guest_id=1)
    assert reloc_m["was_relocated"] is True
    assert reloc_m["move_necessity"] == "MATHEMATICALLY_MANDATORY_MOVE"
    assert reloc_m["proven_mandatory"] is True

    # Case 2: Weighted mode trades 1 low-cost movement (weight=40) of Solo Guest #1 to reunite
    #         elderly Guest #2 (anchored near heater at Table 1, elderly_no_heater=50) with new family member #3 (split=100)
    tradeoff_problem = SeatingProblem(
        guests=[
            Guest(id=1, name="Solo Old", previous_table=1),
            Guest(id=2, name="Elderly Fam Seated", family_id="F1", elderly=True, previous_table=1),
            Guest(id=3, name="Fam Member New", family_id="F1", previous_table=None, is_new=True),
        ],
        tables=[
            Table(id=1, capacity=2, near_heater=True, available=True),
            Table(id=2, capacity=2, near_heater=False, available=True),
        ],
        weights=SolverWeights(family_split=100, elderly_no_heater=50, guest_movement=40),
    )
    sol_t = solve_cpsat(tradeoff_problem, mode="weighted")
    assert sol_t.status == "OPTIMAL"
    # Guest 1 moves to Table 2 (+40) so elderly Guest 2 stays near heater at Table 1 with Guest 3 (total=40 vs 90 or 100)
    assert sol_t.assignments[1] == 2
    reloc_t = explain_relocated_guest(
        tradeoff_problem,
        sol_t.assignments,
        guest_id=1,
        mode="weighted",
        baseline_solver_status=sol_t.status,
    )
    assert reloc_t["was_relocated"] is True
    assert reloc_t["move_necessity"] == "OPTIMISATION_TRADEOFF_MOVE"
    assert reloc_t["proven_mandatory"] is False


def test_phase4a_fastapi_endpoints() -> None:
    """Verify FastAPI endpoints for relationship types, graph inspection, WHY explanations, and counterfactuals."""
    client = TestClient(app)
    tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "org@shunya.test", "password": "12345"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}

    r_types = client.get("/api/relationships/types")
    assert r_types.status_code == 200
    data_types = r_types.json()
    assert "immediate_family" in data_types["types"]
    assert data_types["default_weights"]["close_friends"] == 8
    assert data_types["default_weights"]["strong_dislike"] == -10

    problem_dict = {
        "name": "API Test",
        "guests": [
            {"id": 1, "name": "Aarav", "family_id": "F1", "elderly": True},
            {"id": 2, "name": "Priya", "family_id": "F1"},
            {"id": 3, "name": "Rohan"},
            {"id": 4, "name": "Kabir"},
        ],
        "tables": [
            {"id": 1, "capacity": 2, "near_heater": True, "accessible": True},
            {"id": 2, "capacity": 2, "near_heater": False, "accessible": False},
        ],
        "relationships": [
            {"guest_a": 3, "guest_b": 4, "relationship_type": "close_friends"},
            {"guest_a": 1, "guest_b": 3, "relationship_type": "prefer_to_avoid"},
        ],
    }

    r_cmp = client.post("/api/compare", headers=headers, json={"problem": problem_dict})
    assert r_cmp.status_code == 200
    cmp_payload = r_cmp.json()
    assigns = cmp_payload["cpsat"]["assignments"]
    assert cmp_payload["cpsat"]["breakdown"]["relationship_score"] == 8
    assert cmp_payload["cpsat"]["num_variables"] > 0

    r_graph = client.post(
        "/api/relationships/graph",
        headers=headers,
        json={"problem": problem_dict, "assignments": assigns},
    )
    assert r_graph.status_code == 200
    graph_payload = r_graph.json()
    assert len(graph_payload["nodes"]) == 4
    assert len(graph_payload["edges"]) == 2
    assert graph_payload["metrics"]["positive_relationships_satisfied"] == 1
    assert graph_payload["metrics"]["negative_relationships_avoided"] == 1

    r_exp = client.post(
        "/api/explain/guest",
        headers=headers,
        json={
            "problem": problem_dict,
            "assignments": assigns,
            "guest_id": 1,
            "solver_name": "CP-SAT",
            "solver_status": "OPTIMAL",
        },
    )
    assert r_exp.status_code == 200
    assert r_exp.json()["seat_explanation"]["assigned_table_id"] == 1

    r_alt = client.post(
        "/api/explain/alternative",
        headers=headers,
        json={
            "problem": problem_dict,
            "assignments": assigns,
            "guest_id": 1,
            "target_table_id": 2,
            "mode": "weighted",
        },
    )
    assert r_alt.status_code == 200
    alt_json = r_alt.json()
    assert alt_json["feasible"] is True
    assert alt_json["deltas"]["delta_total_penalty"] > 0


def test_400_guest_relationship_aware_scalability() -> None:
    """Verify 400-guest relationship-aware solve creates sparse variables (not O(G^2 * T)) and passes validation."""
    from shaadi_solver.generator import generate_wedding_scenario

    problem = generate_wedding_scenario(
        num_guests=400,
        num_tables=44,
        table_capacity=10,
        seed=2026,
        include_relationships=True,
    )
    resolved, _, _ = problem.resolved_relationship_graph()
    assert len(resolved) > 100

    greedy_sol = solve_greedy(problem)
    cpsat_sol = solve_cpsat(problem, time_limit_seconds=6.0)

    assert greedy_sol.feasible
    assert cpsat_sol.feasible
    assert cpsat_sol.status in ("OPTIMAL", "FEASIBLE")
    assert cpsat_sol.breakdown.total_penalty <= greedy_sol.breakdown.total_penalty
    assert cpsat_sol.breakdown.relationship_score >= greedy_sol.breakdown.relationship_score
    # Sparse model check: 400 * 44 = 17,600 x-vars + sparse auxiliary vars (well below 25,000, not 400^2 * 44 = 7M!)
    assert 0 < cpsat_sol.num_variables < 25_000

