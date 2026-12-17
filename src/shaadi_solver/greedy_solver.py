"""Baseline Greedy solver for Shaadi Seating Solver."""

from __future__ import annotations

import time
from collections import defaultdict

from .models import DiagnosticIssue, Guest, SeatingProblem, SeatingSolution
from .validator import evaluate_solution, validate_and_diagnose


def solve_greedy(problem: SeatingProblem) -> SeatingSolution:
    """Assign guests sequentially using a deterministic most-constrained-first greedy heuristic.

    Provides a fast baseline to compare against the exact CP-SAT solver on feasibility,
    objective quality, and guest movement.
    """
    start = time.perf_counter()

    issues = validate_and_diagnose(problem)
    if issues:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return SeatingSolution(
            solver_name="Greedy",
            status="INFEASIBLE",
            feasible=False,
            assignments={},
            solve_time_ms=elapsed_ms,
            diagnostics=issues,
        )

    active_guests = problem.active_guests()
    avail_tables = problem.available_tables()
    remaining_cap = {t.id: t.capacity for t in avail_tables}
    remaining_wc_spots = {
        t.id: (t.wheelchair_spots if t.wheelchair_spots is not None else t.capacity)
        for t in avail_tables
    }
    table_occupants: dict[int, set[int]] = {t.id: set() for t in avail_tables}

    # Build symmetric conflict adjacency map (active guests only)
    conflict_adj: dict[int, set[int]] = defaultdict(set)
    for a, b in problem.symmetric_conflicts():
        conflict_adj[a].add(b)
        conflict_adj[b].add(a)

    # Build sparse social relationship adjacency map (active guests only)
    _, rel_adj, _ = problem.resolved_relationship_graph()
    rel_scale = max(0, problem.weights.relationship_scale)

    families = problem.families()
    family_sizes = {fid: len(members) for fid, members in families.items()}
    family_tables: dict[str, set[int]] = defaultdict(set)

    assignments: dict[int, int] = {}

    # 1. Place locked active guests first
    for g in active_guests:
        if g.locked and g.previous_table is not None:
            tid = g.previous_table
            assignments[g.id] = tid
            remaining_cap[tid] -= max(1, g.space_required)
            if g.wheelchair:
                remaining_wc_spots[tid] -= 1
            table_occupants[tid].add(g.id)
            if g.family_id in families:
                family_tables[g.family_id].add(tid)

    # 2. Order remaining active guests: state-aware most-constrained-first
    #    (wheelchair -> grandparent -> previously seated -> conflict degree -> elderly -> family)
    unassigned = [g for g in active_guests if g.id not in assignments]

    def guest_priority(g: Guest) -> tuple[int, int, int, int, int, int, str, int]:
        has_valid_prev = (
            g.previous_table is not None and g.previous_table in remaining_cap
        )
        return (
            0 if g.wheelchair else 1,
            0 if g.grandparent else 1,
            0 if has_valid_prev else 1,
            -len(conflict_adj[g.id]),
            0 if g.elderly else 1,
            -family_sizes.get(g.family_id or "", 0),
            g.family_id or "",
            g.id,
        )

    unassigned.sort(key=guest_priority)
    weights = problem.weights

    # 3. Greedily commit each guest to the lowest marginal penalty valid table
    unplaced_guests: list[Guest] = []
    for g in unassigned:
        best_table_id: int | None = None
        best_key: tuple[int, int, int, int] | None = None
        need_space = max(1, g.space_required)

        fam_id = g.family_id if g.family_id in families else None
        existing_fam_tables = family_tables[fam_id] if fam_id else set()
        remaining_fam_members = (
            sum(1 for mid in families[fam_id] if mid not in assignments)
            if fam_id
            else 0
        )

        for t in avail_tables:
            if remaining_cap[t.id] < need_space:
                continue
            if g.wheelchair and (not t.accessible or remaining_wc_spots[t.id] <= 0):
                continue
            if g.grandparent and (not t.near_heater or not t.draught_free):
                continue
            if conflict_adj[g.id] & table_occupants[t.id]:
                continue

            # Calculate immediate local penalty
            penalty = 0
            if fam_id and existing_fam_tables and t.id not in existing_fam_tables:
                penalty += weights.family_split
            if g.elderly and not t.near_heater:
                penalty += weights.elderly_no_heater
            if g.prefers_warm and not t.near_heater:
                penalty += weights.warm_preference
            if g.previous_table is not None and t.id != g.previous_table:
                penalty += weights.guest_movement
            if g.vip:
                penalty += weights.vip_distance * t.distance_from_stage

            # Social relationship compatibility with already-seated guests
            guest_rels = rel_adj.get(g.id)
            positive_friends_at_t = 0
            if guest_rels and rel_scale > 0:
                for other_id, rel in guest_rels.items():
                    if rel.is_hard_conflict or other_id not in assignments:
                        continue
                    eff_w = rel.effective_objective_weight * rel_scale
                    same_t = assignments[other_id] == t.id
                    if eff_w > 0:
                        if same_t:
                            positive_friends_at_t += 1
                        else:
                            penalty += eff_w
                    elif eff_w < 0 and same_t:
                        penalty += abs(eff_w)

            # Tie-breakers:
            # 1) prefer a table that already has family members or positive social ties
            # 2) if starting a new family, prefer a table that fits the remaining family
            # 3) deterministic table ID
            joins_family = 0 if ((fam_id and t.id in existing_fam_tables) or positive_friends_at_t > 0) else 1
            fits_family = (
                0 if (fam_id and remaining_cap[t.id] >= remaining_fam_members) else 1
            )
            candidate_key = (penalty, joins_family, fits_family, t.id)

            if best_key is None or candidate_key < best_key:
                best_key = candidate_key
                best_table_id = t.id

        if best_table_id is None:
            unplaced_guests.append(g)
            continue

        assignments[g.id] = best_table_id
        remaining_cap[best_table_id] -= need_space
        if g.wheelchair:
            remaining_wc_spots[best_table_id] -= 1
        table_occupants[best_table_id].add(g.id)
        if fam_id:
            family_tables[fam_id].add(best_table_id)

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    violations, breakdown = evaluate_solution(problem, assignments)

    if unplaced_guests:
        names = ", ".join(f"#{g.id} ({g.name})" for g in unplaced_guests[:5])
        if len(unplaced_guests) > 5:
            names += f" and {len(unplaced_guests) - 5} more"
        return SeatingSolution(
            solver_name="Greedy",
            status="INCOMPLETE",
            feasible=False,
            assignments=assignments,
            solve_time_ms=elapsed_ms,
            breakdown=breakdown,
            hard_violations=violations,
            diagnostics=[
                DiagnosticIssue(
                    code="GREEDY_INCOMPLETE",
                    message=(
                        f"Greedy could not place {len(unplaced_guests)} guest(s): {names}. "
                        f"Allocated {len(assignments)}/{len(active_guests)} active guests."
                    ),
                    suggestion=(
                        "Greedy failure does not prove the problem is infeasible. "
                        "Run CP-SAT to search globally for a valid arrangement."
                    ),
                )
            ],
        )

    return SeatingSolution(
        solver_name="Greedy",
        status="FEASIBLE" if not violations else "INVALID",
        feasible=len(violations) == 0,
        assignments=assignments,
        solve_time_ms=elapsed_ms,
        breakdown=breakdown,
        hard_violations=violations,
        objective_value=float(breakdown.total_penalty),
    )
