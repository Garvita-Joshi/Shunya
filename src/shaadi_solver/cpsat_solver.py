"""Google OR-Tools CP-SAT constraint optimisation solver for Shaadi Seating Solver."""

from __future__ import annotations

from collections import defaultdict
import time
from ortools.sat.python import cp_model

from .greedy_solver import _select_greedy_movable_heaters, repair_elderly_heater_swaps, solve_greedy
from .models import DiagnosticIssue, Guest, SeatingProblem, SeatingSolution
from .validator import (
    analyze_resource_shortages,
    build_resource_summary_and_reasons,
    evaluate_solution,
    validate_and_diagnose,
)


def _compute_optimality_gap(obj_val: float, obj_bound: float) -> float:
    """Compute non-negative relative optimality gap |obj - bound| / max(1, |obj|)."""
    diff = abs(obj_val - obj_bound)
    if diff < 1e-9:
        return 0.0
    return diff / max(1.0, abs(obj_val))


def _non_solution_diagnostic(status_code: int, status_name: str, time_limit: float) -> DiagnosticIssue:
    if status_code == cp_model.INFEASIBLE:
        return DiagnosticIssue(
            code="SOLVER_INFEASIBLE",
            message=(
                "CP-SAT proved that no valid seating arrangement satisfies all hard "
                "constraints simultaneously (capacity, accessibility, conflicts, locks, and availability)."
            ),
            suggestion=(
                "Increase table capacity, add an accessible table, reopen an unavailable table, "
                "relax a conflict, or unlock pinned guests."
            ),
        )
    if status_code == cp_model.UNKNOWN:
        return DiagnosticIssue(
            code="SOLVER_TIMEOUT",
            message=(
                f"CP-SAT reached the {time_limit:.1f}s time limit without finding a "
                f"solution or proving infeasibility (status: UNKNOWN)."
            ),
            suggestion="Increase the solver time limit or simplify the constraint set.",
        )
    return DiagnosticIssue(
        code="SOLVER_ERROR",
        message=f"CP-SAT terminated with non-solution status: {status_name}.",
        suggestion="Check the input model for invalid parameters.",
    )


def _build_warm_start_assignments(
    problem: SeatingProblem,
    forced_assignments: dict[int, int] | None = None,
    allocation_mode: str = "best_possible",
    rescue_cold_elderly: bool = False,
) -> dict[int, int] | None:
    """Construct a fast, hard-constraint-valid initial assignment for CP-SAT warm-starting.

    Uses a family-cohesive, state-aware best-fit heuristic (~10 ms on 400 guests) that:
    1. Preserves forced pins, locked guests, and previously-seated guests when valid.
    2. Places remaining families as intact blocks onto eligible tables without wasting scarce
       accessible/heater capacity on groups that do not need it.
    3. Falls back to individual placement and then `solve_greedy` if needed.

    In `best_possible` mode, safely allows partial placements when capacity or accessible bays
    are exhausted while keeping every seated guest 100% hard-constraint compliant.
    """
    active_guests = problem.active_guests()
    avail_tables = problem.available_tables()
    if not active_guests or not avail_tables:
        return {} if (allocation_mode == "best_possible" and not forced_assignments) else None
    if problem.mandatory_grouping_components() or any(
        r.enforcement == "hard" for r in problem.active_diplomacy_rules()
    ):
        # Let solve_greedy's atomic mandatory-group & hard-diplomacy placement handle cleanly
        greedy_sol = solve_greedy(
            problem,
            allocation_mode=allocation_mode,
            rescue_cold_elderly=rescue_cold_elderly,
        )
        if not forced_assignments and greedy_sol.feasible and not greedy_sol.hard_violations:
            return greedy_sol.assignments
        return None

    cfg = problem.constraints
    table_by_id = {t.id: t for t in avail_tables}
    remaining_cap = {t.id: problem.effective_table_capacity(t) for t in avail_tables}
    remaining_wc = {
        t.id: (t.wheelchair_spots if t.wheelchair_spots is not None else t.capacity)
        for t in avail_tables
    }
    table_facs = {t.id: set(t.facilities) for t in avail_tables}
    table_occ: dict[int, set[int]] = {t.id: set() for t in avail_tables}
    conflict_adj: dict[int, set[int]] = defaultdict(set)
    for a, b in problem.symmetric_conflicts():
        conflict_adj[a].add(b)
        conflict_adj[b].add(a)

    _, rel_adj, _ = problem.resolved_relationship_graph()
    rel_scale = max(0, problem.weights.relationship_scale)

    families = problem.families()
    family_tables: dict[str, set[int]] = defaultdict(set)
    assignments: dict[int, int] = {}

    open_tables = [t for t in avail_tables if remaining_cap[t.id] > 0]

    def _prune_open_table(tid: int) -> None:
        if remaining_cap[tid] <= 0:
            open_tables[:] = [t for t in open_tables if t.id != tid]

    def _assign(g: Guest, tid: int) -> None:
        assignments[g.id] = tid
        remaining_cap[tid] -= max(1, g.space_required)
        if g.wheelchair:
            remaining_wc[tid] -= 1
        table_occ[tid].add(g.id)
        if g.family_id in families:
            family_tables[g.family_id].add(tid)
        if remaining_cap[tid] <= 0:
            _prune_open_table(tid)

    is_best_possible = allocation_mode == "best_possible"
    mv_avail = max(0, int(getattr(problem.event_config, "available_movable_heaters", 0) or 0))
    per_unit = max(1, int(getattr(problem.event_config, "heater_tables_per_unit", 1) or 1))
    max_mv_tables = mv_avail * per_unit
    reserved_mv_tables: set[int] = set()

    def _can_place_guest(g: Guest, tid: int) -> bool:
        t = table_by_id.get(tid)
        if t is None:
            return False
        need = max(1, g.space_required)
        if remaining_cap[tid] < need:
            return False
        if g.wheelchair and cfg.wheelchair_accessibility and (
            not t.accessible or remaining_wc[tid] <= 0
        ):
            return False
        if g.has_mandatory_draught_free(cfg) and not t.draught_free:
            return False
        if g.has_mandatory_warmth(cfg):
            can_heat = t.near_heater or t.id in reserved_mv_tables or (
                getattr(t, "movable_heater_eligible", True) and len(reserved_mv_tables) < max_mv_tables
            )
            if not can_heat:
                return False
        if conflict_adj[g.id] & table_occ[tid]:
            return False
        return True

    def _reserve_mv_if_needed(g: Guest, tid: int) -> None:
        t = table_by_id.get(tid)
        if t and not t.near_heater and g.has_mandatory_warmth(cfg):
            reserved_mv_tables.add(tid)

    # 0. Counterfactual forced assignments first
    if forced_assignments:
        guest_by_id = {g.id: g for g in active_guests}
        for gid, forced_tid in forced_assignments.items():
            g = guest_by_id.get(gid)
            if g is None:
                return None
            if g.locked and g.previous_table is not None and g.previous_table != forced_tid:
                return None
            if not _can_place_guest(g, forced_tid):
                return None
            _assign(g, forced_tid)
            _reserve_mv_if_needed(g, forced_tid)

    # 1. Locked active guests first
    if cfg.locked_assignments:
        for g in active_guests:
            if g.id in assignments:
                continue
            if g.locked and g.previous_table is not None:
                if not _can_place_guest(g, g.previous_table):
                    return None
                _assign(g, g.previous_table)
                _reserve_mv_if_needed(g, g.previous_table)

    # 2. Keep previously-seated unlocked guests at their previous table when valid
    for g in active_guests:
        if g.id in assignments or g.previous_table is None:
            continue
        if _can_place_guest(g, g.previous_table):
            _assign(g, g.previous_table)
            _reserve_mv_if_needed(g, g.previous_table)

    # 3. Group remaining unassigned guests into family blocks (and solos)
    fam_groups: dict[str, list[Guest]] = defaultdict(list)
    solos: list[list[Guest]] = []
    for g in active_guests:
        if g.id in assignments:
            continue
        if g.family_id in families:
            fam_groups[g.family_id].append(g)
        else:
            solos.append([g])

    blocks = list(fam_groups.values()) + solos

    bg_prox_map = problem.guest_bride_groom_proximity_map()
    fam_prox_map = problem.guest_family_proximity_map()
    known_eld_adj: dict[int, set[int]] = defaultdict(set)
    for a, b in problem.known_elderly_pairs():
        known_eld_adj[a].add(b)
        known_eld_adj[b].add(a)

    def _block_priority(grp: list[Guest]) -> tuple[int, int, int, int, int, int, int, int]:
        has_wc = any(g.wheelchair for g in grp)
        has_mand_warm = any(g.has_mandatory_warmth(cfg) or g.has_mandatory_draught_free(cfg) for g in grp)
        has_eld = any(g.elderly or g.grandparent for g in grp)
        max_bg = max((bg_prox_map.get(g.id, 0) for g in grp), default=0)
        max_fam = max((fam_prox_map.get(g.id, 0) for g in grp), default=0)
        conf_deg = sum(len(conflict_adj[g.id]) for g in grp)
        return (
            0 if has_wc else 1,
            0 if has_mand_warm else 1,
            0 if has_eld else 1,
            -(max_bg if has_eld else 0),
            -max_fam,
            -len(grp),
            -conf_deg,
            grp[0].id,
        )

    blocks.sort(key=_block_priority)
    weights = problem.weights
    unplaced: list[Guest] = []

    for grp in blocks:
        need_space = sum(max(1, g.space_required) for g in grp)
        need_wc = sum(1 for g in grp if g.wheelchair)
        need_mand_warm = any(g.has_mandatory_warmth(cfg) for g in grp)
        need_mand_draught = any(g.has_mandatory_draught_free(cfg) for g in grp)
        need_warm = any(g.needs_warmth() for g in grp)
        grp_ids = {g.id for g in grp}
        has_internal_conflict = any(bool(conflict_adj[g.id] & grp_ids) for g in grp)

        fam_id = grp[0].family_id if grp[0].family_id in families else None
        existing_fam_tids = family_tables[fam_id] if fam_id else set()

        best_tid: int | None = None
        best_score: tuple[int, int, int, int, int] | None = None

        if not has_internal_conflict:
            for t in open_tables:
                if remaining_cap[t.id] < need_space:
                    continue
                if need_wc > 0 and (not t.accessible or remaining_wc[t.id] < need_wc):
                    continue
                if need_mand_draught and not t.draught_free:
                    continue
                if need_mand_warm and not (
                    t.near_heater
                    or t.id in reserved_mv_tables
                    or (getattr(t, "movable_heater_eligible", True) and len(reserved_mv_tables) < max_mv_tables)
                ):
                    continue
                if any(conflict_adj[g.id] & table_occ[t.id] for g in grp):
                    continue

                pen = 0
                if fam_id and cfg.family_grouping and existing_fam_tids and t.id not in existing_fam_tids:
                    pen += weights.family_split
                for g in grp:
                    if cfg.comfort_preferences:
                        if g.elderly and not t.near_heater:
                            pen += weights.elderly_no_heater
                        if g.prefers_warm and not t.near_heater:
                            pen += weights.warm_preference
                        if weights.comfort_facility > 0:
                            for pref in g.comfort_preferences:
                                if pref not in ("heater", "draught_free") and pref not in table_facs[t.id]:
                                    pen += weights.comfort_facility
                    if cfg.vip_stage_proximity and weights.vip_distance > 0:
                        eff_vip = g.vip_priority if g.vip_priority > 0 else (1 if g.vip else 0)
                        if eff_vip > 0:
                            pen += weights.vip_distance * eff_vip * t.distance_from_stage
                    if cfg.relationship_compatibility and rel_scale > 0 and g.id in rel_adj:
                        for other_id, rel in rel_adj[g.id].items():
                            if rel.is_hard_conflict or other_id not in assignments:
                                continue
                            eff_w = rel.effective_objective_weight * rel_scale
                            if eff_w > 0 and assignments[other_id] != t.id:
                                pen += eff_w
                            elif eff_w < 0 and assignments[other_id] == t.id:
                                pen += abs(eff_w)

                waste_acc = 1 if (t.accessible and need_wc == 0) else 0
                waste_heat = 1 if (t.near_heater and not need_warm) else 0
                rem_after = remaining_cap[t.id] - need_space
                score = (pen, waste_acc, waste_heat, rem_after, t.id)
                if best_score is None or score < best_score:
                    best_score = score
                    best_tid = t.id
                    if pen == 0 and waste_acc == 0 and waste_heat == 0 and rem_after == 0:
                        break

        if best_tid is not None:
            for g in grp:
                _assign(g, best_tid)
                _reserve_mv_if_needed(g, best_tid)
        else:
            unplaced.extend(grp)

    # 4. Individual fallback for any guests whose family block did not fit together
    #    Prioritise wheelchair -> elderly (bride/groom proximity) -> family proximity.
    unplaced.sort(
        key=lambda g: (
            0 if g.wheelchair else 1,
            0 if (g.has_mandatory_warmth(cfg) or g.has_mandatory_draught_free(cfg)) else 1,
            0 if (g.elderly or g.grandparent) else 1,
            -(bg_prox_map.get(g.id, 0) if (g.elderly or g.grandparent) else 0),
            -fam_prox_map.get(g.id, 0),
            -len(conflict_adj[g.id]),
            g.id,
        )
    )
    failed_block_heuristic = False
    for g in unplaced:
        fam_id = g.family_id if g.family_id in families else None
        existing_fam_tids = family_tables[fam_id] if fam_id else set()
        need = max(1, g.space_required)
        best_tid = None
        best_score_ind: tuple[int, int, int] | None = None

        for t in open_tables:
            if not _can_place_guest(g, t.id):
                continue
            pen = 0
            if fam_id and cfg.family_grouping and existing_fam_tids and t.id not in existing_fam_tids:
                pen += weights.family_split
            if cfg.comfort_preferences:
                if g.elderly and not t.near_heater:
                    pen += weights.elderly_no_heater
                if g.prefers_warm and not t.near_heater:
                    pen += weights.warm_preference
                if weights.comfort_facility > 0:
                    for pref in g.comfort_preferences:
                        if pref not in ("heater", "draught_free") and pref not in table_facs[t.id]:
                            pen += weights.comfort_facility
            if cfg.vip_stage_proximity and weights.vip_distance > 0:
                eff_vip = g.vip_priority if g.vip_priority > 0 else (1 if g.vip else 0)
                if eff_vip > 0:
                    pen += weights.vip_distance * eff_vip * t.distance_from_stage
            if cfg.relationship_compatibility and rel_scale > 0 and g.id in rel_adj:
                for other_id, rel in rel_adj[g.id].items():
                    if rel.is_hard_conflict or other_id not in assignments:
                        continue
                    eff_w = rel.effective_objective_weight * rel_scale
                    if eff_w > 0 and assignments[other_id] != t.id:
                        pen += eff_w
                    elif eff_w < 0 and assignments[other_id] == t.id:
                        pen += abs(eff_w)
            score_ind = (pen, remaining_cap[t.id] - need, t.id)
            if best_score_ind is None or score_ind < best_score_ind:
                best_score_ind = score_ind
                best_tid = t.id
                if pen == 0 and remaining_cap[t.id] == need:
                    break

        if best_tid is None:
            if is_best_possible:
                continue
            failed_block_heuristic = True
            break
        _assign(g, best_tid)
        _reserve_mv_if_needed(g, best_tid)

    if not failed_block_heuristic and (is_best_possible or len(assignments) == len(active_guests)):
        preserve_prev = bool(
            not rescue_cold_elderly
            and cfg.minimum_movement
            and any(g.previous_table is not None for g in active_guests)
            and getattr(problem.event_config, "optimisation_mode", "weighted") == "lexicographic"
        )
        mv_heaters = _select_greedy_movable_heaters(problem, assignments)
        assignments = repair_elderly_heater_swaps(
            problem,
            assignments,
            heater_assignments=mv_heaters,
            forced_assignments=forced_assignments,
            preserve_previous_tables=preserve_prev,
        )
        mv_heaters = _select_greedy_movable_heaters(problem, assignments)
        violations, _ = evaluate_solution(
            problem,
            assignments,
            heater_assignments=mv_heaters,
            allow_partial=is_best_possible,
        )
        if not violations:
            return assignments

    # 5. Secondary fallback to standard Greedy baseline (only when no counterfactual pins)
    if not forced_assignments:
        greedy_sol = solve_greedy(
            problem,
            allocation_mode=allocation_mode,
            rescue_cold_elderly=rescue_cold_elderly,
        )
        if greedy_sol.feasible and not greedy_sol.hard_violations:
            return greedy_sol.assignments
    return None


MONOLITHIC_VAR_LIMIT = 22_000
LNS_MAX_TABLES = 28
ZONE_TARGET_TABLES = 28


def _count_mandatory_moves(problem: SeatingProblem) -> int:
    """Count previously seated active guests whose previous_table is no longer eligible."""
    avail_by_id = {t.id: t for t in problem.available_tables()}
    mandatory = 0
    for g in problem.active_guests():
        if g.previous_table is None:
            continue
        t = avail_by_id.get(g.previous_table)
        if t is None:
            mandatory += 1
            continue
        if g.wheelchair and (
            not t.accessible or (t.wheelchair_spots is not None and t.wheelchair_spots <= 0)
        ):
            mandatory += 1
            continue
        if g.grandparent and (not t.near_heater or not t.draught_free):
            mandatory += 1
            continue
    return mandatory


def _lns_cpsat_polish(
    problem: SeatingProblem,
    assignments: dict[int, int],
    mode: str,
    num_workers: int,
    deadline: float,
    forced_assignments: dict[int, int] | None = None,
    allocation_mode: str = "best_possible",
    rescue_cold_elderly: bool = False,
) -> dict[int, int]:
    """Refine a large-scale assignment via exact CP-SAT Large Neighborhood Search (LNS).

    Selects hotspot tables (split families, cold elderly/warm, moved guests, far VIPs)
    paired with complementary tables (free seats, heaters, accessible tables) in bounded
    batches (<= LNS_MAX_TABLES), solves each batch exactly with CP-SAT, and commits
    strictly improving globally valid solutions.
    """
    is_best_possible = allocation_mode == "best_possible"
    best_assignments = dict(assignments)
    best_heaters = _select_greedy_movable_heaters(problem, best_assignments)
    best_viols, best_bd = evaluate_solution(
        problem,
        best_assignments,
        heater_assignments=best_heaters,
        allow_partial=is_best_possible,
    )
    if best_viols:
        return best_assignments

    active_guests = problem.active_guests()
    avail_tables = problem.available_tables()
    table_by_id = {t.id: t for t in avail_tables}
    weights = problem.weights

    def _is_better(cand_assignments: dict[int, int], cand_bd) -> bool:
        def _rank(assn: dict[int, int], bd) -> tuple[int, ...]:
            if mode == "lexicographic":
                if rescue_cold_elderly:
                    return (
                        -len(assn),
                        bd.wheelchair_unallocated,
                        bd.elderly_without_heater,
                        bd.grandparents_without_warm,
                        bd.guests_moved,
                        bd.family_splits,
                        bd.total_penalty,
                    )
                return (
                    -len(assn),
                    bd.wheelchair_unallocated,
                    bd.guests_moved,
                    bd.elderly_without_heater,
                    bd.grandparents_without_warm,
                    bd.family_splits,
                    bd.total_penalty,
                )
            return (
                -len(assn),
                bd.wheelchair_unallocated,
                bd.elderly_without_heater,
                bd.grandparents_without_warm,
                bd.family_splits,
                bd.total_penalty,
            )

        return _rank(cand_assignments, cand_bd) < _rank(best_assignments, best_bd)

    # Up to 3 polish passes over hotspot batches while time remains
    for _pass in range(3):
        if time.perf_counter() >= deadline or best_bd.total_penalty == 0:
            break

        # Build occupancy & space usage per table
        by_table: dict[int, list[Guest]] = {t.id: [] for t in avail_tables}
        used_space: dict[int, int] = {t.id: 0 for t in avail_tables}
        for g in active_guests:
            tid = best_assignments.get(g.id)
            if tid in by_table:
                by_table[tid].append(g)
                used_space[tid] += max(1, g.space_required)

        # Identify hotspot tables that contribute to current penalty
        hotspot_tids: list[int] = []
        hotspot_seen: set[int] = set()

        def _add_hotspot(tid: int) -> None:
            if tid in table_by_id and tid not in hotspot_seen:
                hotspot_seen.add(tid)
                hotspot_tids.append(tid)

        # Split families
        if weights.family_split > 0:
            for _fid, mids in problem.families().items():
                f_tids = {best_assignments[mid] for mid in mids if mid in best_assignments}
                if len(f_tids) > 1:
                    for tid in sorted(f_tids):
                        _add_hotspot(tid)

        # Cold elderly / warm pref / moved / far VIP
        need_heater_partner = False
        need_acc_partner = False
        for g in active_guests:
            tid = best_assignments.get(g.id)
            if tid not in table_by_id:
                continue
            t = table_by_id[tid]
            if weights.elderly_no_heater > 0 and g.elderly and not t.near_heater:
                _add_hotspot(tid)
                need_heater_partner = True
            if weights.warm_preference > 0 and g.prefers_warm and not t.near_heater:
                _add_hotspot(tid)
                need_heater_partner = True
            if g.previous_table is not None and g.previous_table != tid:
                _add_hotspot(tid)
                if g.previous_table in table_by_id:
                    _add_hotspot(g.previous_table)
                if g.wheelchair:
                    need_acc_partner = True
            if weights.vip_distance > 0 and g.vip and t.distance_from_stage > 1:
                _add_hotspot(tid)

        # Social relationship hotspots (split positive bonds or co-seated dislikes)
        if weights.relationship_scale > 0:
            resolved_rels, _, _ = problem.resolved_relationship_graph()
            for rel in resolved_rels:
                if rel.is_hard_conflict or rel.effective_objective_weight == 0:
                    continue
                ta = best_assignments.get(rel.guest_a)
                tb = best_assignments.get(rel.guest_b)
                if ta is None or tb is None:
                    continue
                if rel.effective_objective_weight > 0 and ta != tb:
                    _add_hotspot(ta)
                    _add_hotspot(tb)
                elif rel.effective_objective_weight < 0 and ta == tb:
                    _add_hotspot(ta)

        # Diplomacy rule hotspots (tables involved in unmet diplomacy rules)
        active_dip_rules = problem.active_diplomacy_rules()
        if active_dip_rules and best_bd.diplomacy_penalty > 0:
            zone_map_lns = problem.venue_zone_buckets()
            for rule in active_dip_rules:
                src = problem.resolve_diplomacy_selector(
                    rule.source_family_id, rule.source_group, rule.source_guest_ids
                )
                tgt = problem.resolve_diplomacy_selector(
                    rule.target_family_id, rule.target_group, rule.target_guest_ids
                )
                members = sorted(set(src) | set(tgt))
                if not members:
                    continue
                if rule.rule_type == "must_sit_together":
                    used_t = {best_assignments[g] for g in members if g in best_assignments}
                    if len(used_t) > 1:
                        for tid in sorted(used_t):
                            _add_hotspot(tid)
                elif rule.rule_type == "must_stay_separate" and src and tgt:
                    src_t = {best_assignments[a] for a in src if a in best_assignments}
                    tgt_t = {best_assignments[b] for b in tgt if b in best_assignments}
                    for tid in sorted(src_t & tgt_t):
                        _add_hotspot(tid)
                elif rule.rule_type in ("prefer_proximity", "keep_distance") and src and tgt:
                    src_z = {zone_map_lns.get(best_assignments[a]) for a in src if a in best_assignments}
                    tgt_z = {zone_map_lns.get(best_assignments[b]) for b in tgt if b in best_assignments}
                    is_unmet = (src_z != tgt_z) if rule.rule_type == "prefer_proximity" else bool(src_z & tgt_z)
                    if is_unmet:
                        for gid in members:
                            tid = best_assignments.get(gid)
                            if tid is not None:
                                _add_hotspot(tid)
                elif rule.rule_type == "vip_protocol":
                    vip_m = src or tgt
                    for gid in vip_m:
                        tid = best_assignments.get(gid)
                        if tid is not None:
                            _add_hotspot(tid)
                    if rule.pinned_table_id is not None and rule.pinned_table_id in table_by_id:
                        _add_hotspot(rule.pinned_table_id)
                    elif rule.target_zones:
                        tz_l = {z.lower() for z in rule.target_zones}
                        for t_cand in avail_tables:
                            if (t_cand.zone or "").strip().lower() in tz_l or zone_map_lns.get(t_cand.id, "") in tz_l:
                                _add_hotspot(t_cand.id)
                                break
                    else:
                        for t_cand in avail_tables:
                            if t_cand.distance_from_stage <= 1:
                                _add_hotspot(t_cand.id)
                                break

        if not hotspot_tids:
            break

        # Gather helpful partner tables (tables with spare space, heaters, or accessibility)
        partner_tids: list[int] = []
        for t in avail_tables:
            if t.id in hotspot_seen:
                continue
            free = problem.effective_table_capacity(t) - used_space[t.id]
            if free > 0 or (need_heater_partner and t.near_heater) or (need_acc_partner and t.accessible):
                partner_tids.append(t.id)
        # Prioritize tables that directly help resolve current hotspots (heaters/accessible/free space)
        partner_tids.sort(
            key=lambda tid: (
                0 if (need_acc_partner and table_by_id[tid].accessible) else 1,
                0 if (need_heater_partner and table_by_id[tid].near_heater) else 1,
                -(problem.effective_table_capacity(table_by_id[tid]) - used_space[tid]),
                tid,
            )
        )

        # Process hotspot tables in batches of up to LNS_MAX_TABLES
        improved_in_pass = False
        batch_hotspot_cap = max(8, LNS_MAX_TABLES - 8)
        for offset in range(0, len(hotspot_tids), batch_hotspot_cap):
            remaining = deadline - time.perf_counter()
            if remaining < 0.4:
                break

            batch_tids = list(hotspot_tids[offset : offset + batch_hotspot_cap])
            batch_set = set(batch_tids)
            for ptid in partner_tids:
                if len(batch_tids) >= LNS_MAX_TABLES:
                    break
                if ptid not in batch_set:
                    batch_tids.append(ptid)
                    batch_set.add(ptid)

            sub_tables = [table_by_id[tid] for tid in batch_tids]
            sub_guests: list[Guest] = []
            for tid in batch_tids:
                sub_guests.extend(by_table[tid])

            if not sub_guests or len(sub_guests) * len(sub_tables) > MONOLITHIC_VAR_LIMIT:
                continue

            sub_guest_ids = {g.id for g in sub_guests}
            sub_rels = [
                r
                for r in problem.relationships
                if r.guest_a in sub_guest_ids and r.guest_b in sub_guest_ids
            ]
            sub_groups = [
                grp
                for grp in problem.relationship_groups
                if any(mid in sub_guest_ids for mid in grp.member_ids)
            ]
            sub_dip_rules = []
            for r in problem.active_diplomacy_rules():
                r_src = set(problem.resolve_diplomacy_selector(r.source_family_id, r.source_group, r.source_guest_ids))
                r_tgt = set(problem.resolve_diplomacy_selector(r.target_family_id, r.target_group, r.target_guest_ids))
                r_all = r_src | r_tgt
                if r.rule_type == "vip_protocol":
                    if r_all & sub_guest_ids:
                        sub_dip_rules.append(r)
                elif r_all and r_all.issubset(sub_guest_ids):
                    sub_dip_rules.append(r)
            sub_forced = (
                {gid: tid for gid, tid in forced_assignments.items() if gid in sub_guest_ids}
                if forced_assignments
                else None
            )
            sub_problem = SeatingProblem(
                name=f"{problem.name} [LNS]",
                guests=sub_guests,
                tables=sub_tables,
                weights=weights,
                relationships=sub_rels,
                relationship_groups=sub_groups,
                relationship_type_weights=dict(problem.relationship_type_weights),
                event_config=problem.event_config,
                constraints=problem.constraints,
                diplomacy_rules=sub_dip_rules,
            )
            sub_limit = min(remaining, 2.5)
            sub_sol = solve_cpsat(
                sub_problem,
                time_limit_seconds=sub_limit,
                num_workers=num_workers,
                mode=mode,
                forced_assignments=sub_forced,
                _allow_decompose=False,
                allocation_mode="strict",
                _prioritize_comfort=True,
                rescue_cold_elderly=rescue_cold_elderly,
            )
            if not sub_sol.feasible:
                continue

            cand_assignments = dict(best_assignments)
            cand_assignments.update(sub_sol.assignments)
            cand_heaters = _select_greedy_movable_heaters(problem, cand_assignments)
            cand_viols, cand_bd = evaluate_solution(
                problem,
                cand_assignments,
                heater_assignments=cand_heaters,
                allow_partial=is_best_possible,
            )
            if not cand_viols and _is_better(cand_assignments, cand_bd):
                best_assignments = cand_assignments
                best_bd = cand_bd
                improved_in_pass = True
                # Refresh per-table maps for next batch in this pass
                for tid in batch_tids:
                    by_table[tid] = []
                    used_space[tid] = 0
                for g in sub_guests:
                    ntid = best_assignments[g.id]
                    by_table[ntid].append(g)
                    used_space[ntid] += max(1, g.space_required)

        if not improved_in_pass:
            break

    return best_assignments


def _solve_by_venue_zones(
    problem: SeatingProblem,
    mode: str,
    num_workers: int,
    deadline: float,
    forced_assignments: dict[int, int] | None = None,
) -> dict[int, int] | None:
    """Partition a huge venue into balanced banquet zones and solve each zone with exact CP-SAT."""
    active_guests = problem.active_guests()
    avail_tables = problem.available_tables()
    if not avail_tables:
        return None

    num_zones = max(2, (len(avail_tables) + ZONE_TARGET_TABLES - 1) // ZONE_TARGET_TABLES)

    # Sort tables by scarcity class so round-robin distribution balances every zone
    sorted_tables = sorted(
        avail_tables,
        key=lambda t: (
            0 if (t.accessible and t.near_heater and t.draught_free) else
            1 if t.accessible else
            2 if (t.near_heater and t.draught_free) else
            3 if t.near_heater else 4,
            -t.capacity,
            t.id,
        ),
    )
    zone_tables: list[list] = [[] for _ in range(num_zones)]
    table_to_zone: dict[int, int] = {}
    for idx, t in enumerate(sorted_tables):
        z = idx % num_zones
        zone_tables[z].append(t)
        table_to_zone[t.id] = z

    zone_cap = [sum(problem.effective_table_capacity(t) for t in zt) for zt in zone_tables]
    zone_acc = [
        sum(
            problem.effective_table_capacity(t)
            for t in zt
            if t.accessible and (t.wheelchair_spots is None or t.wheelchair_spots > 0)
        )
        for zt in zone_tables
    ]
    zone_wc_spots = [
        sum(
            (t.wheelchair_spots if t.wheelchair_spots is not None else problem.effective_table_capacity(t))
            for t in zt
            if t.accessible
        )
        for zt in zone_tables
    ]
    zone_gp = [
        sum(problem.effective_table_capacity(t) for t in zt if t.near_heater and t.draught_free)
        for zt in zone_tables
    ]
    zone_heat = [sum(problem.effective_table_capacity(t) for t in zt if t.near_heater) for zt in zone_tables]

    zone_guests: list[list[Guest]] = [[] for _ in range(num_zones)]
    assigned_guest_ids: set[int] = set()

    def _add_guest_to_zone(g: Guest, z: int) -> None:
        zone_guests[z].append(g)
        assigned_guest_ids.add(g.id)
        need = max(1, g.space_required)
        zone_cap[z] -= need
        if g.wheelchair:
            zone_acc[z] -= need
            zone_wc_spots[z] -= 1
        if g.grandparent:
            zone_gp[z] -= need
        if g.elderly or g.grandparent or g.prefers_warm:
            zone_heat[z] -= need

    # 1. Pin forced, locked, and previously-seated guests whose target table is available to that table's zone
    for g in active_guests:
        if forced_assignments and g.id in forced_assignments:
            ftid = forced_assignments[g.id]
            if ftid not in table_to_zone:
                return None
            _add_guest_to_zone(g, table_to_zone[ftid])
            continue
        if g.previous_table is not None and g.previous_table in table_to_zone:
            z = table_to_zone[g.previous_table]
            _add_guest_to_zone(g, z)

    # 2. Assign remaining guests in family blocks to zones with best remaining capacity headroom
    fam_groups: dict[str, list[Guest]] = defaultdict(list)
    solos: list[list[Guest]] = []
    for g in active_guests:
        if g.id in assigned_guest_ids:
            continue
        if g.family_id:
            fam_groups[g.family_id].append(g)
        else:
            solos.append([g])

    blocks = list(fam_groups.values()) + solos
    blocks.sort(
        key=lambda grp: (
            0 if any(g.wheelchair for g in grp) else 1,
            0 if any(g.grandparent for g in grp) else 1,
            0 if any(g.elderly or g.prefers_warm for g in grp) else 1,
            -len(grp),
            grp[0].id,
        )
    )

    for grp in blocks:
        need_space = sum(max(1, g.space_required) for g in grp)
        need_wc = sum(1 for g in grp if g.wheelchair)
        need_wc_space = sum(max(1, g.space_required) for g in grp if g.wheelchair)
        need_gp_space = sum(max(1, g.space_required) for g in grp if g.grandparent)
        need_warm = any(g.elderly or g.grandparent or g.prefers_warm for g in grp)

        candidates = [
            z
            for z in range(num_zones)
            if zone_cap[z] >= need_space
            and zone_acc[z] >= need_wc_space
            and zone_wc_spots[z] >= need_wc
            and zone_gp[z] >= need_gp_space
        ]
        if not candidates:
            # Place guests individually across zones if whole block didn't fit
            for g in grp:
                g_need = max(1, g.space_required)
                g_cands = [
                    z
                    for z in range(num_zones)
                    if zone_cap[z] >= g_need
                    and (not g.wheelchair or (zone_acc[z] >= g_need and zone_wc_spots[z] >= 1))
                    and (not g.grandparent or zone_gp[z] >= g_need)
                ]
                if not g_cands:
                    return None
                best_z = max(g_cands, key=lambda z: (zone_cap[z], zone_heat[z]))
                _add_guest_to_zone(g, best_z)
            continue

        best_z = max(
            candidates,
            key=lambda z: (
                zone_heat[z] if need_warm else 0,
                zone_cap[z],
            ),
        )
        for g in grp:
            _add_guest_to_zone(g, best_z)

    # 3. Solve each zone independently with exact CP-SAT
    merged_assignments: dict[int, int] = {}
    for z in range(num_zones):
        if not zone_guests[z]:
            continue
        remaining = deadline - time.perf_counter()
        if remaining < 0.2:
            return None
        zones_left = max(1, num_zones - z)
        z_limit = max(0.5, remaining / zones_left)
        z_guest_ids = {g.id for g in zone_guests[z]}
        z_rels = [
            r
            for r in problem.relationships
            if r.guest_a in z_guest_ids and r.guest_b in z_guest_ids
        ]
        z_groups = [
            grp
            for grp in problem.relationship_groups
            if any(mid in z_guest_ids for mid in grp.member_ids)
        ]
        z_dip_rules = []
        for r in problem.active_diplomacy_rules():
            r_src = set(problem.resolve_diplomacy_selector(r.source_family_id, r.source_group, r.source_guest_ids))
            r_tgt = set(problem.resolve_diplomacy_selector(r.target_family_id, r.target_group, r.target_guest_ids))
            r_all = r_src | r_tgt
            if r_all and r_all.issubset(z_guest_ids):
                z_dip_rules.append(r)
        z_forced = (
            {gid: tid for gid, tid in forced_assignments.items() if gid in z_guest_ids}
            if forced_assignments
            else None
        )
        z_problem = SeatingProblem(
            name=f"{problem.name} [Zone {z + 1}/{num_zones}]",
            guests=zone_guests[z],
            tables=zone_tables[z],
            weights=problem.weights,
            relationships=z_rels,
            relationship_groups=z_groups,
            relationship_type_weights=dict(problem.relationship_type_weights),
            event_config=problem.event_config,
            constraints=problem.constraints,
            diplomacy_rules=z_dip_rules,
        )
        z_sol = solve_cpsat(
            z_problem,
            time_limit_seconds=z_limit,
            num_workers=num_workers,
            mode=mode,
            forced_assignments=z_forced,
            _allow_decompose=False,
            allocation_mode="strict",
        )
        if not z_sol.feasible:
            return None
        merged_assignments.update(z_sol.assignments)

    viols, _ = evaluate_solution(problem, merged_assignments, allow_partial=False)
    return merged_assignments if not viols else None


def _solve_cpsat_large_scale(
    problem: SeatingProblem,
    time_limit_seconds: float,
    num_workers: int,
    mode: str,
    start: float,
    forced_assignments: dict[int, int] | None = None,
    allocation_mode: str = "best_possible",
    warnings: list[DiagnosticIssue] | None = None,
    rescue_cold_elderly: bool = False,
) -> SeatingSolution:
    """Scalable CP-SAT solver for mega-scale weddings (500 to 10,000+ guests).

    Combines:
    1. Fast family-cohesive, state-aware warm start (~20-150 ms for 2,000+ guests).
    2. Exact optimality certification when total_penalty reaches the global lower bound.
    3. Exact CP-SAT Large Neighborhood Search (LNS) over hotspot table batches.
    4. Balanced venue-zone CP-SAT decomposition fallback when tight swaps are needed.
    5. Graceful partial best-possible allocation when physical resources are short.
    """
    is_best_possible = allocation_mode == "best_possible"
    deadline = start + time_limit_seconds
    mandatory_moves = _count_mandatory_moves(problem)
    has_previous_seating = any(g.previous_table is not None for g in problem.active_guests())
    weights = problem.weights
    lower_bound = float(mandatory_moves * weights.guest_movement) if has_previous_seating else 0.0

    # Step 1: Fast global constructive solution
    assignments = _build_warm_start_assignments(
        problem,
        forced_assignments=forced_assignments,
        allocation_mode=allocation_mode,
        rescue_cold_elderly=rescue_cold_elderly,
    )

    # Step 2: If constructive heuristic could not place everyone (e.g., tight swaps in strict mode),
    # fall back to balanced venue-zone CP-SAT decomposition.
    if assignments is None:
        assignments = _solve_by_venue_zones(
            problem, mode, num_workers, deadline, forced_assignments=forced_assignments
        )

    if assignments is None:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return SeatingSolution(
            solver_name="CP-SAT",
            status="UNKNOWN",
            feasible=False,
            allocation_mode=allocation_mode,
            allocation_status="unresolved",
            assignments={},
            solve_time_ms=elapsed_ms,
            diagnostics=[
                DiagnosticIssue(
                    code="SOLVER_TIMEOUT",
                    message=(
                        f"Large-scale CP-SAT could not find a feasible arrangement within "
                        f"{time_limit_seconds:.1f}s for {len(problem.active_guests())} guests."
                    ),
                    suggestion="Increase the time limit, add buffer seats/tables, or relax tight constraints.",
                )
            ],
            warnings=list(warnings or []),
            optimisation_mode=mode,
            movement_stage_status="UNKNOWN" if mode == "lexicographic" else None,
            proven_minimum_movement=False,
        )

    heater_assignments = _select_greedy_movable_heaters(problem, assignments)

    # Step 3: Refine with exact CP-SAT LNS over hotspot batches (and preserve elderly heater priority)
    if mode != "lexicographic" or rescue_cold_elderly:
        assignments = repair_elderly_heater_swaps(
            problem,
            assignments,
            heater_assignments=heater_assignments,
            forced_assignments=forced_assignments,
            preserve_previous_tables=False,
        )
        heater_assignments = _select_greedy_movable_heaters(problem, assignments)

    violations, breakdown = evaluate_solution(
        problem,
        assignments,
        heater_assignments=heater_assignments,
        allow_partial=is_best_possible,
    )
    if not violations and float(breakdown.total_penalty) > lower_bound:
        if time.perf_counter() < deadline - 0.5:
            assignments = _lns_cpsat_polish(
                problem,
                assignments,
                mode,
                num_workers,
                deadline,
                forced_assignments=forced_assignments,
                allocation_mode=allocation_mode,
                rescue_cold_elderly=rescue_cold_elderly,
            )
            heater_assignments = _select_greedy_movable_heaters(problem, assignments)
            if mode != "lexicographic" or rescue_cold_elderly:
                assignments = repair_elderly_heater_swaps(
                    problem,
                    assignments,
                    heater_assignments=heater_assignments,
                    forced_assignments=forced_assignments,
                    preserve_previous_tables=False,
                )
                heater_assignments = _select_greedy_movable_heaters(problem, assignments)
            violations, breakdown = evaluate_solution(
                problem,
                assignments,
                heater_assignments=heater_assignments,
                allow_partial=is_best_possible,
            )

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    obj_val = float(breakdown.total_penalty)
    obj_bound = min(obj_val, lower_bound)
    proven_min_move = (
        breakdown.guests_moved == mandatory_moves if has_previous_seating else True
    )
    is_partial = breakdown.unallocated_count > 0
    is_globally_optimal = len(violations) == 0 and (not is_partial) and abs(obj_val - obj_bound) < 1e-9
    status = "OPTIMAL" if is_globally_optimal else ("FEASIBLE" if len(violations) == 0 else "INVALID")
    alloc_status = "invalid" if violations else ("partial" if is_partial else "complete")

    unalloc_list, res_summary = build_resource_summary_and_reasons(
        problem,
        assignments,
        heater_assignments=heater_assignments,
        status=status,
    )
    all_warnings = list(warnings or [])
    if is_partial and len(violations) == 0:
        all_warnings.append(
            DiagnosticIssue(
                code="PARTIAL_ALLOCATION",
                severity="warning",
                message=(
                    f"Best-possible large-scale solver safely seated {len(assignments)}/{len(problem.active_guests())} guests; "
                    f"{breakdown.unallocated_count} guest(s) await suitable capacity."
                ),
                suggestion="Review unallocated guest reasons and capacity recommendations.",
            )
        )

    return SeatingSolution(
        solver_name="CP-SAT",
        status=status,
        feasible=len(violations) == 0,
        allocation_mode=allocation_mode,
        allocation_status=alloc_status,
        assignments=assignments,
        heater_assignments=heater_assignments,
        unallocated_guests=unalloc_list,
        resource_summary=res_summary,
        solve_time_ms=elapsed_ms,
        breakdown=breakdown,
        hard_violations=violations,
        warnings=all_warnings,
        objective_value=obj_val,
        objective_bound=round(obj_bound, 4),
        optimality_gap=_compute_optimality_gap(obj_val, obj_bound),
        optimisation_mode=mode,
        movement_stage_status=(
            ("OPTIMAL" if proven_min_move else "FEASIBLE") if mode == "lexicographic" else None
        ),
        proven_minimum_movement=proven_min_move,
    )


def solve_cpsat(
    problem: SeatingProblem,
    time_limit_seconds: float = 10.0,
    num_workers: int = 4,
    mode: str = "weighted",
    forced_assignments: dict[int, int] | None = None,
    _allow_decompose: bool = True,
    allocation_mode: str | None = None,
    _prioritize_comfort: bool = False,
    rescue_cold_elderly: bool = False,
) -> SeatingSolution:
    """Solve the wedding seating problem using Google OR-Tools CP-SAT.

    Supports two optimisation modes (`weighted`, `lexicographic`) and two allocation modes:
    - `best_possible` (default): Graceful degradation using explicit `unalloc` variables so
      wheelchair bay, heated seat, or capacity shortages yield the highest safe partial
      arrangement without ever violating mandatory safety, lock, or conflict rules.
    - `strict`: All active guests must be allocated or INFEASIBLE is returned.

    Optional `forced_assignments` pins `{guest_id: table_id}` directly as hard constraints
    for isolated counterfactual simulation without altering `guest.previous_table`.
    """
    start = time.perf_counter()
    if mode not in ("weighted", "lexicographic"):
        raise ValueError(f"Unsupported optimisation mode: {mode}")

    eff_mode = (allocation_mode or problem.event_config.allocation_mode or "best_possible").strip().lower()
    if eff_mode not in ("best_possible", "strict"):
        eff_mode = "best_possible"
    is_best_possible = eff_mode == "best_possible"

    # Fast pre-solve diagnostics for fatal structural infeasibilities vs recoverable shortages
    issues = validate_and_diagnose(problem, allocation_mode=eff_mode)
    warnings = analyze_resource_shortages(problem) if is_best_possible else []
    if issues:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return SeatingSolution(
            solver_name="CP-SAT",
            status="INFEASIBLE",
            feasible=False,
            allocation_mode=eff_mode,
            allocation_status="infeasible",
            assignments={},
            solve_time_ms=elapsed_ms,
            diagnostics=issues,
            warnings=warnings,
            optimisation_mode=mode,
        )

    active_guests = problem.active_guests()
    avail_tables = problem.available_tables()

    if not active_guests:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        _, breakdown = evaluate_solution(problem, {}, allow_partial=is_best_possible)
        return SeatingSolution(
            solver_name="CP-SAT",
            status="OPTIMAL",
            feasible=True,
            allocation_mode=eff_mode,
            allocation_status="complete",
            assignments={},
            solve_time_ms=elapsed_ms,
            breakdown=breakdown,
            warnings=warnings,
            objective_value=0.0,
            objective_bound=0.0,
            optimality_gap=0.0,
            optimisation_mode=mode,
            movement_stage_status="OPTIMAL" if mode == "lexicographic" else None,
            proven_minimum_movement=True,
        )

    if not avail_tables:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        if not is_best_possible:
            return SeatingSolution(
                solver_name="CP-SAT",
                status="INFEASIBLE",
                feasible=False,
                allocation_mode=eff_mode,
                allocation_status="infeasible",
                assignments={},
                solve_time_ms=elapsed_ms,
                diagnostics=[
                    DiagnosticIssue(
                        code="NO_TABLES_AVAILABLE",
                        message="There are no available tables to seat any active guests.",
                        suggestion="Add at least one available table or reopen an unavailable table.",
                    )
                ],
                optimisation_mode=mode,
            )
        _, breakdown = evaluate_solution(problem, {}, allow_partial=True)
        unalloc_list, res_summary = build_resource_summary_and_reasons(
            problem, {}, heater_assignments=[], status="OPTIMAL"
        )
        return SeatingSolution(
            solver_name="CP-SAT",
            status="OPTIMAL",
            feasible=True,
            allocation_mode=eff_mode,
            allocation_status="partial",
            assignments={},
            heater_assignments=[],
            unallocated_guests=unalloc_list,
            resource_summary=res_summary,
            solve_time_ms=elapsed_ms,
            breakdown=breakdown,
            warnings=warnings,
            objective_value=float(breakdown.total_penalty),
            objective_bound=float(breakdown.total_penalty),
            optimality_gap=0.0,
            optimisation_mode=mode,
            movement_stage_status="OPTIMAL" if mode == "lexicographic" else None,
            proven_minimum_movement=True,
        )

    mv_avail = max(0, int(getattr(problem.event_config, "available_movable_heaters", 0) or 0))
    per_unit = max(1, int(getattr(problem.event_config, "heater_tables_per_unit", 1) or 1))

    # Pre-check any counterfactual forced assignments against active guests, locks, and safety rules
    if forced_assignments:
        active_by_id = problem.active_guest_map()
        avail_by_id = {t.id: t for t in avail_tables}
        for fgid, ftid in forced_assignments.items():
            g_obj = active_by_id.get(fgid)
            if g_obj is None:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return SeatingSolution(
                    solver_name="CP-SAT",
                    status="INFEASIBLE",
                    feasible=False,
                    allocation_mode=eff_mode,
                    allocation_status="infeasible",
                    assignments={},
                    solve_time_ms=elapsed_ms,
                    diagnostics=[
                        DiagnosticIssue(
                            code="FORCED_GUEST_INACTIVE",
                            message=f"Guest {fgid} is inactive or unknown and cannot be forced to Table {ftid}.",
                            suggestion="Choose an active seated guest for counterfactual simulation.",
                        )
                    ],
                    optimisation_mode=mode,
                )
            t_obj = avail_by_id.get(ftid)
            if t_obj is None:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return SeatingSolution(
                    solver_name="CP-SAT",
                    status="INFEASIBLE",
                    feasible=False,
                    allocation_mode=eff_mode,
                    allocation_status="infeasible",
                    assignments={},
                    solve_time_ms=elapsed_ms,
                    diagnostics=[
                        DiagnosticIssue(
                            code="FORCED_TABLE_UNAVAILABLE",
                            message=f"Table {ftid} is unavailable or does not exist.",
                            suggestion="Reopen the table or pick an available alternative table.",
                        )
                    ],
                    optimisation_mode=mode,
                )
            if g_obj.locked and g_obj.previous_table is not None and g_obj.previous_table != ftid:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return SeatingSolution(
                    solver_name="CP-SAT",
                    status="INFEASIBLE",
                    feasible=False,
                    allocation_mode=eff_mode,
                    allocation_status="infeasible",
                    assignments={},
                    solve_time_ms=elapsed_ms,
                    diagnostics=[
                        DiagnosticIssue(
                            code="FORCED_CONFLICTS_WITH_LOCK",
                            message=(
                                f"Guest {g_obj.name} (#{fgid}) is locked to Table {g_obj.previous_table} "
                                f"and cannot be moved to Table {ftid} while locked."
                            ),
                            suggestion=f"Unlock Guest #{fgid} before assigning them to Table {ftid}.",
                        )
                    ],
                    optimisation_mode=mode,
                )
            eff_t_cap = problem.effective_table_capacity(t_obj)
            if max(1, g_obj.space_required) > eff_t_cap:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return SeatingSolution(
                    solver_name="CP-SAT",
                    status="INFEASIBLE",
                    feasible=False,
                    allocation_mode=eff_mode,
                    allocation_status="infeasible",
                    assignments={},
                    solve_time_ms=elapsed_ms,
                    diagnostics=[
                        DiagnosticIssue(
                            code="FORCED_CAPACITY_EXCEEDED",
                            message=(
                                f"Guest {g_obj.name} (#{fgid}) requires {g_obj.space_required} seat-units, "
                                f"exceeding Table {ftid} allocatable capacity ({eff_t_cap})."
                            ),
                            suggestion="Select a table with sufficient allocatable capacity.",
                        )
                    ],
                    optimisation_mode=mode,
                )
            if problem.constraints.wheelchair_accessibility and g_obj.wheelchair and (
                not t_obj.accessible
                or (t_obj.wheelchair_spots is not None and t_obj.wheelchair_spots <= 0)
            ):
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return SeatingSolution(
                    solver_name="CP-SAT",
                    status="INFEASIBLE",
                    feasible=False,
                    allocation_mode=eff_mode,
                    allocation_status="infeasible",
                    assignments={},
                    solve_time_ms=elapsed_ms,
                    diagnostics=[
                        DiagnosticIssue(
                            code="FORCED_INACCESSIBLE_TABLE",
                            message=(
                                f"Guest {g_obj.name} (#{fgid}) requires wheelchair accessibility, "
                                f"but Table {ftid} is not wheelchair-accessible."
                            ),
                            suggestion="Choose a wheelchair-accessible table with available bays.",
                        )
                    ],
                    optimisation_mode=mode,
                )
            if g_obj.has_mandatory_draught_free(problem.constraints) and not t_obj.draught_free:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return SeatingSolution(
                    solver_name="CP-SAT",
                    status="INFEASIBLE",
                    feasible=False,
                    allocation_mode=eff_mode,
                    allocation_status="infeasible",
                    assignments={},
                    solve_time_ms=elapsed_ms,
                    diagnostics=[
                        DiagnosticIssue(
                            code="FORCED_MANDATORY_DRAUGHT_FREE",
                            message=(
                                f"Guest {g_obj.name} (#{fgid}) has a mandatory draught-free requirement, "
                                f"which Table {ftid} does not satisfy."
                            ),
                            suggestion="Choose a draught-free table.",
                        )
                    ],
                    optimisation_mode=mode,
                )
            if g_obj.has_mandatory_warmth(problem.constraints) and not (
                t_obj.near_heater or (mv_avail > 0 and getattr(t_obj, "movable_heater_eligible", True))
            ):
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return SeatingSolution(
                    solver_name="CP-SAT",
                    status="INFEASIBLE",
                    feasible=False,
                    allocation_mode=eff_mode,
                    allocation_status="infeasible",
                    assignments={},
                    solve_time_ms=elapsed_ms,
                    diagnostics=[
                        DiagnosticIssue(
                            code="FORCED_MANDATORY_WARMTH",
                            message=(
                                f"Guest {g_obj.name} (#{fgid}) has a mandatory warmth requirement, "
                                f"which Table {ftid} cannot satisfy with fixed or movable heating."
                            ),
                            suggestion="Choose a heated table or allocate an eligible movable heater.",
                        )
                    ],
                    optimisation_mode=mode,
                )

    # For mega-scale weddings (e.g. 500 to 10,000+ guests where G * T exceeds monolithic budget),
    # automatically engage scalable warm-start + CP-SAT LNS / venue-zone decomposition.
    if _allow_decompose and len(active_guests) * len(avail_tables) > MONOLITHIC_VAR_LIMIT:
        return _solve_cpsat_large_scale(
            problem=problem,
            time_limit_seconds=time_limit_seconds,
            num_workers=num_workers,
            mode=mode,
            start=start,
            forced_assignments=forced_assignments,
            allocation_mode=eff_mode,
            warnings=warnings,
            rescue_cold_elderly=rescue_cold_elderly,
        )

    model = cp_model.CpModel()
    cfg = problem.constraints
    guest_map = problem.guest_map()

    # Movable heater variables: only for unheated eligible tables when movable heater inventory > 0
    mv_heat: dict[int, cp_model.IntVar] = {}
    if mv_avail > 0:
        for t in avail_tables:
            if not t.near_heater and getattr(t, "movable_heater_eligible", True):
                mv_heat[t.id] = model.NewBoolVar(f"mv_heat_t{t.id}")

    heaters_activated: cp_model.IntVar | None = None
    if mv_heat:
        heaters_activated = model.NewIntVar(0, mv_avail, "movable_heaters_used")
        model.Add(cp_model.LinearExpr.Sum(list(mv_heat.values())) <= heaters_activated * per_unit)

    # Decision variables: x[(guest_id, table_id)] in {0, 1} + optional unalloc[guest_id]
    x: dict[tuple[int, int], cp_model.IntVar] = {}
    unalloc: dict[int, cp_model.IntVar] = {}
    eligible_tables_for_guest: dict[int, list[int]] = {}
    eligible_guests_for_table: dict[int, list[int]] = {t.id: [] for t in avail_tables}

    for g in active_guests:
        eligible_tids: list[int] = []
        need_mand_warm = g.has_mandatory_warmth(cfg)
        need_mand_draught = g.has_mandatory_draught_free(cfg)
        for t in avail_tables:
            if cfg.wheelchair_accessibility and g.wheelchair and (
                not t.accessible
                or (t.wheelchair_spots is not None and t.wheelchair_spots <= 0)
            ):
                continue
            if need_mand_draught and not t.draught_free:
                continue
            if need_mand_warm and not t.near_heater and t.id not in mv_heat:
                continue
            var = model.NewBoolVar(f"x_g{g.id}_t{t.id}")
            x[(g.id, t.id)] = var
            eligible_tids.append(t.id)
            eligible_guests_for_table[t.id].append(g.id)
            if need_mand_warm and not t.near_heater and t.id in mv_heat:
                model.AddImplication(var, mv_heat[t.id])
        eligible_tables_for_guest[g.id] = eligible_tids
        if is_best_possible:
            uvar = model.NewBoolVar(f"unalloc_g{g.id}")
            unalloc[g.id] = uvar
            if g.locked or (forced_assignments and g.id in forced_assignments):
                model.Add(uvar == 0)

    # H1: Every active guest is assigned to 1 table (or explicit unalloc in best_possible mode)
    for g in active_guests:
        tids = eligible_tables_for_guest[g.id]
        choice_vars = [x[(g.id, tid)] for tid in tids]
        if is_best_possible:
            choice_vars.append(unalloc[g.id])
        model.AddExactlyOne(choice_vars)

    # H2 & H_RES: Table physical space capacity (minus reserved_seats when enabled) cannot be exceeded
    # H3b: Table physical wheelchair bay limits cannot be exceeded
    for t in avail_tables:
        gids = eligible_guests_for_table[t.id]
        if gids:
            cap_vars = [x[(gid, t.id)] for gid in gids]
            cap_coeffs = [max(1, guest_map[gid].space_required) for gid in gids]
            model.Add(
                cp_model.LinearExpr.WeightedSum(cap_vars, cap_coeffs)
                <= problem.effective_table_capacity(t)
            )
            if cfg.wheelchair_accessibility and t.wheelchair_spots is not None:
                wc_vars = [x[(gid, t.id)] for gid in gids if guest_map[gid].wheelchair]
                if wc_vars:
                    model.Add(cp_model.LinearExpr.Sum(wc_vars) <= t.wheelchair_spots)

    # H4: Conflicting active guests cannot share the same table
    for a, b in problem.symmetric_conflicts():
        for t in avail_tables:
            if (a, t.id) in x and (b, t.id) in x:
                model.AddBoolOr([x[(a, t.id)].Not(), x[(b, t.id)].Not()])

    # H_GROUP: Mandatory sit-together guests (must_sit_with) occupy the exact same table (or both unalloc)
    for a, b in problem.mandatory_grouping_pairs():
        for t in avail_tables:
            in_a = (a, t.id) in x
            in_b = (b, t.id) in x
            if in_a and in_b:
                model.Add(x[(a, t.id)] == x[(b, t.id)])
            elif in_a:
                model.Add(x[(a, t.id)] == 0)
            elif in_b:
                model.Add(x[(b, t.id)] == 0)
        if is_best_possible and a in unalloc and b in unalloc:
            model.Add(unalloc[a] == unalloc[b])

    # H6: Locked active guests retain their previous_table
    if cfg.locked_assignments:
        for g in active_guests:
            if g.locked and g.previous_table is not None:
                if (g.id, g.previous_table) in x:
                    model.Add(x[(g.id, g.previous_table)] == 1)

    # H_CF: Counterfactual forced assignments (if provided)
    if forced_assignments:
        for fgid, ftid in forced_assignments.items():
            model.Add(x[(fgid, ftid)] == 1)

    # H_DIP: Sparse Diplomacy Rules (Hard constraints encoded before Stage 1)
    active_dip_rules = problem.active_diplomacy_rules()
    table_by_id = {t.id: t for t in avail_tables}
    zone_map = problem.venue_zone_buckets() if active_dip_rules else {}
    zone_tables_map: dict[str, list[int]] = defaultdict(list)
    if active_dip_rules:
        for t in avail_tables:
            z_key = zone_map.get(t.id)
            if z_key is not None:
                zone_tables_map[z_key].append(t.id)
    sorted_zones = sorted(zone_tables_map.keys())
    dip_aux_hints: list[tuple[cp_model.IntVar, object]] = []

    for r_idx, rule in enumerate(active_dip_rules):
        if rule.enforcement != "hard":
            continue
        src = problem.resolve_diplomacy_selector(
            rule.source_family_id, rule.source_group, rule.source_guest_ids
        )
        tgt = problem.resolve_diplomacy_selector(
            rule.target_family_id, rule.target_group, rule.target_guest_ids
        )

        if rule.rule_type == "must_sit_together":
            members = sorted(set(src) | set(tgt))
            if len(members) >= 2:
                lead = members[0]
                for gid in members[1:]:
                    for t in avail_tables:
                        in_a = (lead, t.id) in x
                        in_b = (gid, t.id) in x
                        if in_a and in_b:
                            model.Add(x[(lead, t.id)] == x[(gid, t.id)])
                        elif in_a:
                            model.Add(x[(lead, t.id)] == 0)
                        elif in_b:
                            model.Add(x[(gid, t.id)] == 0)
                    if is_best_possible and lead in unalloc and gid in unalloc:
                        model.Add(unalloc[lead] == unalloc[gid])

        elif rule.rule_type == "must_stay_separate" and src and tgt:
            src_set = set(src)
            tgt_set = set(tgt)
            if not (src_set & tgt_set):
                for t in avail_tables:
                    s_at_t = [a for a in src if (a, t.id) in x]
                    t_at_t = [b for b in tgt if (b, t.id) in x]
                    if s_at_t and t_at_t:
                        ys = model.NewBoolVar(f"hdip_sep_s_{r_idx}_t{t.id}")
                        yt = model.NewBoolVar(f"hdip_sep_t_{r_idx}_t{t.id}")
                        for a in s_at_t:
                            model.AddImplication(x[(a, t.id)], ys)
                        for b in t_at_t:
                            model.AddImplication(x[(b, t.id)], yt)
                        model.AddBoolOr([ys.Not(), yt.Not()])
                        dip_aux_hints.append((ys, ("any_at_table", s_at_t, t.id)))
                        dip_aux_hints.append((yt, ("any_at_table", t_at_t, t.id)))
            else:
                seen_pairs: set[tuple[int, int]] = set()
                for a in src:
                    for b in tgt:
                        if a == b:
                            continue
                        pair = (a, b) if a < b else (b, a)
                        if pair in seen_pairs:
                            continue
                        seen_pairs.add(pair)
                        for t in avail_tables:
                            if (pair[0], t.id) in x and (pair[1], t.id) in x:
                                model.AddBoolOr([x[(pair[0], t.id)].Not(), x[(pair[1], t.id)].Not()])

        elif rule.rule_type == "prefer_proximity" and src and tgt:
            for z in sorted_zones:
                tids_z = zone_tables_map[z]
                s_vars = [x[(a, tid)] for a in src for tid in tids_z if (a, tid) in x]
                t_vars = [x[(b, tid)] for b in tgt for tid in tids_z if (b, tid) in x]
                if not s_vars and not t_vars:
                    continue
                if s_vars:
                    zs = model.NewBoolVar(f"hdip_prox_s_{r_idx}_{z}")
                    model.AddMaxEquality(zs, s_vars)
                    dip_aux_hints.append((zs, ("any_in_zone", src, z)))
                else:
                    zs = 0
                if t_vars:
                    zt = model.NewBoolVar(f"hdip_prox_t_{r_idx}_{z}")
                    model.AddMaxEquality(zt, t_vars)
                    dip_aux_hints.append((zt, ("any_in_zone", tgt, z)))
                else:
                    zt = 0
                model.Add(zs == zt)

        elif rule.rule_type == "keep_distance" and src and tgt:
            for z in sorted_zones:
                tids_z = zone_tables_map[z]
                s_vars = [x[(a, tid)] for a in src for tid in tids_z if (a, tid) in x]
                t_vars = [x[(b, tid)] for b in tgt for tid in tids_z if (b, tid) in x]
                if s_vars and t_vars:
                    zs = model.NewBoolVar(f"hdip_dist_s_{r_idx}_{z}")
                    zt = model.NewBoolVar(f"hdip_dist_t_{r_idx}_{z}")
                    for v in s_vars:
                        model.AddImplication(v, zs)
                    for v in t_vars:
                        model.AddImplication(v, zt)
                    model.AddBoolOr([zs.Not(), zt.Not()])
                    dip_aux_hints.append((zs, ("any_in_zone", src, z)))
                    dip_aux_hints.append((zt, ("any_in_zone", tgt, z)))

        elif rule.rule_type == "vip_protocol":
            members = src or tgt
            if members:
                if rule.pinned_table_id is not None:
                    for gid in members:
                        if (gid, rule.pinned_table_id) in x:
                            model.Add(x[(gid, rule.pinned_table_id)] == 1)
                        else:
                            model.Add(0 == 1)
                elif rule.target_zones:
                    target_z = {z.lower() for z in rule.target_zones}
                    elig_tids = {
                        t.id
                        for t in avail_tables
                        if ((t.zone or "").strip().lower() in target_z or zone_map.get(t.id, "") in target_z)
                    }
                    for gid in members:
                        for tid in eligible_tables_for_guest[gid]:
                            if tid not in elig_tids:
                                model.Add(x[(gid, tid)] == 0)
                else:
                    for gid in members:
                        for tid in eligible_tables_for_guest[gid]:
                            if table_by_id[tid].distance_from_stage > 1:
                                model.Add(x[(gid, tid)] == 0)

    # Build soft-constraint expressions & hierarchical unallocated / comfort expressions
    weights = problem.weights
    bg_prox_map = problem.guest_bride_groom_proximity_map()
    fam_prox_map = problem.guest_family_proximity_map()
    known_eld_pairs = problem.known_elderly_pairs()

    # Hierarchy Tier 1 & 2: Unallocated active guests
    # Priority 1: Wheelchair users; Priority 2+: remaining seats ordered by proximity to family
    wc_unalloc_vars = [unalloc[g.id] for g in active_guests if g.wheelchair and g.id in unalloc]
    gen_unalloc_guests = [g for g in active_guests if not g.wheelchair and g.id in unalloc]
    gen_unalloc_vars = [unalloc[g.id] for g in gen_unalloc_guests]
    gen_unalloc_coeffs = [100_000 + min(400, fam_prox_map.get(g.id, 0)) for g in gen_unalloc_guests]
    wc_unalloc_expr: cp_model.LinearExpr | int = (
        cp_model.LinearExpr.Sum(wc_unalloc_vars) if wc_unalloc_vars else 0
    )
    gen_unalloc_expr: cp_model.LinearExpr | int = (
        cp_model.LinearExpr.Sum(gen_unalloc_vars) if gen_unalloc_vars else 0
    )
    gen_unalloc_priority_expr: cp_model.LinearExpr | int = (
        cp_model.LinearExpr.WeightedSum(gen_unalloc_vars, gen_unalloc_coeffs)
        if gen_unalloc_vars
        else 0
    )

    # Per-guest warmth-miss indicators (only 1 variable per warm-needing guest; fixed OR movable heater!)
    # heat_miss[g.id] == 1 iff guest g is SEATED at a table without fixed or active movable heating.
    heat_miss: dict[int, cp_model.IntVar] = {}
    comfort_miss_terms: list[cp_model.IntVar] = []
    comfort_priority_coeffs: list[int] = []
    for g in active_guests:
        wants_heat = (
            (cfg.comfort_preferences and (g.elderly or g.prefers_warm))
            or g.grandparent
        )
        if not wants_heat and not g.draught_sensitive:
            continue
        if wants_heat:
            cold_tids = [tid for tid in eligible_tables_for_guest[g.id] if not table_by_id[tid].near_heater]
            if cold_tids:
                hm = model.NewBoolVar(f"heat_miss_g{g.id}")
                heat_miss[g.id] = hm
                for tid in cold_tids:
                    if tid in mv_heat:
                        model.AddBoolOr([x[(g.id, tid)].Not(), mv_heat[tid], hm])
                    else:
                        model.AddImplication(x[(g.id, tid)], hm)
                # Stage 1 protects elderly/grandparents near heaters above family & diplomacy;
                # scarce heater seats break ties strictly by proximity to Bride & Groom.
                if g.elderly or g.grandparent:
                    comfort_miss_terms.append(hm)
                    comfort_priority_coeffs.append(1_000 + min(400, bg_prox_map.get(g.id, 0)))
        if g.grandparent or g.draught_sensitive:
            for tid in eligible_tables_for_guest[g.id]:
                if not table_by_id[tid].draught_free:
                    comfort_miss_terms.append(x[(g.id, tid)])
                    comfort_priority_coeffs.append(1_000)

    comfort_misses_expr: cp_model.LinearExpr | int = (
        cp_model.LinearExpr.Sum(comfort_miss_terms) if comfort_miss_terms else 0
    )
    comfort_priority_expr: cp_model.LinearExpr | int = (
        cp_model.LinearExpr.WeightedSum(comfort_miss_terms, comfort_priority_coeffs)
        if comfort_miss_terms
        else 0
    )

    # S3: Minimum movement — count previously seated active guests assigned to a DIFFERENT table ID
    #     New guests (previous_table is None), cancelled guests, and unallocated guests never count as moved.
    moved_terms: list[cp_model.LinearExpr] = []
    stay_vars: list[cp_model.IntVar] = []
    mandatory_moves = 0
    has_previous_seating = False
    for g in active_guests:
        if g.previous_table is None:
            continue
        has_previous_seating = True
        u_term = unalloc[g.id] if is_best_possible and g.id in unalloc else 0
        if (g.id, g.previous_table) in x:
            sv = x[(g.id, g.previous_table)]
            stay_vars.append(sv)
            if is_best_possible and g.id in unalloc:
                moved_terms.append(1 - sv - unalloc[g.id])
            else:
                moved_terms.append(1 - sv)
        else:
            mandatory_moves += 1
            if is_best_possible and g.id in unalloc:
                moved_terms.append(1 - u_term)
            else:
                moved_terms.append(1)

    if has_previous_seating:
        movement_expr: cp_model.LinearExpr | int = cp_model.LinearExpr.Sum(moved_terms)
    else:
        movement_expr = 0

    # Auxiliary variables are tracked so warm-start hints stay 100% consistent
    y_vars_meta: list[tuple[cp_model.IntVar, str, int]] = []
    split_vars_meta: list[tuple[cp_model.IntVar, str]] = []
    sg_y_meta: list[tuple[cp_model.IntVar, str, int]] = []
    sg_split_meta: list[tuple[cp_model.IntVar, str]] = []
    rel_apart_meta: list[tuple[cp_model.IntVar, int, int]] = []
    rel_together_meta: list[tuple[cp_model.IntVar, int, int]] = []
    pref_terms_built = False

    def build_preference_terms() -> tuple[list[cp_model.IntVar], list[int], int]:
        """Add heater cost, comfort, family, social-group & sparse relationship vars; return (vars, coeffs, const_offset)."""
        nonlocal pref_terms_built
        pref_terms_built = True
        obj_vars: list[cp_model.IntVar] = []
        obj_coeffs: list[int] = []
        const_penalty = 0

        # Movable heater unit activation penalty (prevents activating unneeded heaters)
        if heaters_activated is not None and weights.heater_unit_cost > 0:
            obj_vars.append(heaters_activated)
            obj_coeffs.append(weights.heater_unit_cost)

        # S1: Family grouping — extra tables beyond 1 per active family of size >= 2
        if cfg.family_grouping and weights.family_split > 0:
            for fam_id, member_ids in problem.families().items():
                fam_table_vars: list[cp_model.IntVar] = []
                for t in avail_tables:
                    members_at_t = [gid for gid in member_ids if (gid, t.id) in x]
                    if not members_at_t:
                        continue
                    y = model.NewBoolVar(f"y_{fam_id}_t{t.id}")
                    y_vars_meta.append((y, fam_id, t.id))
                    for gid in members_at_t:
                        model.AddImplication(x[(gid, t.id)], y)
                    fam_table_vars.append(y)
                if fam_table_vars:
                    split_var = model.NewIntVar(
                        0, max(0, len(fam_table_vars) - 1), f"split_{fam_id}"
                    )
                    split_vars_meta.append((split_var, fam_id))
                    model.Add(split_var >= cp_model.LinearExpr.Sum(fam_table_vars) - 1)
                    obj_vars.append(split_var)
                    obj_coeffs.append(weights.family_split)

        # S_GRP: Overlapping social groups — extra tables beyond 1 per tag
        if cfg.social_groups_grouping and weights.social_group_split > 0:
            for sg_tag, member_ids in problem.social_groups_map().items():
                sg_table_vars: list[cp_model.IntVar] = []
                for t in avail_tables:
                    members_at_t = [gid for gid in member_ids if (gid, t.id) in x]
                    if not members_at_t:
                        continue
                    yg = model.NewBoolVar(f"ysg_{sg_tag}_t{t.id}")
                    sg_y_meta.append((yg, sg_tag, t.id))
                    for gid in members_at_t:
                        model.AddImplication(x[(gid, t.id)], yg)
                    sg_table_vars.append(yg)
                if sg_table_vars:
                    sg_split = model.NewIntVar(
                        0, max(0, len(sg_table_vars) - 1), f"sgsplit_{sg_tag}"
                    )
                    sg_split_meta.append((sg_split, sg_tag))
                    model.Add(sg_split >= cp_model.LinearExpr.Sum(sg_table_vars) - 1)
                    obj_vars.append(sg_split)
                    obj_coeffs.append(weights.social_group_split)

        # S2, S4, S5, S_COMFORT: Warmth misses (respecting fixed + movable heaters) + VIP + facility comfort
        for g in active_guests:
            warm_w = 0
            if cfg.comfort_preferences:
                if g.elderly and weights.elderly_no_heater > 0:
                    warm_w += weights.elderly_no_heater
                if g.prefers_warm and weights.warm_preference > 0:
                    warm_w += weights.warm_preference
            if warm_w > 0 and g.id in heat_miss:
                obj_vars.append(heat_miss[g.id])
                obj_coeffs.append(warm_w)

            eff_vip = g.vip_priority if g.vip_priority > 0 else (1 if g.vip else 0)
            need_vip = cfg.vip_stage_proximity and weights.vip_distance > 0 and eff_vip > 0
            extra_comfort = [
                p for p in g.comfort_preferences if p not in ("heater", "draught_free")
            ]
            need_facility = (
                cfg.comfort_preferences
                and weights.comfort_facility > 0
                and len(extra_comfort) > 0
            )
            if not (need_vip or need_facility):
                continue
            for t in avail_tables:
                var = x.get((g.id, t.id))
                if var is None:
                    continue
                coeff = 0
                if need_vip and t.distance_from_stage > 0:
                    coeff += weights.vip_distance * eff_vip * t.distance_from_stage
                if need_facility:
                    t_facs = set(t.facilities)
                    for pref in extra_comfort:
                        if pref not in t_facs:
                            coeff += weights.comfort_facility
                if coeff > 0:
                    obj_vars.append(var)
                    obj_coeffs.append(coeff)

        # S6: Sparse social relationship graph compatibility (positive bonds & negative dislikes)
        rel_scale = (
            max(0, weights.relationship_scale) if cfg.relationship_compatibility else 0
        )
        if rel_scale > 0:
            resolved_rels, _, _ = problem.resolved_relationship_graph()
            for rel in resolved_rels:
                if rel.is_hard_conflict:
                    continue
                eff_w = rel.effective_objective_weight * rel_scale
                if eff_w == 0:
                    continue
                a, b = rel.guest_a, rel.guest_b
                tids_a = set(eligible_tables_for_guest.get(a, ()))
                tids_b = set(eligible_tables_for_guest.get(b, ()))
                common_tids = tids_a & tids_b

                if eff_w > 0:
                    if not common_tids:
                        const_penalty += eff_w
                    else:
                        apart_var = model.NewBoolVar(f"rel_apart_{a}_{b}")
                        rel_apart_meta.append((apart_var, a, b))
                        for tid in tids_a:
                            if tid in tids_b:
                                model.AddBoolOr([x[(a, tid)].Not(), x[(b, tid)], apart_var])
                            else:
                                model.AddImplication(x[(a, tid)], apart_var)
                        for tid in tids_b:
                            if tid in tids_a:
                                model.AddBoolOr([x[(b, tid)].Not(), x[(a, tid)], apart_var])
                            else:
                                model.AddImplication(x[(b, tid)], apart_var)
                        if is_best_possible:
                            if a in unalloc:
                                model.AddImplication(unalloc[a], apart_var)
                            if b in unalloc:
                                model.AddImplication(unalloc[b], apart_var)
                        obj_vars.append(apart_var)
                        obj_coeffs.append(eff_w)
                else:
                    if common_tids:
                        together_var = model.NewBoolVar(f"rel_tog_{a}_{b}")
                        rel_together_meta.append((together_var, a, b))
                        for tid in common_tids:
                            model.AddBoolOr([x[(a, tid)].Not(), x[(b, tid)].Not(), together_var])
                        obj_vars.append(together_var)
                        obj_coeffs.append(abs(eff_w))

        # S_DIP: Sparse Diplomacy Rules (Soft objective terms)
        for r_idx, rule in enumerate(active_dip_rules):
            if rule.enforcement != "soft" or rule.weight <= 0:
                continue
            src = problem.resolve_diplomacy_selector(
                rule.source_family_id, rule.source_group, rule.source_guest_ids
            )
            tgt = problem.resolve_diplomacy_selector(
                rule.target_family_id, rule.target_group, rule.target_guest_ids
            )

            if rule.rule_type == "must_sit_together":
                members = sorted(set(src) | set(tgt))
                if len(members) >= 2:
                    y_list: list[cp_model.IntVar] = []
                    for t in avail_tables:
                        m_at_t = [gid for gid in members if (gid, t.id) in x]
                        if not m_at_t:
                            continue
                        yt = model.NewBoolVar(f"sdip_tog_{r_idx}_t{t.id}")
                        for gid in m_at_t:
                            model.AddImplication(x[(gid, t.id)], yt)
                        y_list.append(yt)
                        dip_aux_hints.append((yt, ("any_at_table", m_at_t, t.id)))
                    if y_list:
                        split_v = model.NewIntVar(
                            0, max(0, len(y_list) - 1), f"sdip_tog_split_{r_idx}"
                        )
                        model.Add(split_v >= cp_model.LinearExpr.Sum(y_list) - 1)
                        dip_aux_hints.append((split_v, ("group_split", members, None)))
                        obj_vars.append(split_v)
                        obj_coeffs.append(rule.weight)

            elif rule.rule_type == "must_stay_separate" and src and tgt:
                src_set = set(src)
                tgt_set = set(tgt)
                if not (src_set & tgt_set):
                    for t in avail_tables:
                        s_at_t = [a for a in src if (a, t.id) in x]
                        t_at_t = [b for b in tgt if (b, t.id) in x]
                        if s_at_t and t_at_t:
                            ys = model.NewBoolVar(f"sdip_sep_s_{r_idx}_t{t.id}")
                            yt = model.NewBoolVar(f"sdip_sep_t_{r_idx}_t{t.id}")
                            ov = model.NewBoolVar(f"sdip_sep_ov_{r_idx}_t{t.id}")
                            for a in s_at_t:
                                model.AddImplication(x[(a, t.id)], ys)
                            for b in t_at_t:
                                model.AddImplication(x[(b, t.id)], yt)
                            model.AddBoolOr([ys.Not(), yt.Not(), ov])
                            dip_aux_hints.append((ys, ("any_at_table", s_at_t, t.id)))
                            dip_aux_hints.append((yt, ("any_at_table", t_at_t, t.id)))
                            dip_aux_hints.append((ov, ("sep_overlap_table", (src_set, tgt_set), t.id)))
                            obj_vars.append(ov)
                            obj_coeffs.append(rule.weight)
                else:
                    for t in avail_tables:
                        pair_list: list[tuple[int, int]] = []
                        seen_p: set[tuple[int, int]] = set()
                        for a in src:
                            if (a, t.id) not in x:
                                continue
                            for b in tgt:
                                if a == b or (b, t.id) not in x:
                                    continue
                                p = (a, b) if a < b else (b, a)
                                if p not in seen_p:
                                    seen_p.add(p)
                                    pair_list.append(p)
                        if pair_list:
                            ov = model.NewBoolVar(f"sdip_sep_ov_{r_idx}_t{t.id}")
                            for pa, pb in pair_list:
                                model.AddBoolOr([x[(pa, t.id)].Not(), x[(pb, t.id)].Not(), ov])
                            dip_aux_hints.append((ov, ("sep_overlap_table", (src_set, tgt_set), t.id)))
                            obj_vars.append(ov)
                            obj_coeffs.append(rule.weight)

            elif rule.rule_type == "prefer_proximity" and src and tgt:
                prox_miss = model.NewBoolVar(f"sdip_prox_miss_{r_idx}")
                dip_aux_hints.append((prox_miss, ("prox_miss", (src, tgt), None)))
                for z in sorted_zones:
                    tids_z = zone_tables_map[z]
                    s_vars = [x[(a, tid)] for a in src for tid in tids_z if (a, tid) in x]
                    t_vars = [x[(b, tid)] for b in tgt for tid in tids_z if (b, tid) in x]
                    if not s_vars and not t_vars:
                        continue
                    if s_vars:
                        zs = model.NewBoolVar(f"sdip_prox_s_{r_idx}_{z}")
                        model.AddMaxEquality(zs, s_vars)
                        dip_aux_hints.append((zs, ("any_in_zone", src, z)))
                    else:
                        zs = 0
                    if t_vars:
                        zt = model.NewBoolVar(f"sdip_prox_t_{r_idx}_{z}")
                        model.AddMaxEquality(zt, t_vars)
                        dip_aux_hints.append((zt, ("any_in_zone", tgt, z)))
                    else:
                        zt = 0
                    model.Add(prox_miss >= zs - zt)
                    model.Add(prox_miss >= zt - zs)
                obj_vars.append(prox_miss)
                obj_coeffs.append(rule.weight)

            elif rule.rule_type == "keep_distance" and src and tgt:
                for z in sorted_zones:
                    tids_z = zone_tables_map[z]
                    s_vars = [x[(a, tid)] for a in src for tid in tids_z if (a, tid) in x]
                    t_vars = [x[(b, tid)] for b in tgt for tid in tids_z if (b, tid) in x]
                    if s_vars and t_vars:
                        zs = model.NewBoolVar(f"sdip_dist_s_{r_idx}_{z}")
                        zt = model.NewBoolVar(f"sdip_dist_t_{r_idx}_{z}")
                        z_ov = model.NewBoolVar(f"sdip_dist_ov_{r_idx}_{z}")
                        for v in s_vars:
                            model.AddImplication(v, zs)
                        for v in t_vars:
                            model.AddImplication(v, zt)
                        model.AddBoolOr([zs.Not(), zt.Not(), z_ov])
                        dip_aux_hints.append((zs, ("any_in_zone", src, z)))
                        dip_aux_hints.append((zt, ("any_in_zone", tgt, z)))
                        dip_aux_hints.append((z_ov, ("dist_overlap_zone", (src, tgt), z)))
                        obj_vars.append(z_ov)
                        obj_coeffs.append(rule.weight)

            elif rule.rule_type == "vip_protocol":
                members = src or tgt
                if members:
                    if rule.pinned_table_id is not None:
                        for gid in members:
                            if (gid, rule.pinned_table_id) in x:
                                for tid in eligible_tables_for_guest[gid]:
                                    if tid != rule.pinned_table_id:
                                        obj_vars.append(x[(gid, tid)])
                                        obj_coeffs.append(rule.weight)
                            else:
                                const_penalty += rule.weight
                    elif rule.target_zones:
                        target_z = {z.lower() for z in rule.target_zones}
                        elig_tids = {
                            t.id
                            for t in avail_tables
                            if ((t.zone or "").strip().lower() in target_z or zone_map.get(t.id, "") in target_z)
                        }
                        for gid in members:
                            for tid in eligible_tables_for_guest[gid]:
                                if tid not in elig_tids:
                                    obj_vars.append(x[(gid, tid)])
                                    obj_coeffs.append(rule.weight)
                    else:
                        for gid in members:
                            for tid in eligible_tables_for_guest[gid]:
                                extra_d = table_by_id[tid].distance_from_stage - 1
                                if extra_d > 0:
                                    obj_vars.append(x[(gid, tid)])
                                    obj_coeffs.append(rule.weight * extra_d)

        return obj_vars, obj_coeffs, const_penalty

    is_large_model = len(x) >= 4000

    def _make_solver(limit_seconds: float) -> cp_model.CpSolver:
        s = cp_model.CpSolver()
        s.parameters.max_time_in_seconds = limit_seconds
        s.parameters.num_search_workers = num_workers
        if is_large_model:
            # On 200-400+ guest models (~17k+ vars), default multi-round symmetry/probing
            # presolve can consume the entire time budget before search starts.
            s.parameters.symmetry_level = 0
            s.parameters.cp_model_probing_level = 0
            s.parameters.max_presolve_iterations = 1
        return s

    def apply_hints_from_assignments(
        hint_assignments: dict[int, int] | None,
        hint_heaters: list[int] | None = None,
    ) -> None:
        """Apply a complete, consistent solution hint across x, unalloc, mv_heat, comfort, y, split, and relationship vars."""
        model.ClearHints()
        if hint_assignments is None:
            return
        h_set = (
            {int(tid) for tid in hint_heaters}
            if hint_heaters is not None
            else set(_select_greedy_movable_heaters(problem, hint_assignments))
        )
        for (gid, tid), var in x.items():
            model.AddHint(var, 1 if hint_assignments.get(gid) == tid else 0)
        if unalloc:
            for gid, uvar in unalloc.items():
                model.AddHint(uvar, 0 if gid in hint_assignments else 1)
        if mv_heat:
            import math

            active_mv = 0
            for tid, mvar in mv_heat.items():
                is_on = tid in h_set
                model.AddHint(mvar, 1 if is_on else 0)
                if is_on:
                    active_mv += 1
            if heaters_activated is not None:
                model.AddHint(
                    heaters_activated,
                    min(mv_avail, math.ceil(active_mv / per_unit)) if active_mv else 0,
                )
        for gid, hm_var in heat_miss.items():
            tid = hint_assignments.get(gid)
            if tid is None:
                model.AddHint(hm_var, 0)
            else:
                t_obj = table_by_id.get(tid)
                is_warm = bool(t_obj and (t_obj.near_heater or tid in h_set))
                model.AddHint(hm_var, 0 if is_warm else 1)
        if y_vars_meta or split_vars_meta:
            fam_used_tables: dict[str, set[int]] = defaultdict(set)
            for gid, tid in hint_assignments.items():
                g_obj = guest_map.get(gid)
                if g_obj and g_obj.family_id:
                    fam_used_tables[g_obj.family_id].add(tid)
            for y_var, fam_id, tid in y_vars_meta:
                model.AddHint(y_var, 1 if tid in fam_used_tables[fam_id] else 0)
            for split_var, fam_id in split_vars_meta:
                used = len(fam_used_tables[fam_id])
                model.AddHint(split_var, max(0, used - 1))
        if sg_y_meta or sg_split_meta:
            sg_used_tables: dict[str, set[int]] = defaultdict(set)
            for gid, tid in hint_assignments.items():
                g_obj = guest_map.get(gid)
                if g_obj and g_obj.social_groups:
                    for tag in g_obj.social_groups:
                        sg_used_tables[tag].add(tid)
            for yg_var, sg_tag, tid in sg_y_meta:
                model.AddHint(yg_var, 1 if tid in sg_used_tables[sg_tag] else 0)
            for sgsplit_var, sg_tag in sg_split_meta:
                used = len(sg_used_tables[sg_tag])
                model.AddHint(sgsplit_var, max(0, used - 1))
        for apart_var, a, b in rel_apart_meta:
            both_in = a in hint_assignments and b in hint_assignments
            model.AddHint(
                apart_var,
                0 if (both_in and hint_assignments.get(a) == hint_assignments.get(b)) else 1,
            )
        for together_var, a, b in rel_together_meta:
            both_in = a in hint_assignments and b in hint_assignments
            model.AddHint(
                together_var,
                1 if (both_in and hint_assignments.get(a) == hint_assignments.get(b)) else 0,
            )
        for aux_var, spec in dip_aux_hints:
            kind, data, loc = spec
            if kind == "any_at_table":
                val = 1 if any(hint_assignments.get(gid) == loc for gid in data) else 0
            elif kind == "group_split":
                used = {hint_assignments[gid] for gid in data if gid in hint_assignments}
                val = max(0, len(used) - 1)
            elif kind == "sep_overlap_table":
                s_set, t_set = data
                s_here = {a for a in s_set if hint_assignments.get(a) == loc}
                t_here = {b for b in t_set if hint_assignments.get(b) == loc}
                val = 1 if (s_here and t_here and any(a != b for a in s_here for b in t_here)) else 0
            elif kind == "any_in_zone":
                val = 1 if any(zone_map.get(hint_assignments.get(gid)) == loc for gid in data) else 0
            elif kind == "prox_miss":
                s_list, t_list = data
                s_z = {zone_map.get(hint_assignments.get(a)) for a in s_list if a in hint_assignments} - {None}
                t_z = {zone_map.get(hint_assignments.get(b)) for b in t_list if b in hint_assignments} - {None}
                val = 1 if (s_z and t_z and s_z != t_z) else 0
            elif kind == "dist_overlap_zone":
                s_list, t_list = data
                s_in = any(zone_map.get(hint_assignments.get(a)) == loc for a in s_list)
                t_in = any(zone_map.get(hint_assignments.get(b)) == loc for b in t_list)
                val = 1 if (s_in and t_in) else 0
            else:
                val = 0
            model.AddHint(aux_var, val)

    def extract_assignments(solved: cp_model.CpSolver) -> dict[int, int]:
        out: dict[int, int] = {}
        for g in active_guests:
            for tid in eligible_tables_for_guest[g.id]:
                if solved.Value(x[(g.id, tid)]) == 1:
                    out[g.id] = tid
                    break
        return out

    def extract_heaters(solved: cp_model.CpSolver, assigned: dict[int, int]) -> list[int]:
        if not mv_heat:
            return []
        activated = sorted(tid for tid, mvar in mv_heat.items() if solved.Value(mvar) == 1)
        if not activated:
            return []
        occupied_warm_needs = {
            tid
            for gid, tid in assigned.items()
            if tid in mv_heat and (guest_map[gid].needs_warmth() or guest_map[gid].has_mandatory_warmth(cfg))
        }
        return [tid for tid in activated if tid in occupied_warm_needs]

    # Fast warm-start solution (~10 ms on 400 guests) so CP-SAT starts from a valid incumbent
    warm_start_assignments = _build_warm_start_assignments(
        problem,
        forced_assignments=forced_assignments,
        allocation_mode=eff_mode,
        rescue_cold_elderly=rescue_cold_elderly,
    )

    def _model_counts() -> tuple[int, int]:
        proto = model.Proto()
        return len(proto.variables), len(proto.constraints)

    def _finalize_solution(
        *,
        assignments: dict[int, int],
        heater_assignments: list[int],
        status_name: str,
        obj_bound: float,
        movement_stage_status: str | None = None,
        proven_min_move: bool = False,
    ) -> SeatingSolution:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        violations, breakdown = evaluate_solution(
            problem,
            assignments,
            heater_assignments=heater_assignments,
            allow_partial=is_best_possible,
        )
        obj_val = float(breakdown.total_penalty)
        if status_name == "OPTIMAL":
            obj_bound = obj_val
        elif obj_bound > obj_val:
            obj_bound = obj_val

        is_partial = breakdown.unallocated_count > 0
        alloc_status = "invalid" if violations else ("partial" if is_partial else "complete")
        unalloc_list, res_summary = build_resource_summary_and_reasons(
            problem,
            assignments,
            heater_assignments=heater_assignments,
            status=status_name if not violations else "INVALID",
        )
        all_warnings = list(warnings)
        if is_partial and not violations:
            all_warnings.append(
                DiagnosticIssue(
                    code="PARTIAL_ALLOCATION",
                    severity="warning",
                    message=(
                        f"Best-possible CP-SAT safely seated {len(assignments)}/{len(active_guests)} guests; "
                        f"{breakdown.unallocated_count} guest(s) await suitable capacity."
                    ),
                    suggestion="Review unallocated guest reasons and resource recommendations below.",
                )
            )
        n_vars, n_cons = _model_counts()
        return SeatingSolution(
            solver_name="CP-SAT",
            status=status_name if not violations else "INVALID",
            feasible=len(violations) == 0,
            allocation_mode=eff_mode,
            allocation_status=alloc_status,
            assignments=assignments,
            heater_assignments=heater_assignments,
            unallocated_guests=unalloc_list,
            resource_summary=res_summary,
            solve_time_ms=elapsed_ms,
            breakdown=breakdown,
            hard_violations=violations,
            warnings=all_warnings,
            objective_value=obj_val,
            objective_bound=round(obj_bound, 4),
            optimality_gap=_compute_optimality_gap(obj_val, obj_bound),
            optimisation_mode=mode,
            movement_stage_status=movement_stage_status,
            proven_minimum_movement=proven_min_move,
            num_variables=n_vars,
            num_constraints=n_cons,
        )

    # -----------------------------------------------------------------------
    # Mode A: Lexicographic (Two-Stage Minimum-Disruption Optimisation)
    # -----------------------------------------------------------------------
    if mode == "lexicographic" and has_previous_seating:
        stage1_limit = max(0.5, time_limit_seconds * 0.5)
        if rescue_cold_elderly and comfort_miss_terms:
            s1_obj: cp_model.LinearExpr | int = 5_000 * comfort_priority_expr + movement_expr
            if is_best_possible:
                s1_obj = 10_000_000 * wc_unalloc_expr + 100_000 * gen_unalloc_expr + s1_obj
            model.Minimize(s1_obj)
        elif is_best_possible:
            model.Minimize(
                100_000 * wc_unalloc_expr + 10_000 * gen_unalloc_expr + movement_expr
            )
        else:
            model.Minimize(movement_expr)
        apply_hints_from_assignments(warm_start_assignments)

        solver1 = _make_solver(stage1_limit)
        s1_code = solver1.Solve(model)
        s1_status = solver1.StatusName(s1_code)

        if s1_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            n_vars, n_cons = _model_counts()
            return SeatingSolution(
                solver_name="CP-SAT",
                status=s1_status,
                feasible=False,
                allocation_mode=eff_mode,
                allocation_status="infeasible" if s1_code == cp_model.INFEASIBLE else "unresolved",
                assignments={},
                solve_time_ms=elapsed_ms,
                diagnostics=[_non_solution_diagnostic(s1_code, s1_status, stage1_limit)],
                warnings=warnings,
                optimisation_mode="lexicographic",
                movement_stage_status=s1_status,
                proven_minimum_movement=False,
                num_variables=n_vars,
                num_constraints=n_cons,
            )

        stage1_assignments = extract_assignments(solver1)
        stage1_heaters = extract_heaters(solver1, stage1_assignments)
        proven_min_move = s1_code == cp_model.OPTIMAL

        ach_wc = sum(solver1.Value(v) for v in wc_unalloc_vars)
        ach_gen = sum(solver1.Value(v) for v in gen_unalloc_vars)
        ach_moves = sum(
            1
            for g in active_guests
            if g.previous_table is not None
            and g.id in stage1_assignments
            and stage1_assignments[g.id] != g.previous_table
        )

        if is_best_possible:
            if wc_unalloc_vars:
                model.Add(wc_unalloc_expr <= ach_wc)
            if gen_unalloc_vars:
                model.Add(gen_unalloc_expr <= ach_gen)
        if rescue_cold_elderly and comfort_miss_terms:
            ach_comfort_count = sum(solver1.Value(v) for v in comfort_miss_terms)
            ach_comfort_priority = sum(
                c * solver1.Value(v) for v, c in zip(comfort_miss_terms, comfort_priority_coeffs)
            )
            model.Add(comfort_misses_expr <= max(0, ach_comfort_count))
            model.Add(comfort_priority_expr <= max(0, ach_comfort_priority))
        model.Add(movement_expr <= ach_moves)
        s1_move_bound = float(ach_moves) if s1_code == cp_model.OPTIMAL else 0.0

        pref_vars, pref_coeffs, pref_const = build_preference_terms()
        apply_hints_from_assignments(stage1_assignments, stage1_heaters)

        elapsed_s1 = time.perf_counter() - start
        remaining_limit = max(0.5, time_limit_seconds - elapsed_s1)

        if pref_vars:
            model.Minimize(cp_model.LinearExpr.WeightedSum(pref_vars, pref_coeffs) + pref_const)
            solver2 = _make_solver(remaining_limit)
            s2_code = solver2.Solve(model)

            if s2_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                assignments = extract_assignments(solver2)
                heater_assignments = extract_heaters(solver2, assignments)
                pref_bound = float(solver2.BestObjectiveBound())
                final_status = (
                    "OPTIMAL"
                    if (s1_code == cp_model.OPTIMAL and s2_code == cp_model.OPTIMAL)
                    else "FEASIBLE"
                )
            else:
                assignments = stage1_assignments
                heater_assignments = stage1_heaters
                pref_bound = float(pref_const)
                final_status = "FEASIBLE"
        else:
            assignments = stage1_assignments
            heater_assignments = stage1_heaters
            pref_bound = float(pref_const)
            final_status = s1_status

        return _finalize_solution(
            assignments=assignments,
            heater_assignments=heater_assignments,
            status_name=final_status,
            obj_bound=pref_bound + weights.guest_movement * s1_move_bound,
            movement_stage_status=s1_status,
            proven_min_move=proven_min_move,
        )

    # -----------------------------------------------------------------------
    # Mode B: Hierarchical Best-Possible Allocation (Wheelchair -> Elderly+Heater)
    # -----------------------------------------------------------------------
    s1_optimal = True
    stage_hint_assigns = warm_start_assignments
    stage_hint_heaters: list[int] | None = None

    if (is_best_possible and (wc_unalloc_vars or gen_unalloc_vars or comfort_miss_terms)) or (
        _prioritize_comfort and comfort_miss_terms and not (mode == "lexicographic" and has_previous_seating)
    ):
        tier1_limit = min(max(0.6, time_limit_seconds * 0.35), 2.5)
        tier1_terms: cp_model.LinearExpr | int = comfort_priority_expr
        if is_best_possible:
            tier1_terms = 10_000_000 * wc_unalloc_expr + gen_unalloc_priority_expr + tier1_terms
        model.Minimize(tier1_terms)
        apply_hints_from_assignments(warm_start_assignments)

        solver1 = _make_solver(tier1_limit)
        s1_code = solver1.Solve(model)
        s1_status = solver1.StatusName(s1_code)

        if s1_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            n_vars, n_cons = _model_counts()
            return SeatingSolution(
                solver_name="CP-SAT",
                status=s1_status,
                feasible=False,
                allocation_mode=eff_mode,
                allocation_status="infeasible" if s1_code == cp_model.INFEASIBLE else "unresolved",
                assignments={},
                solve_time_ms=elapsed_ms,
                diagnostics=[_non_solution_diagnostic(s1_code, s1_status, tier1_limit)],
                warnings=warnings,
                optimisation_mode=mode,
                num_variables=n_vars,
                num_constraints=n_cons,
            )

        s1_optimal = s1_code == cp_model.OPTIMAL
        stage_hint_assigns = extract_assignments(solver1)
        stage_hint_heaters = extract_heaters(solver1, stage_hint_assigns)

        ach_wc = sum(solver1.Value(v) for v in wc_unalloc_vars)
        ach_gen = sum(solver1.Value(v) for v in gen_unalloc_vars)
        ach_comfort_count = sum(solver1.Value(v) for v in comfort_miss_terms)
        ach_comfort_priority = sum(
            c * solver1.Value(v) for v, c in zip(comfort_miss_terms, comfort_priority_coeffs)
        )
        ach_gen_priority = sum(
            c * solver1.Value(v) for v, c in zip(gen_unalloc_vars, gen_unalloc_coeffs)
        )

        if wc_unalloc_vars:
            model.Add(wc_unalloc_expr <= ach_wc)
        if gen_unalloc_vars:
            model.Add(gen_unalloc_expr <= ach_gen)
            model.Add(gen_unalloc_priority_expr <= ach_gen_priority)
        if comfort_miss_terms:
            model.Add(comfort_misses_expr <= max(0, ach_comfort_count))
            model.Add(comfort_priority_expr <= max(0, ach_comfort_priority))

    # -----------------------------------------------------------------------
    # Mode B2: Priority 3 (Family -> Dual WC+Elderly Co-Location & Known Elderly) > Priority 4 (Diplomacy)
    # -----------------------------------------------------------------------
    pref_vars, pref_coeffs, pref_const = build_preference_terms()
    fam_split_vars_only = [sv for sv, _ in split_vars_meta]

    # Dual table co-location: accessible + near_heater tables should group wheelchair + elderly together
    dual_coloc_vars: list[cp_model.IntVar] = []
    wc_active_ids = [g.id for g in active_guests if g.wheelchair]
    eld_non_wc_ids = [g.id for g in active_guests if (g.elderly or g.grandparent) and not g.wheelchair]
    if wc_active_ids and eld_non_wc_ids:
        for t in avail_tables:
            if not (t.accessible and (t.near_heater or t.id in mv_heat)):
                continue
            wc_at_t = [gid for gid in wc_active_ids if (gid, t.id) in x]
            eld_at_t = [gid for gid in eld_non_wc_ids if (gid, t.id) in x]
            if not wc_at_t or not eld_at_t:
                continue
            wc_here = model.NewBoolVar(f"dual_wc_t{t.id}")
            eld_here = model.NewBoolVar(f"dual_eld_t{t.id}")
            for gid in wc_at_t:
                model.AddImplication(x[(gid, t.id)], wc_here)
            for gid in eld_at_t:
                model.AddImplication(x[(gid, t.id)], eld_here)
            model.Add(wc_here <= cp_model.LinearExpr.Sum([x[(gid, t.id)] for gid in wc_at_t]))
            model.Add(eld_here <= cp_model.LinearExpr.Sum([x[(gid, t.id)] for gid in eld_at_t]))
            solo_dual = model.NewBoolVar(f"dual_solo_t{t.id}")
            # solo_dual == 1 if wheelchair sits at dual table without any elderly companion
            model.AddBoolOr([wc_here.Not(), eld_here, solo_dual])
            dual_coloc_vars.append(solo_dual)

    # Known elderly acquaintances: group elderly who share family, social circle, or positive bond
    known_eld_apart_vars: list[cp_model.IntVar] = []
    for a, b in known_eld_pairs[:200]:
        tids_a = set(eligible_tables_for_guest.get(a, ()))
        tids_b = set(eligible_tables_for_guest.get(b, ()))
        common_tids = tids_a & tids_b
        if not common_tids:
            continue
        eld_apart = model.NewBoolVar(f"eld_apart_{a}_{b}")
        for tid in tids_a:
            if tid in tids_b:
                model.AddBoolOr([x[(a, tid)].Not(), x[(b, tid)], eld_apart])
            else:
                model.AddImplication(x[(a, tid)], eld_apart)
        for tid in tids_b:
            if tid in tids_a:
                model.AddBoolOr([x[(b, tid)].Not(), x[(a, tid)], eld_apart])
            else:
                model.AddImplication(x[(b, tid)], eld_apart)
        if is_best_possible:
            if a in unalloc:
                model.AddImplication(unalloc[a], eld_apart)
            if b in unalloc:
                model.AddImplication(unalloc[b], eld_apart)
        known_eld_apart_vars.append(eld_apart)

    has_priority_guard = bool(fam_split_vars_only or dual_coloc_vars or known_eld_apart_vars)
    if has_priority_guard and (time_limit_seconds - (time.perf_counter() - start)) > 0.45:
        tier2_budget = min(max(0.4, (time_limit_seconds - (time.perf_counter() - start)) * 0.4), 1.4)
        base_pref_expr: cp_model.LinearExpr | int = (
            cp_model.LinearExpr.WeightedSum(pref_vars, pref_coeffs) + pref_const
            if pref_vars
            else pref_const
        )
        p_expr: cp_model.LinearExpr | int = base_pref_expr
        if fam_split_vars_only:
            p_expr = p_expr + 10_000 * cp_model.LinearExpr.Sum(fam_split_vars_only)
        if dual_coloc_vars:
            p_expr = p_expr + 300 * cp_model.LinearExpr.Sum(dual_coloc_vars)
        if known_eld_apart_vars:
            p_expr = p_expr + 150 * cp_model.LinearExpr.Sum(known_eld_apart_vars)
        if cfg.minimum_movement and weights.guest_movement > 0 and has_previous_seating:
            p_expr = p_expr + weights.guest_movement * movement_expr

        model.Minimize(p_expr)
        apply_hints_from_assignments(stage_hint_assigns, stage_hint_heaters)
        solver_p = _make_solver(tier2_budget)
        sp_code = solver_p.Solve(model)
        if sp_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            stage_hint_assigns = extract_assignments(solver_p)
            stage_hint_heaters = extract_heaters(solver_p, stage_hint_assigns)
            if fam_split_vars_only:
                ach_fam_splits = sum(solver_p.Value(v) for v in fam_split_vars_only)
                model.Add(cp_model.LinearExpr.Sum(fam_split_vars_only) <= ach_fam_splits)
            if dual_coloc_vars:
                ach_dual = sum(solver_p.Value(v) for v in dual_coloc_vars)
                model.Add(cp_model.LinearExpr.Sum(dual_coloc_vars) <= ach_dual)
            if known_eld_apart_vars:
                ach_eld_apart = sum(solver_p.Value(v) for v in known_eld_apart_vars)
                model.Add(cp_model.LinearExpr.Sum(known_eld_apart_vars) <= ach_eld_apart)

    # -----------------------------------------------------------------------
    # Mode C: Secondary Weighted Soft Preferences (Heater Cost, Cohesion, Diplomacy, Social)
    # -----------------------------------------------------------------------
    has_objective = (
        bool(pref_vars)
        or pref_const > 0
        or (cfg.minimum_movement and weights.guest_movement > 0 and has_previous_seating)
    )

    if has_objective:
        weighted_expr: cp_model.LinearExpr | int = (
            cp_model.LinearExpr.WeightedSum(pref_vars, pref_coeffs) + pref_const
            if pref_vars
            else pref_const
        )
        if cfg.minimum_movement and weights.guest_movement > 0 and has_previous_seating:
            weighted_expr = weighted_expr + weights.guest_movement * movement_expr
        model.Minimize(weighted_expr)

    apply_hints_from_assignments(stage_hint_assigns, stage_hint_heaters)

    elapsed_so_far = time.perf_counter() - start
    remaining_budget = max(0.5, time_limit_seconds - elapsed_so_far) if is_best_possible else time_limit_seconds
    solver = _make_solver(remaining_budget)

    status_code = solver.Solve(model)
    status_name = solver.StatusName(status_code)

    if status_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        if is_best_possible and stage_hint_assigns is not None:
            return _finalize_solution(
                assignments=stage_hint_assigns,
                heater_assignments=stage_hint_heaters or _select_greedy_movable_heaters(problem, stage_hint_assigns),
                status_name="FEASIBLE",
                obj_bound=float(pref_const),
                movement_stage_status="OPTIMAL" if (mode == "lexicographic" and not has_previous_seating) else None,
                proven_min_move=(mode == "lexicographic" and not has_previous_seating),
            )
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        n_vars, n_cons = _model_counts()
        return SeatingSolution(
            solver_name="CP-SAT",
            status=status_name,
            feasible=False,
            allocation_mode=eff_mode,
            allocation_status="infeasible" if status_code == cp_model.INFEASIBLE else "unresolved",
            assignments={},
            solve_time_ms=elapsed_ms,
            diagnostics=[_non_solution_diagnostic(status_code, status_name, time_limit_seconds)],
            warnings=warnings,
            optimisation_mode=mode,
            movement_stage_status=status_name if mode == "lexicographic" else None,
            proven_minimum_movement=False,
            num_variables=n_vars,
            num_constraints=n_cons,
        )

    assignments = extract_assignments(solver)
    heater_assignments = extract_heaters(solver, assignments)
    final_status = (
        "OPTIMAL" if (s1_optimal and status_code == cp_model.OPTIMAL) else (
            "FEASIBLE" if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE) else status_name
        )
    )
    obj_bound = float(solver.BestObjectiveBound()) if has_objective else 0.0
    return _finalize_solution(
        assignments=assignments,
        heater_assignments=heater_assignments,
        status_name=final_status,
        obj_bound=obj_bound,
        movement_stage_status="OPTIMAL" if (mode == "lexicographic" and not has_previous_seating) else None,
        proven_min_move=(
            (final_status == "OPTIMAL" and not any(
                g.previous_table is not None and assignments.get(g.id) != g.previous_table
                for g in active_guests
            ))
            or (mode == "lexicographic" and not has_previous_seating)
        ),
    )
