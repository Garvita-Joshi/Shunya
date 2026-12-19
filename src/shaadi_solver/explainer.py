"""Independent Explainable Seating Decisions (WHY Engine) and Counterfactual Service.

This module is intentionally decoupled from solver internals. It consumes a
`SeatingProblem`, a `SeatingSolution` (or assignment map), independent validation
results, and the sparse social relationship graph to produce:

1. Guest-level explanations ("Why this seat?"): verified facts supported by the
   current arrangement, explicitly distinguished from internal CP-SAT search traces.
2. Alternative table explanations & counterfactuals ("Why not Table T?" /
   "What if Guest i sat at Table T?"): local hard-constraint checks plus an isolated
   deep-copy CP-SAT counterfactual solve using `forced_assignments`.
3. Reallocation explanations ("Why was this guest moved?"): structural trigger analysis
   at `previous_table` plus a stay-put counterfactual determining whether relocation
   was mathematically mandatory or an optimisation trade-off.
"""

from __future__ import annotations

import copy
from typing import Any, Optional

from .cpsat_solver import solve_cpsat
from .models import Guest, SeatingProblem, SeatingSolution, Table
from .relationships import DEFAULT_RELATIONSHIP_WEIGHTS, RELATIONSHIP_LABELS
from .validator import evaluate_solution, validate_hard_constraints


def _relationship_label(rel_type: str) -> str:
    return RELATIONSHIP_LABELS.get(rel_type, rel_type.replace("_", " ").title())


def _table_summary(table: Table, occupants: list[Guest], eff_capacity: int | None = None) -> dict[str, Any]:
    used_space = sum(max(1, g.space_required) for g in occupants)
    wc_used = sum(1 for g in occupants if g.wheelchair)
    cap_avail = eff_capacity if eff_capacity is not None else table.capacity
    return {
        "id": table.id,
        "name": table.name or f"Table {table.id}",
        "capacity": table.capacity,
        "reserved_seats": table.reserved_seats,
        "effective_capacity": cap_avail,
        "used_space": used_space,
        "free_space": max(0, cap_avail - used_space),
        "occupant_count": len(occupants),
        "near_heater": table.near_heater,
        "accessible": table.accessible,
        "draught_free": table.draught_free,
        "wheelchair_spots": table.wheelchair_spots,
        "wheelchair_used": wc_used,
        "distance_from_stage": table.distance_from_stage,
        "available": table.available,
        "zone": table.zone,
        "facilities": list(table.facilities),
    }


def explain_guest_seat(
    problem: SeatingProblem,
    assignments: dict[int, int],
    guest_id: int,
    solver_status: str = "UNKNOWN",
    solver_name: str = "CP-SAT",
    heater_assignments: list[int] | None = None,
) -> dict[str, Any]:
    """Generate a deterministic, verified explanation for a guest's current seat ("Why this seat?")."""
    guest_map = problem.guest_map()
    if guest_id not in guest_map:
        raise KeyError(f"Guest ID {guest_id} does not exist in this seating problem.")

    guest = guest_map[guest_id]
    table_map = problem.table_map()
    active_by_id = problem.active_guest_map()
    mv_heated_set = {int(tid) for tid in (heater_assignments or [])}

    if guest.cancelled:
        return {
            "guest_id": guest.id,
            "guest_name": guest.name,
            "status": "CANCELLED",
            "assigned_table_id": None,
            "summary": f"{guest.name} cancelled their RSVP and is excluded from the active seating plan.",
            "supported_reasons": ["Cancelled guests are excluded by hard constraint H7."],
            "hard_constraints_satisfied": [
                {
                    "code": "H7_CANCELLED_EXCLUDED",
                    "satisfied": guest.id not in assignments,
                    "detail": "Cancelled guest does not occupy an active seat.",
                }
            ],
            "epistemic_note": (
                "These facts reflect verified constraint checks on the current arrangement, "
                "not internal solver branch decisions."
            ),
        }

    assigned_tid = assignments.get(guest.id)
    if assigned_tid is None or assigned_tid not in table_map:
        from .validator import build_resource_summary_and_reasons

        unalloc_reasons, _ = build_resource_summary_and_reasons(
            problem,
            assignments,
            heater_assignments=list(mv_heated_set),
            status=solver_status,
        )
        entry = next((item for item in unalloc_reasons if item["guest_id"] == guest.id), None)
        reason_text = entry["reason"] if entry else "No valid seat was available under mandatory constraints."
        rec_text = (
            entry["recommendation"]
            if entry
            else "Increase suitable table capacity or relax strict constraints."
        )
        return {
            "guest_id": guest.id,
            "guest_name": guest.name,
            "status": "UNALLOCATED",
            "assigned_table_id": None,
            "summary": f"{guest.name} was left unallocated ({solver_name}: {solver_status}) — {reason_text}",
            "supported_reasons": [reason_text, f"Recommended fix: {rec_text}"],
            "hard_constraints_satisfied": [
                {
                    "code": "H1_UNIQUE_ALLOCATION",
                    "satisfied": False,
                    "detail": reason_text,
                }
            ],
            "epistemic_note": (
                "Mandatory safety, bay capacity, and conflict rules were preserved without relaxation; "
                "in best-possible mode, overflow guests are flagged with concrete resource recommendations."
            ),
        }

    table = table_map[assigned_tid]
    table_occupants = [
        active_by_id[gid]
        for gid, tid in sorted(assignments.items())
        if tid == assigned_tid and gid in active_by_id
    ]
    co_occupants = [g for g in table_occupants if g.id != guest.id]

    used_space = sum(max(1, g.space_required) for g in table_occupants)
    wc_used = sum(1 for g in table_occupants if g.wheelchair)

    # Hard constraint verification specific to this guest & table
    hard_checks: list[dict[str, Any]] = [
        {
            "code": "H1_UNIQUE_ALLOCATION",
            "label": "Single valid seat",
            "satisfied": True,
            "detail": f"Assigned uniquely to Table {table.id}.",
        },
        {
            "code": "H5_TABLE_AVAILABLE",
            "label": "Table open & available",
            "satisfied": table.available,
            "detail": (
                f"Table {table.id} is active ({used_space}/{table.capacity} seat-units occupied)."
                if table.available
                else f"Table {table.id} is marked unavailable."
            ),
        },
        {
            "code": "H2_TABLE_CAPACITY",
            "label": "Table capacity & reserved seats respected",
            "satisfied": used_space <= problem.effective_table_capacity(table),
            "detail": (
                f"Table {table.id} uses {used_space} of {problem.effective_table_capacity(table)} "
                f"allocatable seat-units"
                + (f" ({table.reserved_seats} reserved)." if table.reserved_seats > 0 else ".")
            ),
        },
    ]

    if guest.wheelchair:
        spots_ok = table.wheelchair_spots is None or wc_used <= table.wheelchair_spots
        acc_ok = table.accessible and spots_ok
        spots_str = (
            f" ({wc_used}/{table.wheelchair_spots} wheelchair bays used)"
            if table.wheelchair_spots is not None
            else ""
        )
        hard_checks.append(
            {
                "code": "H3_ACCESSIBILITY",
                "label": "Wheelchair accessibility",
                "satisfied": acc_ok,
                "detail": (
                    f"Table {table.id} is wheelchair-accessible{spots_str}."
                    if acc_ok
                    else f"Table {table.id} violates wheelchair accessibility requirements."
                ),
            }
        )

    if guest.grandparent:
        gp_ok = table.near_heater and table.draught_free
        hard_checks.append(
            {
                "code": "H_GRANDPARENT_COMFORT",
                "label": "Grandparent warmth & draught protection",
                "satisfied": gp_ok,
                "detail": (
                    f"Table {table.id} is near a heater and draught-free."
                    if gp_ok
                    else f"Table {table.id} lacks heater or draught-free comfort required for grandparents."
                ),
            }
        )

    if guest.locked and guest.previous_table is not None:
        lock_ok = assigned_tid == guest.previous_table
        hard_checks.append(
            {
                "code": "H6_LOCKED_SEAT",
                "label": "Locked seat honoured",
                "satisfied": lock_ok,
                "detail": (
                    f"Guest is manually locked to Table {guest.previous_table} and remained there."
                    if lock_ok
                    else f"Guest is locked to Table {guest.previous_table} but was placed at Table {assigned_tid}."
                ),
            }
        )

    # Conflicts (both legacy Guest.conflicts and graph strict_conflict edges)
    conflict_partners: list[dict[str, Any]] = []
    conflict_violations: list[dict[str, Any]] = []
    for a, b in problem.symmetric_conflicts():
        if a != guest.id and b != guest.id:
            continue
        other_id = b if a == guest.id else a
        other = active_by_id.get(other_id)
        if other is None:
            continue
        other_tid = assignments.get(other_id)
        entry = {
            "guest_id": other.id,
            "name": other.name,
            "assigned_table_id": other_tid,
        }
        if other_tid == assigned_tid:
            conflict_violations.append(entry)
        else:
            conflict_partners.append(entry)

    if conflict_partners or conflict_violations:
        hard_checks.append(
            {
                "code": "H4_STRICT_CONFLICTS",
                "label": "Interpersonal conflicts separated",
                "satisfied": len(conflict_violations) == 0,
                "detail": (
                    f"Separated from {len(conflict_partners)} declared conflicting guest(s)."
                    if not conflict_violations
                    else f"Seated with conflicting guest(s): {', '.join(c['name'] for c in conflict_violations)}."
                ),
            }
        )

    # Family grouping analysis
    family_at_table: list[dict[str, Any]] = []
    family_elsewhere: list[dict[str, Any]] = []
    if guest.family_id:
        for g in active_by_id.values():
            if g.id == guest.id or g.family_id != guest.family_id:
                continue
            gtid = assignments.get(g.id)
            info = {"guest_id": g.id, "name": g.name, "table_id": gtid}
            if gtid == assigned_tid:
                family_at_table.append(info)
            else:
                family_elsewhere.append(info)

    # Social relationships analysis
    _, rel_adj, _ = problem.resolved_relationship_graph()
    rel_scale = max(0, problem.weights.relationship_scale)
    positive_accommodated: list[dict[str, Any]] = []
    positive_missed: list[dict[str, Any]] = []
    negative_avoided: list[dict[str, Any]] = []
    negative_compromised: list[dict[str, Any]] = []

    guest_rel_reward = 0
    guest_rel_penalty = 0

    for other_id, rel in rel_adj.get(guest.id, {}).items():
        if rel.is_hard_conflict:
            continue
        other = active_by_id.get(other_id)
        if other is None:
            continue
        other_tid = assignments.get(other_id)
        same_table = other_tid == assigned_tid
        eff_w = rel.effective_objective_weight * rel_scale
        raw_w = rel.weight * rel_scale
        item = {
            "guest_id": other.id,
            "name": other.name,
            "table_id": other_tid,
            "relationship_type": rel.relationship_type,
            "label": _relationship_label(rel.relationship_type),
            "weight": raw_w,
            "effective_weight": eff_w,
            "superseded_by_family_group": rel.superseded_by_family_group,
            "group_id": rel.group_id,
        }
        if rel.weight > 0:
            if same_table:
                positive_accommodated.append(item)
                guest_rel_reward += eff_w
            else:
                positive_missed.append(item)
                guest_rel_penalty += eff_w
        elif rel.weight < 0:
            if not same_table:
                negative_avoided.append(item)
            else:
                negative_compromised.append(item)
                guest_rel_penalty += abs(eff_w)

    # Individual soft comfort & movement contributions
    weights = problem.weights
    is_heated = table.near_heater or (table.id in mv_heated_set)
    elderly_pen = weights.elderly_no_heater if (guest.elderly and not is_heated) else 0
    warm_pen = weights.warm_preference if (guest.prefers_warm and not is_heated) else 0
    vip_pen = weights.vip_distance * table.distance_from_stage if guest.vip else 0
    relocated = guest.previous_table is not None and guest.previous_table != assigned_tid
    retained = guest.previous_table is not None and guest.previous_table == assigned_tid
    movement_pen = weights.guest_movement if relocated else 0

    # Build clear, human-friendly reasons supported by the arrangement
    reasons: list[str] = []
    if guest.locked and retained:
        reasons.append(f"Seat was manually locked to Table {table.id} and honoured as a hard constraint.")
    elif retained:
        reasons.append(
            f"Retained previous assignment at Table {table.id}, avoiding a +{weights.guest_movement} relocation penalty."
        )
    elif relocated:
        reasons.append(
            f"Relocated from Table {guest.previous_table} to Table {table.id} during dynamic re-optimisation."
        )
    elif guest.is_new:
        reasons.append(f"Newly arrived guest placed into available capacity at Table {table.id}.")

    if guest.wheelchair and table.accessible:
        reasons.append(f"Table {table.id} satisfies mandatory wheelchair accessibility.")
    if guest.grandparent and is_heated and table.draught_free:
        heat_desc = "fixed heater" if table.near_heater else "assigned movable heater"
        reasons.append(f"Table {table.id} provides {heat_desc} warmth and draught protection.")
    elif (guest.elderly or guest.prefers_warm) and is_heated:
        heat_desc = "fixed heater access" if table.near_heater else "assigned movable heater coverage"
        reasons.append(f"Table {table.id} provides {heat_desc} for thermal comfort.")
    elif guest.elderly and not is_heated:
        reasons.append(
            f"Heater preference was compromised at Table {table.id} (+{elderly_pen} penalty) because heated capacity was exhausted."
        )

    if guest.family_id:
        if family_at_table and not family_elsewhere:
            reasons.append(
                f"Seated together with all {len(family_at_table)} active member(s) of family {guest.family_id} "
                f"({', '.join(m['name'] for m in family_at_table[:4])}{'…' if len(family_at_table) > 4 else ''})."
            )
        elif family_at_table and family_elsewhere:
            reasons.append(
                f"Seated with {len(family_at_table)} member(s) of family {guest.family_id}, while "
                f"{len(family_elsewhere)} member(s) sit at other table(s) due to capacity or constraint limits."
            )
        elif family_elsewhere:
            reasons.append(
                f"Seated separately from {len(family_elsewhere)} member(s) of family {guest.family_id}."
            )

    if positive_accommodated:
        names = ", ".join(
            f"{p['name']} ({p['label']})" for p in positive_accommodated[:3]
        )
        suffix = f" and {len(positive_accommodated) - 3} more" if len(positive_accommodated) > 3 else ""
        reasons.append(f"Accommodates positive social bond(s) at the same table: {names}{suffix}.")

    if negative_avoided:
        names = ", ".join(f"{n['name']} ({n['label']})" for n in negative_avoided[:3])
        reasons.append(f"Avoids negative social preference(s) by sitting separately from {names}.")

    if conflict_partners and not conflict_violations:
        names = ", ".join(c["name"] for c in conflict_partners[:3])
        reasons.append(f"Respects strict interpersonal conflict separation from {names}.")

    if not reasons:
        reasons.append(
            f"Table {table.id} had available capacity ({used_space}/{table.capacity} seats used) and violated zero constraints."
        )

    return {
        "guest_id": guest.id,
        "guest_name": guest.name,
        "status": "SEATED",
        "solver_name": solver_name,
        "solver_status": solver_status,
        "guest_profile": {
            "id": guest.id,
            "name": guest.name,
            "family_id": guest.family_id,
            "elderly": guest.elderly,
            "grandparent": guest.grandparent,
            "prefers_warm": guest.prefers_warm,
            "wheelchair": guest.wheelchair,
            "space_required": guest.space_required,
            "vip": guest.vip,
            "locked": guest.locked,
            "is_new": guest.is_new,
            "previous_table": guest.previous_table,
        },
        "assigned_table_id": table.id,
        "assigned_table": _table_summary(
            table, table_occupants, eff_capacity=problem.effective_table_capacity(table)
        ),
        "co_occupants": [
            {
                "guest_id": g.id,
                "name": g.name,
                "family_id": g.family_id,
                "elderly": g.elderly,
                "wheelchair": g.wheelchair,
                "locked": g.locked,
            }
            for g in co_occupants
        ],
        "previous_table_id": guest.previous_table,
        "relocated": relocated,
        "retained": retained,
        "hard_constraints_satisfied": hard_checks,
        "all_hard_constraints_satisfied": all(c["satisfied"] for c in hard_checks),
        "family_grouping": {
            "family_id": guest.family_id,
            "at_same_table": family_at_table,
            "at_other_tables": family_elsewhere,
            "is_split": bool(family_elsewhere),
        },
        "relationships": {
            "positive_accommodated": positive_accommodated,
            "positive_missed": positive_missed,
            "negative_avoided": negative_avoided,
            "negative_compromised": negative_compromised,
            "strict_conflicts_separated": conflict_partners,
            "strict_conflicts_violated": conflict_violations,
        },
        "comfort_and_accessibility": {
            "requires_wheelchair": guest.wheelchair,
            "table_accessible": table.accessible,
            "requires_heater_hard": guest.grandparent,
            "prefers_heater_soft": guest.elderly or guest.prefers_warm,
            "table_near_heater": table.near_heater,
            "table_draught_free": table.draught_free,
        },
        "objective_contribution": {
            "elderly_no_heater_penalty": elderly_pen,
            "warm_preference_penalty": warm_pen,
            "vip_distance_penalty": vip_pen,
            "movement_penalty": movement_pen,
            "pairwise_relationship_reward": guest_rel_reward,
            "pairwise_relationship_penalty": guest_rel_penalty,
            "direct_guest_penalty": elderly_pen + warm_pen + vip_pen + movement_pen,
        },
        "supported_reasons": reasons,
        "epistemic_note": (
            "These reasons report verified constraint and objective facts satisfied by the "
            "current arrangement. To test whether another table would be feasible or costlier, "
            "run a counterfactual comparison below."
        ),
    }


def explain_alternative_table(
    problem: SeatingProblem,
    current_assignments: dict[int, int],
    guest_id: int,
    target_table_id: int,
    mode: str = "weighted",
    time_limit_seconds: float = 3.0,
    baseline_solver_status: str = "OPTIMAL",
) -> dict[str, Any]:
    """Answer 'Why not Table T?' and run an isolated counterfactual forcing Guest `guest_id` -> `target_table_id`.

    Never mutates `problem`, `current_assignments`, or `guest.previous_table`.
    Never claims a currently full table is globally impossible without running counterfactual re-optimisation.
    """
    guest_map = problem.guest_map()
    table_map = problem.table_map()
    if guest_id not in guest_map:
        raise KeyError(f"Guest ID {guest_id} does not exist.")
    if target_table_id not in table_map:
        raise KeyError(f"Table ID {target_table_id} does not exist.")

    guest = guest_map[guest_id]
    target_table = table_map[target_table_id]
    current_tid = current_assignments.get(guest_id)
    active_by_id = problem.active_guest_map()

    if guest.cancelled:
        return {
            "guest_id": guest_id,
            "guest_name": guest.name,
            "current_table_id": None,
            "target_table_id": target_table_id,
            "classification": "INVALID_HARD_CONSTRAINT",
            "feasible": False,
            "summary": f"{guest.name} is cancelled (H7) and cannot be assigned to Table {target_table_id}.",
            "hard_blockers": ["Cancelled guests cannot occupy seats unless reinstated."],
            "displaced_guests": [],
        }

    if current_tid == target_table_id:
        return {
            "guest_id": guest_id,
            "guest_name": guest.name,
            "current_table_id": current_tid,
            "target_table_id": target_table_id,
            "classification": "ALREADY_ASSIGNED",
            "feasible": True,
            "summary": f"{guest.name} is already seated at Table {target_table_id}.",
            "hard_blockers": [],
            "displaced_guests": [],
        }

    base_viols, base_bd = evaluate_solution(problem, current_assignments)

    # 1. Check immutable local hard constraints that forbid (guest_id, target_table_id)
    #    under ANY possible rearrangement of other unlocked guests.
    hard_blockers: list[str] = []
    if not target_table.available:
        hard_blockers.append(
            f"Table {target_table_id} is marked unavailable (hard constraint H5)."
        )
    if guest.locked and guest.previous_table is not None and guest.previous_table != target_table_id:
        hard_blockers.append(
            f"{guest.name} is manually locked to Table {guest.previous_table} (hard constraint H6)."
        )
    need_space = max(1, guest.space_required)
    eff_target_cap = problem.effective_table_capacity(target_table)
    if need_space > eff_target_cap:
        hard_blockers.append(
            f"{guest.name} requires {need_space} seat-units, exceeding Table {target_table_id}'s "
            f"allocatable capacity ({eff_target_cap})."
        )
    if problem.constraints.wheelchair_accessibility and guest.wheelchair and (
        not target_table.accessible
        or (target_table.wheelchair_spots is not None and target_table.wheelchair_spots <= 0)
    ):
        hard_blockers.append(
            f"{guest.name} requires wheelchair access, and Table {target_table_id} is not accessible (hard constraint H3)."
        )
    if problem.constraints.grandparent_comfort and guest.grandparent and (
        not target_table.near_heater or not target_table.draught_free
    ):
        hard_blockers.append(
            f"{guest.name} is a grandparent requiring heater warmth and draught-free seating, which Table {target_table_id} lacks."
        )
    for comp in problem.mandatory_grouping_components():
        if guest_id in comp:
            for mid in comp:
                if mid != guest_id:
                    other = active_by_id.get(mid)
                    if other and other.locked and other.previous_table != target_table_id:
                        hard_blockers.append(
                            f"{guest.name} must sit with locked guest {other.name} (#{other.id}) at Table {other.previous_table}."
                        )

    conflict_ids = {
        (b if a == guest_id else a)
        for a, b in problem.symmetric_conflicts()
        if a == guest_id or b == guest_id
    }
    for cid in sorted(conflict_ids):
        other = active_by_id.get(cid)
        if other and other.locked and other.previous_table == target_table_id:
            hard_blockers.append(
                f"Conflicting guest {other.name} (#{other.id}) is locked to Table {target_table_id} (H4 + H6)."
            )

    if hard_blockers:
        return {
            "guest_id": guest_id,
            "guest_name": guest.name,
            "current_table_id": current_tid,
            "target_table_id": target_table_id,
            "classification": "INVALID_HARD_CONSTRAINT",
            "feasible": False,
            "can_move_without_relocating_others": False,
            "counterfactual_solver_status": "INFEASIBLE",
            "baseline_solver_status": baseline_solver_status,
            "summary": (
                f"Table {target_table_id} is immediately invalid for {guest.name} due to "
                f"{len(hard_blockers)} hard constraint(s)."
            ),
            "hard_blockers": hard_blockers,
            "local_observations": hard_blockers,
            "displaced_guests": [],
            "comparison_caveat": None,
        }

    # 2. Inspect current occupancy at Table T (without falsely claiming fullness is globally impossible!)
    target_occupants = [
        active_by_id[gid]
        for gid, tid in sorted(current_assignments.items())
        if tid == target_table_id and gid in active_by_id
    ]
    used_space = sum(max(1, g.space_required) for g in target_occupants)
    free_space = eff_target_cap - used_space
    wc_used = sum(1 for g in target_occupants if g.wheelchair)
    wc_free = (
        (target_table.wheelchair_spots - wc_used)
        if target_table.wheelchair_spots is not None
        else free_space
    )
    current_conflicts_at_target = [g for g in target_occupants if g.id in conflict_ids]

    local_observations: list[str] = []
    if free_space < need_space:
        local_observations.append(
            f"Table {target_table_id} currently has {free_space} free seat-unit(s) ({used_space}/{eff_target_cap} allocatable used), "
            f"so seating {guest.name} there requires relocating at least one current occupant."
        )
    if guest.wheelchair and wc_free < 1:
        local_observations.append(
            f"All wheelchair bays at Table {target_table_id} are currently occupied; another wheelchair user must relocate."
        )
    if current_conflicts_at_target:
        c_names = ", ".join(g.name for g in current_conflicts_at_target)
        local_observations.append(
            f"Conflicting guest(s) ({c_names}) currently sit at Table {target_table_id} and would need to move."
        )

    can_direct_move = (
        free_space >= need_space
        and (not guest.wheelchair or wc_free >= 1)
        and len(current_conflicts_at_target) == 0
    )
    direct_move_delta: Optional[dict[str, Any]] = None
    if can_direct_move:
        direct_assignments = dict(current_assignments)
        direct_assignments[guest_id] = target_table_id
        d_viols, d_bd = evaluate_solution(problem, direct_assignments)
        if not d_viols:
            direct_move_delta = {
                "total_penalty": d_bd.total_penalty,
                "delta_total_penalty": d_bd.total_penalty - base_bd.total_penalty,
                "delta_guests_moved": d_bd.guests_moved - base_bd.guests_moved,
                "delta_family_splits": d_bd.family_splits - base_bd.family_splits,
                "delta_relationship_score": d_bd.relationship_score - base_bd.relationship_score,
                "delta_elderly_no_heater": (
                    d_bd.elderly_without_heater - base_bd.elderly_without_heater
                ),
            }
        else:
            can_direct_move = False

    # 3. Run isolated counterfactual optimisation on a deep copy of `problem`
    isolated_problem = copy.deepcopy(problem)
    cf_sol: SeatingSolution = solve_cpsat(
        isolated_problem,
        time_limit_seconds=time_limit_seconds,
        mode=mode,
        forced_assignments={guest_id: target_table_id},
    )

    if not cf_sol.feasible:
        if cf_sol.status == "INFEASIBLE":
            classification = "INFEASIBLE_EVEN_WITH_REOPTIMISATION"
            summary = (
                f"Even after allowing CP-SAT to re-optimise every unlocked guest, placing "
                f"{guest.name} at Table {target_table_id} is mathematically INFEASIBLE."
            )
        else:
            classification = "UNRESOLVED_TIMEOUT"
            summary = (
                f"Counterfactual solve reached the {time_limit_seconds:.1f}s time limit with status "
                f"{cf_sol.status}; feasibility was neither proven nor disproven."
            )
        return {
            "guest_id": guest_id,
            "guest_name": guest.name,
            "current_table_id": current_tid,
            "target_table_id": target_table_id,
            "classification": classification,
            "feasible": False,
            "can_move_without_relocating_others": False,
            "counterfactual_solver_status": cf_sol.status,
            "baseline_solver_status": baseline_solver_status,
            "solve_time_ms": round(cf_sol.solve_time_ms, 2),
            "summary": summary,
            "hard_blockers": [d.message for d in cf_sol.diagnostics],
            "local_observations": local_observations,
            "displaced_guests": [],
            "comparison_caveat": (
                None
                if cf_sol.status == "INFEASIBLE"
                else "Solver hit time limit before completing counterfactual search."
            ),
        }

    # If a 0-displacement direct move exists and achieves at least as good an objective as CP-SAT's
    # re-optimised arrangement (e.g. tied optimum where CP-SAT picked a symmetric permutation),
    # prefer the zero-disruption direct assignment so we don't report gratuitous symmetry swaps!
    cf_assignments = dict(cf_sol.assignments)
    cf_bd = cf_sol.breakdown
    if can_direct_move and direct_move_delta is not None:
        direct_assigns = dict(current_assignments)
        direct_assigns[guest_id] = target_table_id
        d_viols, d_bd = evaluate_solution(problem, direct_assigns)
        if not d_viols:
            if mode == "lexicographic":
                direct_key = (d_bd.guests_moved, d_bd.total_penalty)
                cf_key = (cf_bd.guests_moved, cf_bd.total_penalty)
            else:
                direct_key = (d_bd.total_penalty, d_bd.guests_moved)
                cf_key = (cf_bd.total_penalty, cf_bd.guests_moved)
            if direct_key <= cf_key:
                cf_assignments = direct_assigns
                cf_bd = d_bd

    displaced_guests: list[dict[str, Any]] = []
    for gid, g_obj in sorted(active_by_id.items()):
        if gid == guest_id:
            continue
        old_t = current_assignments.get(gid)
        new_t = cf_assignments.get(gid)
        if old_t != new_t:
            displaced_guests.append(
                {
                    "guest_id": gid,
                    "name": g_obj.name,
                    "family_id": g_obj.family_id,
                    "from_table": old_t,
                    "to_table": new_t,
                }
            )

    delta_penalty = cf_bd.total_penalty - base_bd.total_penalty
    delta_moved = cf_bd.guests_moved - base_bd.guests_moved
    delta_splits = cf_bd.family_splits - base_bd.family_splits
    delta_rel_score = cf_bd.relationship_score - base_bd.relationship_score
    delta_cold_elderly = cf_bd.elderly_without_heater - base_bd.elderly_without_heater

    if mode == "lexicographic":
        is_worse = (cf_bd.guests_moved, cf_bd.total_penalty) > (
            base_bd.guests_moved,
            base_bd.total_penalty,
        )
        is_equal = (cf_bd.guests_moved, cf_bd.total_penalty) == (
            base_bd.guests_moved,
            base_bd.total_penalty,
        )
    else:
        is_worse = delta_penalty > 0
        is_equal = delta_penalty == 0

    if can_direct_move and len(displaced_guests) == 0:
        if is_worse:
            classification = "POSSIBLE_WITHOUT_MOVING_OTHERS"
            summary = (
                f"{guest.name} can move directly into an open seat at Table {target_table_id} "
                f"without displacing anyone else, but total penalty increases by +{delta_penalty}."
            )
        elif is_equal:
            classification = "EQUALLY_GOOD_ALTERNATIVE"
            summary = (
                f"{guest.name} can sit at Table {target_table_id} without displacing any other guest "
                f"and with the exact same total objective ({cf_bd.total_penalty})."
            )
        else:
            classification = "POSSIBLE_WITHOUT_MOVING_OTHERS"
            summary = (
                f"{guest.name} can move directly to Table {target_table_id} with zero other guests moved "
                f"and change total penalty by {delta_penalty}."
            )
    else:
        if is_worse:
            classification = "FEASIBLE_WORSE_OBJECTIVE"
            summary = (
                f"Seating {guest.name} at Table {target_table_id} is feasible (re-arranging "
                f"{len(displaced_guests)} other guest(s)), but worsens total penalty by +{delta_penalty}."
            )
        elif is_equal:
            classification = "EQUALLY_GOOD_ALTERNATIVE"
            summary = (
                f"Seating {guest.name} at Table {target_table_id} is feasible with an equal objective "
                f"score ({cf_bd.total_penalty}), requiring {len(displaced_guests)} other guest adjustment(s)."
            )
        else:
            classification = "FEASIBLE_BETTER_INCUMBENT"
            summary = (
                f"Seating {guest.name} at Table {target_table_id} is feasible and reduces penalty by "
                f"{abs(delta_penalty)} compared to the inspected baseline (which was not globally optimal)."
            )

    both_optimal = baseline_solver_status == "OPTIMAL" and cf_sol.status == "OPTIMAL" and not base_viols
    caveat = (
        None
        if both_optimal
        else (
            f"Comparison caveat: baseline status is {baseline_solver_status} and counterfactual "
            f"status is {cf_sol.status}; objective differences reflect best solutions found within "
            f"the time limit rather than two proven global optima."
        )
    )

    return {
        "guest_id": guest_id,
        "guest_name": guest.name,
        "current_table_id": current_tid,
        "target_table_id": target_table_id,
        "classification": classification,
        "feasible": True,
        "can_move_without_relocating_others": can_direct_move,
        "direct_move_delta": direct_move_delta,
        "counterfactual_solver_status": cf_sol.status,
        "baseline_solver_status": baseline_solver_status,
        "solve_time_ms": round(cf_sol.solve_time_ms, 2),
        "summary": summary,
        "hard_blockers": [],
        "local_observations": local_observations,
        "deltas": {
            "baseline_total_penalty": base_bd.total_penalty,
            "counterfactual_total_penalty": cf_bd.total_penalty,
            "delta_total_penalty": delta_penalty,
            "baseline_guests_moved": base_bd.guests_moved,
            "counterfactual_guests_moved": cf_bd.guests_moved,
            "delta_guests_moved": delta_moved,
            "other_guests_displaced_from_current": len(displaced_guests),
            "delta_family_splits": delta_splits,
            "delta_relationship_score": delta_rel_score,
            "delta_elderly_without_heater": delta_cold_elderly,
        },
        "displaced_guests": displaced_guests,
        "counterfactual_breakdown": cf_bd.__dict__,
        "counterfactual_assignments": {
            str(k): v for k, v in sorted(cf_assignments.items())
        },
        "comparison_caveat": caveat,
    }


def explain_relocated_guest(
    problem: SeatingProblem,
    current_assignments: dict[int, int],
    guest_id: int,
    mode: str = "lexicographic",
    time_limit_seconds: float = 3.0,
    baseline_solver_status: str = "OPTIMAL",
) -> dict[str, Any]:
    """Explain 'Why was this guest moved?' for a relocated guest using structural checks + stay-put counterfactual."""
    guest_map = problem.guest_map()
    if guest_id not in guest_map:
        raise KeyError(f"Guest ID {guest_id} does not exist.")

    guest = guest_map[guest_id]
    current_tid = current_assignments.get(guest_id)
    prev_tid = guest.previous_table

    if prev_tid is None:
        return {
            "guest_id": guest_id,
            "guest_name": guest.name,
            "was_relocated": False,
            "previous_table_id": None,
            "current_table_id": current_tid,
            "move_necessity": "NOT_RELOCATED",
            "summary": f"{guest.name} had no previous table assignment (new or initial seating).",
            "triggers": [],
        }

    if current_tid == prev_tid:
        return {
            "guest_id": guest_id,
            "guest_name": guest.name,
            "was_relocated": False,
            "previous_table_id": prev_tid,
            "current_table_id": current_tid,
            "move_necessity": "RETAINED",
            "summary": f"{guest.name} remained at their previous Table {prev_tid}.",
            "triggers": [],
        }

    table_map = problem.table_map()
    prev_table = table_map.get(prev_tid)
    active_by_id = problem.active_guest_map()
    triggers: list[str] = []

    if prev_table is None or not prev_table.available:
        triggers.append(f"Previous Table {prev_tid} became unavailable (hard constraint H5).")
    else:
        if guest.wheelchair and (
            not prev_table.accessible
            or (prev_table.wheelchair_spots is not None and prev_table.wheelchair_spots <= 0)
        ):
            triggers.append(
                f"Previous Table {prev_tid} does not satisfy mandatory wheelchair accessibility (H3)."
            )
        if guest.grandparent and (not prev_table.near_heater or not prev_table.draught_free):
            triggers.append(
                f"Previous Table {prev_tid} lacks mandatory heater/draught-free protection for grandparents."
            )

        now_at_prev = [
            active_by_id[gid]
            for gid, tid in sorted(current_assignments.items())
            if tid == prev_tid and gid in active_by_id
        ]
        new_arrivals_at_prev = [g for g in now_at_prev if g.is_new or g.previous_table is None]
        wheelchair_at_prev = [g for g in now_at_prev if g.wheelchair]
        conflict_ids = {
            (b if a == guest_id else a)
            for a, b in problem.symmetric_conflicts()
            if a == guest_id or b == guest_id
        }
        conflicts_at_prev = [g for g in now_at_prev if g.id in conflict_ids]
        used_prev = sum(max(1, g.space_required) for g in now_at_prev)

        if conflicts_at_prev:
            triggers.append(
                f"Conflicting guest(s) ({', '.join(g.name for g in conflicts_at_prev)}) were assigned to Table {prev_tid}."
            )
        if new_arrivals_at_prev:
            triggers.append(
                f"{len(new_arrivals_at_prev)} newly arrived guest(s) ({', '.join(g.name for g in new_arrivals_at_prev[:3])}) "
                f"needed compatible seating at Table {prev_tid}."
            )
        if prev_table.accessible and wheelchair_at_prev and not guest.wheelchair:
            triggers.append(
                f"Table {prev_tid} is wheelchair-accessible and now accommodates wheelchair user(s) "
                f"({', '.join(g.name for g in wheelchair_at_prev)})."
            )
        if used_prev + max(1, guest.space_required) > prev_table.capacity:
            triggers.append(
                f"Table {prev_tid} is at {used_prev}/{prev_table.capacity} seat capacity in the updated plan."
            )

    # Run stay-put counterfactual: force guest_id to remain at prev_tid
    stay_cf = explain_alternative_table(
        problem=problem,
        current_assignments=current_assignments,
        guest_id=guest_id,
        target_table_id=prev_tid,
        mode=mode,
        time_limit_seconds=time_limit_seconds,
        baseline_solver_status=baseline_solver_status,
    )

    cf_class = stay_cf["classification"]
    if cf_class in ("INVALID_HARD_CONSTRAINT", "INFEASIBLE_EVEN_WITH_REOPTIMISATION"):
        necessity = "MATHEMATICALLY_MANDATORY_MOVE"
        summary = (
            f"Relocating {guest.name} from Table {prev_tid} to Table {current_tid} was mathematically "
            f"mandatory: keeping them at Table {prev_tid} renders the seating problem INFEASIBLE."
        )
    elif cf_class == "UNRESOLVED_TIMEOUT":
        necessity = "UNRESOLVED_WITHIN_TIME_LIMIT"
        summary = (
            f"{guest.name} moved from Table {prev_tid} to Table {current_tid}. "
            f"The stay-put counterfactual timed out ({time_limit_seconds:.1f}s), so strict mathematical "
            f"necessity is unverified."
        )
    elif cf_class == "FEASIBLE_WORSE_OBJECTIVE" or (
        cf_class == "POSSIBLE_WITHOUT_MOVING_OTHERS"
        and stay_cf.get("deltas", {}).get("delta_total_penalty", 0) > 0
    ):
        deltas = stay_cf["deltas"]
        necessity = "OPTIMISATION_TRADEOFF_MOVE"
        reasons_parts: list[str] = []
        if deltas["delta_guests_moved"] > 0:
            reasons_parts.append(f"+{deltas['delta_guests_moved']} net guest relocation(s)")
        if deltas["delta_family_splits"] > 0:
            reasons_parts.append(f"+{deltas['delta_family_splits']} extra family split(s)")
        if deltas["delta_relationship_score"] < 0:
            reasons_parts.append(f"{deltas['delta_relationship_score']} relationship score drop")
        if deltas["delta_elderly_without_heater"] > 0:
            reasons_parts.append(f"+{deltas['delta_elderly_without_heater']} elderly guest(s) without heater")
        tradeoff_detail = (
            ", ".join(reasons_parts)
            if reasons_parts
            else f"+{deltas['delta_total_penalty']} higher total penalty"
        )
        summary = (
            f"Keeping {guest.name} at Table {prev_tid} is feasible, so this move was an optimisation "
            f"trade-off (not a hard impossibility): staying at Table {prev_tid} would incur {tradeoff_detail}."
        )
    elif cf_class == "EQUALLY_GOOD_ALTERNATIVE":
        necessity = "ALTERNATIVE_OPTIMUM_MOVE"
        summary = (
            f"Keeping {guest.name} at Table {prev_tid} is equally optimal under the current objective "
            f"(requiring {len(stay_cf.get('displaced_guests', []))} other adjustment(s)); "
            f"the solver chose one of multiple tied optima."
        )
    else:
        necessity = "SUBOPTIMAL_BASELINE_MOVE"
        summary = (
            f"Keeping {guest.name} at Table {prev_tid} is feasible and achieves a lower or equal penalty "
            f"than the inspected non-optimal baseline arrangement."
        )

    if not triggers:
        triggers.append(
            f"Re-optimisation shifted {guest.name} from Table {prev_tid} to Table {current_tid} to balance global constraints and preferences."
        )

    return {
        "guest_id": guest_id,
        "guest_name": guest.name,
        "was_relocated": True,
        "previous_table_id": prev_tid,
        "current_table_id": current_tid,
        "move_necessity": necessity,
        "proven_mandatory": necessity == "MATHEMATICALLY_MANDATORY_MOVE",
        "summary": summary,
        "triggers": triggers,
        "stay_at_previous_table_counterfactual": stay_cf,
    }


def build_relationship_graph_payload(
    problem: SeatingProblem,
    assignments: Optional[dict[int, int]] = None,
) -> dict[str, Any]:
    """Serialize the sparse social relationship graph and optional live compatibility metrics for the UI."""
    active_by_id = problem.active_guest_map()
    resolved_rels, rel_adj, _ = problem.resolved_relationship_graph()
    type_weights = {**DEFAULT_RELATIONSHIP_WEIGHTS, **problem.relationship_type_weights}
    rel_scale = max(0, problem.weights.relationship_scale)

    nodes = []
    for gid, g in sorted(active_by_id.items()):
        tid = assignments.get(gid) if assignments else None
        nodes.append(
            {
                "id": g.id,
                "name": g.name,
                "family_id": g.family_id,
                "elderly": g.elderly,
                "grandparent": g.grandparent,
                "wheelchair": g.wheelchair,
                "vip": g.vip,
                "locked": g.locked,
                "is_new": g.is_new,
                "previous_table": g.previous_table,
                "table_id": tid,
                "degree": len(rel_adj.get(gid, [])),
            }
        )

    # Include legacy Guest.conflicts that were not already declared as explicit relationship edges
    explicit_pairs = {(r.guest_a, r.guest_b) for r in resolved_rels}
    edges = []
    for r in resolved_rels:
        ta = assignments.get(r.guest_a) if assignments else None
        tb = assignments.get(r.guest_b) if assignments else None
        same_table = (ta is not None and ta == tb) if assignments else None
        if r.is_hard_conflict:
            satisfied = (ta != tb) if (assignments and ta is not None and tb is not None) else None
        elif r.weight > 0:
            satisfied = same_table
        elif r.weight < 0:
            satisfied = (not same_table) if same_table is not None else None
        else:
            satisfied = True if assignments else None

        edges.append(
            {
                "guest_a": r.guest_a,
                "guest_b": r.guest_b,
                "guest_a_name": active_by_id[r.guest_a].name,
                "guest_b_name": active_by_id[r.guest_b].name,
                "relationship_type": r.relationship_type,
                "label": _relationship_label(r.relationship_type),
                "weight": r.weight * rel_scale if not r.is_hard_conflict else None,
                "raw_weight": r.weight if not r.is_hard_conflict else None,
                "effective_objective_weight": r.effective_objective_weight * rel_scale,
                "is_hard_conflict": r.is_hard_conflict,
                "superseded_by_family_group": r.superseded_by_family_group,
                "source": r.source,
                "group_id": r.group_id,
                "same_table": same_table,
                "satisfied": satisfied,
            }
        )

    for a, b in problem.symmetric_conflicts():
        if (a, b) in explicit_pairs:
            continue
        ta = assignments.get(a) if assignments else None
        tb = assignments.get(b) if assignments else None
        edges.append(
            {
                "guest_a": a,
                "guest_b": b,
                "guest_a_name": active_by_id[a].name,
                "guest_b_name": active_by_id[b].name,
                "relationship_type": "strict_conflict",
                "label": "Strict Conflict (Guest List)",
                "weight": None,
                "raw_weight": None,
                "effective_objective_weight": 0,
                "is_hard_conflict": True,
                "superseded_by_family_group": False,
                "source": "guest_conflicts",
                "group_id": None,
                "same_table": (ta == tb) if (assignments and ta is not None and tb is not None) else None,
                "satisfied": (ta != tb) if (assignments and ta is not None and tb is not None) else None,
            }
        )

    metrics = None
    if assignments is not None:
        _, bd = evaluate_solution(problem, assignments)
        metrics = {
            "relationship_score": bd.relationship_score,
            "relationship_penalty": bd.relationship_penalty,
            "positive_relationships_satisfied": bd.positive_relationships_satisfied,
            "positive_relationships_total": bd.positive_relationships_total,
            "negative_relationships_avoided": bd.negative_relationships_avoided,
            "negative_relationships_violated": bd.negative_relationships_violated,
            "negative_relationships_total": bd.negative_relationships_total,
            "strict_conflicts_respected": bd.strict_conflicts_respected,
            "strict_conflicts_total": bd.strict_conflicts_total,
            "family_splits": bd.family_splits,
        }

    n_nodes = len(nodes)
    max_possible_edges = n_nodes * (n_nodes - 1) // 2
    return {
        "nodes": nodes,
        "edges": edges,
        "groups": [g.to_dict() for g in problem.relationship_groups],
        "type_weights": type_weights,
        "relationship_labels": dict(RELATIONSHIP_LABELS),
        "graph_stats": {
            "active_guests": n_nodes,
            "sparse_edges": len(edges),
            "max_dense_edges": max_possible_edges,
            "density": round(len(edges) / max(1, max_possible_edges), 4) if n_nodes > 1 else 0.0,
        },
        "metrics": metrics,
    }
