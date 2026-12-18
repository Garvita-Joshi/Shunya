"""Baseline Greedy solver for Shunya Generalised Seating Platform."""

from __future__ import annotations

import time
from collections import defaultdict

from .models import DiagnosticIssue, Guest, SeatingProblem, SeatingSolution
from .validator import evaluate_solution, validate_and_diagnose


def solve_greedy(problem: SeatingProblem) -> SeatingSolution:
    """Assign guests sequentially using a deterministic most-constrained-first greedy heuristic.

    Consumes the exact same generalised `SeatingProblem`, `ConstraintConfig`, and `SolverWeights`
    as CP-SAT, treating `must_sit_with` mandatory groups as indivisible atomic placement blocks.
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
    guest_map = problem.active_guest_map()
    avail_tables = problem.available_tables()
    cfg = problem.constraints
    weights = problem.weights

    remaining_cap = {t.id: problem.effective_table_capacity(t) for t in avail_tables}
    remaining_wc_spots = {
        t.id: (t.wheelchair_spots if t.wheelchair_spots is not None else t.capacity)
        for t in avail_tables
    }
    table_facs = {t.id: set(t.facilities) for t in avail_tables}
    table_occupants: dict[int, set[int]] = {t.id: set() for t in avail_tables}

    # Build symmetric conflict adjacency map (active guests only)
    conflict_adj: dict[int, set[int]] = defaultdict(set)
    for a, b in problem.symmetric_conflicts():
        conflict_adj[a].add(b)
        conflict_adj[b].add(a)

    # Build sparse social relationship adjacency map (active guests only)
    _, rel_adj, _ = problem.resolved_relationship_graph()
    rel_scale = (
        max(0, weights.relationship_scale) if cfg.relationship_compatibility else 0
    )

    families = problem.families()
    family_sizes = {fid: len(members) for fid, members in families.items()}
    family_tables: dict[str, set[int]] = defaultdict(set)

    social_groups = problem.social_groups_map()
    social_group_tables: dict[str, set[int]] = defaultdict(set)

    # Mandatory sit-together connected components treated as indivisible placement units
    comp_by_guest: dict[int, list[Guest]] = {}
    for comp_ids in problem.mandatory_grouping_components():
        comp_guests = [guest_map[gid] for gid in comp_ids if gid in guest_map]
        for g in comp_guests:
            comp_by_guest[g.id] = comp_guests

    assignments: dict[int, int] = {}

    def _assign_guest(g: Guest, tid: int) -> None:
        assignments[g.id] = tid
        remaining_cap[tid] -= max(1, g.space_required)
        if g.wheelchair:
            remaining_wc_spots[tid] -= 1
        table_occupants[tid].add(g.id)
        if g.family_id in families:
            family_tables[g.family_id].add(tid)
        for sg in g.social_groups:
            if sg in social_groups:
                social_group_tables[sg].add(tid)

    # 1. Place locked active guests (and their mandatory sit-together partners) first
    if cfg.locked_assignments:
        for g in active_guests:
            if g.id in assignments:
                continue
            if g.locked and g.previous_table is not None:
                tid = g.previous_table
                unit = comp_by_guest.get(g.id, [g])
                for ug in unit:
                    if ug.id not in assignments:
                        _assign_guest(ug, tid)

    # 2. Build atomic placement units (single guests OR mandatory must_sit_with blocks)
    unassigned_units: list[list[Guest]] = []
    seen_in_units: set[int] = set(assignments.keys())
    for g in active_guests:
        if g.id in seen_in_units:
            continue
        unit = comp_by_guest.get(g.id, [g])
        for ug in unit:
            seen_in_units.add(ug.id)
        unassigned_units.append(unit)

    def unit_priority(unit: list[Guest]) -> tuple[int, int, int, int, int, int, int, str, int]:
        has_wc = any(g.wheelchair for g in unit)
        has_gp = any(g.grandparent for g in unit)
        has_valid_prev = any(
            g.previous_table is not None and g.previous_table in remaining_cap for g in unit
        )
        conf_deg = sum(len(conflict_adj[g.id]) for g in unit)
        has_eld = any(g.elderly for g in unit)
        max_fam = max((family_sizes.get(g.family_id or "", 0) for g in unit), default=0)
        return (
            0 if len(unit) > 1 else 1,
            0 if has_wc else 1,
            0 if has_gp else 1,
            0 if has_valid_prev else 1,
            -conf_deg,
            0 if has_eld else 1,
            -max_fam,
            unit[0].family_id or "",
            unit[0].id,
        )

    unassigned_units.sort(key=unit_priority)

    # 3. Greedily commit each atomic unit to the lowest marginal penalty valid table
    unplaced_guests: list[Guest] = []
    for unit in unassigned_units:
        best_table_id: int | None = None
        best_key: tuple[int, int, int, int] | None = None

        need_space = sum(max(1, g.space_required) for g in unit)
        need_wc = sum(1 for g in unit if g.wheelchair)
        need_gp = any(g.grandparent for g in unit)
        unit_ids = {g.id for g in unit}
        lead_fam_id = next(
            (g.family_id for g in unit if g.family_id in families), None
        )
        existing_fam_tables = family_tables[lead_fam_id] if lead_fam_id else set()
        remaining_fam_members = (
            sum(1 for mid in families[lead_fam_id] if mid not in assignments)
            if lead_fam_id
            else 0
        )

        for t in avail_tables:
            if remaining_cap[t.id] < need_space:
                continue
            if cfg.wheelchair_accessibility and need_wc > 0 and (
                not t.accessible or remaining_wc_spots[t.id] < need_wc
            ):
                continue
            if cfg.grandparent_comfort and need_gp and (not t.near_heater or not t.draught_free):
                continue
            if any(conflict_adj[g.id] & table_occupants[t.id] for g in unit):
                continue

            penalty = 0
            positive_friends_at_t = 0
            joins_existing_group = False

            # Family splits across unit's families
            if cfg.family_grouping and weights.family_split > 0:
                unit_fams = {g.family_id for g in unit if g.family_id in families}
                for fid in unit_fams:
                    existing_ft = family_tables[fid]
                    if existing_ft and t.id not in existing_ft:
                        penalty += weights.family_split
                    elif t.id in existing_ft:
                        joins_existing_group = True

            # Overlapping social group splits
            if cfg.social_groups_grouping and weights.social_group_split > 0:
                unit_sgs = {sg for g in unit for sg in g.social_groups if sg in social_groups}
                for sg in unit_sgs:
                    existing_st = social_group_tables[sg]
                    if existing_st and t.id not in existing_st:
                        penalty += weights.social_group_split
                    elif t.id in existing_st:
                        joins_existing_group = True

            facs_at_t = table_facs[t.id]
            for g in unit:
                if cfg.comfort_preferences:
                    if g.elderly and not t.near_heater:
                        penalty += weights.elderly_no_heater
                    if g.prefers_warm and not t.near_heater:
                        penalty += weights.warm_preference
                    if weights.comfort_facility > 0:
                        for pref in g.comfort_preferences:
                            if pref not in ("heater", "draught_free") and pref not in facs_at_t:
                                penalty += weights.comfort_facility

                if cfg.minimum_movement and g.previous_table is not None and t.id != g.previous_table:
                    penalty += weights.guest_movement

                if cfg.vip_stage_proximity and weights.vip_distance > 0:
                    eff_vip = g.vip_priority if g.vip_priority > 0 else (1 if g.vip else 0)
                    if eff_vip > 0:
                        penalty += weights.vip_distance * eff_vip * t.distance_from_stage

                if rel_scale > 0 and g.id in rel_adj:
                    for other_id, rel in rel_adj[g.id].items():
                        if rel.is_hard_conflict or other_id in unit_ids or other_id not in assignments:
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

            joins_family = 0 if (joins_existing_group or positive_friends_at_t > 0) else 1
            fits_family = (
                0 if (lead_fam_id and remaining_cap[t.id] >= remaining_fam_members) else 1
            )
            candidate_key = (penalty, joins_family, fits_family, t.id)

            if best_key is None or candidate_key < best_key:
                best_key = candidate_key
                best_table_id = t.id

        if best_table_id is None:
            unplaced_guests.extend(unit)
            continue

        for g in unit:
            _assign_guest(g, best_table_id)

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
