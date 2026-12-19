"""Baseline Greedy solver for Shunya Generalised Seating Platform."""

from __future__ import annotations

import time
from collections import defaultdict

from .models import DiagnosticIssue, Guest, SeatingProblem, SeatingSolution
from .validator import (
    analyze_resource_shortages,
    build_resource_summary_and_reasons,
    evaluate_solution,
    validate_and_diagnose,
)


def _select_greedy_movable_heaters(
    problem: SeatingProblem,
    assignments: dict[int, int],
) -> list[int]:
    """Greedily activate eligible movable heaters on occupied unheated tables with warm-needing guests."""
    mv_avail = max(0, int(getattr(problem.event_config, "available_movable_heaters", 0) or 0))
    per_unit = max(1, int(getattr(problem.event_config, "heater_tables_per_unit", 1) or 1))
    max_tables = mv_avail * per_unit
    if max_tables <= 0 or not assignments:
        return []

    cfg = problem.constraints
    weights = problem.weights
    guest_map = problem.active_guest_map()
    table_map = problem.table_map()

    mandatory_tables: set[int] = set()
    table_warm_benefit: dict[int, int] = defaultdict(int)
    for gid, tid in assignments.items():
        g = guest_map.get(gid)
        t = table_map.get(tid)
        if not g or not t or not t.available or t.near_heater:
            continue
        if not getattr(t, "movable_heater_eligible", True):
            continue
        if g.has_mandatory_warmth(cfg):
            mandatory_tables.add(tid)
        if g.grandparent:
            table_warm_benefit[tid] += max(1, weights.grandparent_comfort_miss + weights.elderly_no_heater)
        elif g.elderly:
            table_warm_benefit[tid] += max(1, weights.elderly_no_heater)
        elif g.prefers_warm:
            table_warm_benefit[tid] += max(1, weights.warm_preference)

    chosen: list[int] = sorted(mandatory_tables)[:max_tables]
    chosen_set = set(chosen)

    # Sort remaining candidate tables by warm comfort benefit descending
    candidates = [
        (benefit, tid)
        for tid, benefit in table_warm_benefit.items()
        if tid not in chosen_set and benefit > 0
    ]
    candidates.sort(key=lambda item: (-item[0], item[1]))

    # Activate extra tables only while within budget and avoiding wasteful heater units
    unit_cost = max(0, int(getattr(weights, "heater_unit_cost", 15) or 0))
    idx = 0
    while len(chosen) < max_tables and idx < len(candidates):
        # Check if next group up to per_unit justifies activating a unit
        if len(chosen) % per_unit == 0:
            batch = candidates[idx : min(idx + per_unit, len(candidates))]
            batch_benefit = sum(b for b, _ in batch)
            if batch_benefit <= unit_cost:
                break
        _, tid = candidates[idx]
        chosen.append(tid)
        idx += 1

    return sorted(chosen)


def solve_greedy(
    problem: SeatingProblem,
    *,
    allocation_mode: str | None = None,
) -> SeatingSolution:
    """Assign guests sequentially using a deterministic most-constrained-first greedy heuristic.

    Consumes the exact same generalised `SeatingProblem`, `ConstraintConfig`, and `SolverWeights`
    as CP-SAT, treating `must_sit_with` mandatory groups as indivisible atomic placement blocks,
    and supporting graceful partial best-possible allocation alongside strict complete mode.
    """
    start = time.perf_counter()

    eff_mode = (allocation_mode or problem.event_config.allocation_mode or "best_possible").strip().lower()
    if eff_mode not in ("best_possible", "strict"):
        eff_mode = "best_possible"
    is_best_possible = eff_mode == "best_possible"

    issues = validate_and_diagnose(problem, allocation_mode=eff_mode)
    warnings = analyze_resource_shortages(problem) if is_best_possible else []

    if issues:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return SeatingSolution(
            solver_name="Greedy",
            status="INFEASIBLE",
            feasible=False,
            allocation_mode=eff_mode,
            allocation_status="infeasible",
            assignments={},
            solve_time_ms=elapsed_ms,
            diagnostics=issues,
            warnings=warnings,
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

    # Pre-resolve sparse diplomacy rules (zero overhead when empty)
    active_dip_rules = problem.active_diplomacy_rules()
    zone_map = problem.venue_zone_buckets() if active_dip_rules else {}
    zone_occupants: dict[str, set[int]] = defaultdict(set)
    dip_allowed_tables: dict[int, set[int]] = {}
    dip_hard_together_groups: list[list[int]] = []
    dip_resolved: list[dict] = []

    for r_idx, rule in enumerate(active_dip_rules):
        src = problem.resolve_diplomacy_selector(
            rule.source_family_id, rule.source_group, rule.source_guest_ids
        )
        tgt = problem.resolve_diplomacy_selector(
            rule.target_family_id, rule.target_group, rule.target_guest_ids
        )
        src_set = set(src)
        tgt_set = set(tgt)
        members = sorted(src_set | tgt_set)
        member_set = set(members)
        vip_members = src if src else tgt
        vip_elig_tids: set[int] | None = None
        if rule.rule_type == "vip_protocol" and vip_members:
            if rule.pinned_table_id is not None:
                vip_elig_tids = {rule.pinned_table_id}
            elif rule.target_zones:
                tz_set = {z.lower() for z in rule.target_zones}
                vip_elig_tids = {
                    t.id
                    for t in avail_tables
                    if ((t.zone or "").strip().lower() in tz_set or zone_map.get(t.id, "") in tz_set)
                }
            else:
                vip_elig_tids = {t.id for t in avail_tables if t.distance_from_stage <= 1}
            if rule.enforcement == "hard":
                for gid in vip_members:
                    if gid in dip_allowed_tables:
                        dip_allowed_tables[gid] &= vip_elig_tids
                    else:
                        dip_allowed_tables[gid] = set(vip_elig_tids)
        elif rule.rule_type == "must_sit_together" and rule.enforcement == "hard" and len(members) >= 2:
            dip_hard_together_groups.append(members)

        dip_resolved.append(
            {
                "rule": rule,
                "src": src_set,
                "tgt": tgt_set,
                "members": member_set,
                "vip_members": set(vip_members),
                "vip_elig_tids": vip_elig_tids,
                "used_tables": set(),
                "src_zones": set(),
                "tgt_zones": set(),
                "violated_tables": set(),
                "violated_zones": set(),
            }
        )

    # Mandatory sit-together connected components (must_sit_with + hard diplomacy must_sit_together)
    uf_parent: dict[int, int] = {}

    def _uf_find(x_id: int) -> int:
        while uf_parent.get(x_id, x_id) != x_id:
            uf_parent[x_id] = uf_parent.get(uf_parent[x_id], uf_parent[x_id])
            x_id = uf_parent[x_id]
        return x_id

    def _uf_union(a_id: int, b_id: int) -> None:
        ra, rb = _uf_find(a_id), _uf_find(b_id)
        if ra != rb:
            if ra < rb:
                uf_parent[rb] = ra
            else:
                uf_parent[ra] = rb

    for comp_ids in problem.mandatory_grouping_components():
        if len(comp_ids) >= 2:
            lead = comp_ids[0]
            for other in comp_ids[1:]:
                _uf_union(lead, other)
    for grp_ids in dip_hard_together_groups:
        if len(grp_ids) >= 2:
            lead = grp_ids[0]
            for other in grp_ids[1:]:
                _uf_union(lead, other)

    merged_comps: dict[int, list[int]] = defaultdict(list)
    for gid in uf_parent:
        if gid in guest_map:
            merged_comps[_uf_find(gid)].append(gid)
    # Include roots that may not be keys in uf_parent
    all_grouped_roots = set(merged_comps.keys())
    for grp_src in list(problem.mandatory_grouping_components()) + dip_hard_together_groups:
        for gid in grp_src:
            if gid in guest_map:
                root = _uf_find(gid)
                if gid not in merged_comps[root]:
                    merged_comps[root].append(gid)
                all_grouped_roots.add(root)

    comp_by_guest: dict[int, list[Guest]] = {}
    for root in all_grouped_roots:
        c_ids = sorted(set(merged_comps[root]))
        if len(c_ids) >= 2:
            comp_guests = [guest_map[gid] for gid in c_ids if gid in guest_map]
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
        if active_dip_rules:
            z = zone_map.get(tid)
            if z is not None:
                zone_occupants[z].add(g.id)
            for dr in dip_resolved:
                if g.id in dr["members"]:
                    dr["used_tables"].add(tid)
                if z is not None:
                    if g.id in dr["src"]:
                        dr["src_zones"].add(z)
                    if g.id in dr["tgt"]:
                        dr["tgt_zones"].add(z)
                if dr["rule"].rule_type == "must_stay_separate":
                    occ = table_occupants[tid]
                    s_here = dr["src"] & occ
                    t_here = dr["tgt"] & occ
                    if s_here and t_here and (len(s_here | t_here) >= 2 or s_here != t_here):
                        dr["violated_tables"].add(tid)
                elif dr["rule"].rule_type == "keep_distance" and z is not None:
                    if z in dr["src_zones"] and z in dr["tgt_zones"]:
                        dr["violated_zones"].add(z)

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

    mv_avail = max(0, int(getattr(problem.event_config, "available_movable_heaters", 0) or 0))
    per_unit = max(1, int(getattr(problem.event_config, "heater_tables_per_unit", 1) or 1))
    max_mv_tables = mv_avail * per_unit
    reserved_mv_tables: set[int] = set()
    # Account for locked guests who require mandatory warmth on unheated eligible tables
    for gid, tid in assignments.items():
        g_locked = guest_map.get(gid)
        t_locked = next((tb for tb in avail_tables if tb.id == tid), None)
        if g_locked and t_locked and g_locked.has_mandatory_warmth(cfg) and not t_locked.near_heater:
            if getattr(t_locked, "movable_heater_eligible", True) and len(reserved_mv_tables) < max_mv_tables:
                reserved_mv_tables.add(tid)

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

    dip_involved_ids: set[int] = set()
    for dr in dip_resolved:
        dip_involved_ids |= dr["members"]

    def unit_priority(unit: list[Guest]) -> tuple[int, int, int, int, int, int, int, int, str, int]:
        has_vip_pin = any(g.id in dip_allowed_tables for g in unit)
        has_wc = any(g.wheelchair for g in unit)
        has_mand_warm = any(g.has_mandatory_warmth(cfg) or g.has_mandatory_draught_free(cfg) for g in unit)
        has_gp = any(g.grandparent for g in unit)
        has_dip = any(g.id in dip_involved_ids for g in unit)
        has_valid_prev = any(
            g.previous_table is not None and g.previous_table in remaining_cap for g in unit
        )
        conf_deg = sum(len(conflict_adj[g.id]) for g in unit)
        has_eld = any(g.needs_warmth() for g in unit)
        return (
            0 if has_vip_pin else 1,
            0 if has_wc else 1,
            0 if has_mand_warm else 1,
            0 if len(unit) > 1 else 1,
            0 if (has_gp or has_eld) else 1,
            0 if has_dip else 1,
            0 if has_valid_prev else 1,
            -conf_deg,
            unit[0].family_id or "",
            unit[0].id,
        )

    unassigned_units.sort(key=unit_priority)

    remaining_wc_guests = sum(1 for u in unassigned_units for g in u if g.wheelchair)
    remaining_warm_guests = sum(1 for u in unassigned_units for g in u if g.needs_warmth())

    # 3. Greedily commit each atomic unit to the lowest marginal penalty valid table
    unplaced_guests: list[Guest] = []
    for unit in unassigned_units:
        unit_wc_cnt = sum(1 for g in unit if g.wheelchair)
        unit_warm_cnt = sum(1 for g in unit if g.needs_warmth())

        best_table_id: int | None = None
        best_key: tuple[int, int, int, int] | None = None

        need_space = sum(max(1, g.space_required) for g in unit)
        need_wc = unit_wc_cnt
        need_mand_warm = any(g.has_mandatory_warmth(cfg) for g in unit)
        need_mand_draught = any(g.has_mandatory_draught_free(cfg) for g in unit)
        unit_ids = {g.id for g in unit}
        lead_fam_id = next(
            (g.family_id for g in unit if g.family_id in families), None
        )
        remaining_fam_members = (
            sum(1 for mid in families[lead_fam_id] if mid not in assignments)
            if lead_fam_id
            else 0
        )

        # Pre-filter diplomacy rules relevant to this unit (usually 0 rules!)
        unit_dip_rules = [dr for dr in dip_resolved if dr["members"] & unit_ids] if active_dip_rules else []

        for t in avail_tables:
            if remaining_cap[t.id] < need_space:
                continue
            if cfg.wheelchair_accessibility and need_wc > 0 and (
                not t.accessible or remaining_wc_spots[t.id] < need_wc
            ):
                continue
            has_heater_capacity = t.near_heater or t.id in reserved_mv_tables or (
                getattr(t, "movable_heater_eligible", True) and len(reserved_mv_tables) < max_mv_tables
            )
            if need_mand_warm and not has_heater_capacity:
                continue
            if need_mand_draught and not t.draught_free:
                continue
            if any(conflict_adj[g.id] & table_occupants[t.id] for g in unit):
                continue

            # Hard diplomacy rule checks for this unit at table t
            dip_hard_blocked = False
            if unit_dip_rules:
                tz = zone_map.get(t.id)
                for g in unit:
                    allowed = dip_allowed_tables.get(g.id)
                    if allowed is not None and t.id not in allowed:
                        dip_hard_blocked = True
                        break
                if not dip_hard_blocked:
                    for dr in unit_dip_rules:
                        rule = dr["rule"]
                        if rule.enforcement != "hard":
                            continue
                        if rule.rule_type == "must_stay_separate":
                            cand_occ = table_occupants[t.id] | unit_ids
                            s_here = dr["src"] & cand_occ
                            t_here = dr["tgt"] & cand_occ
                            if s_here and t_here and (len(s_here | t_here) >= 2 or s_here != t_here):
                                dip_hard_blocked = True
                                break
                        elif rule.rule_type == "keep_distance" and tz is not None:
                            u_in_src = bool(unit_ids & dr["src"])
                            u_in_tgt = bool(unit_ids & dr["tgt"])
                            if (u_in_src and tz in dr["tgt_zones"]) or (u_in_tgt and tz in dr["src_zones"]) or (u_in_src and u_in_tgt):
                                dip_hard_blocked = True
                                break
                        elif rule.rule_type == "prefer_proximity" and tz is not None:
                            existing_zones = dr["src_zones"] | dr["tgt_zones"]
                            if existing_zones and tz not in existing_zones:
                                dip_hard_blocked = True
                                break
            if dip_hard_blocked:
                continue

            penalty = 0
            positive_friends_at_t = 0
            joins_existing_group = False

            # Soft diplomacy rule marginal penalties for this unit at table t
            if unit_dip_rules:
                tz = zone_map.get(t.id)
                for dr in unit_dip_rules:
                    rule = dr["rule"]
                    if rule.enforcement != "soft" or rule.weight <= 0:
                        continue
                    if rule.rule_type == "must_sit_together":
                        if dr["used_tables"]:
                            if t.id not in dr["used_tables"]:
                                penalty += rule.weight
                            else:
                                joins_existing_group = True
                    elif rule.rule_type == "must_stay_separate":
                        if t.id not in dr["violated_tables"]:
                            cand_occ = table_occupants[t.id] | unit_ids
                            s_here = dr["src"] & cand_occ
                            t_here = dr["tgt"] & cand_occ
                            if s_here and t_here and (len(s_here | t_here) >= 2 or s_here != t_here):
                                penalty += rule.weight
                    elif rule.rule_type == "prefer_proximity" and tz is not None:
                        u_in_src = bool(unit_ids & dr["src"])
                        u_in_tgt = bool(unit_ids & dr["tgt"])
                        other_zones = (dr["tgt_zones"] if u_in_src else set()) | (
                            dr["src_zones"] if u_in_tgt else set()
                        )
                        if other_zones:
                            if tz not in other_zones:
                                penalty += rule.weight
                            else:
                                joins_existing_group = True
                    elif rule.rule_type == "keep_distance" and tz is not None:
                        if tz not in dr["violated_zones"]:
                            u_in_src = bool(unit_ids & dr["src"])
                            u_in_tgt = bool(unit_ids & dr["tgt"])
                            if (u_in_src and tz in dr["tgt_zones"]) or (u_in_tgt and tz in dr["src_zones"]) or (u_in_src and u_in_tgt):
                                penalty += rule.weight
                    elif rule.rule_type == "vip_protocol":
                        vip_in_unit = unit_ids & dr["vip_members"]
                        if vip_in_unit:
                            if rule.pinned_table_id is not None:
                                if t.id != rule.pinned_table_id:
                                    penalty += rule.weight * len(vip_in_unit)
                            elif rule.target_zones:
                                if dr["vip_elig_tids"] is not None and t.id not in dr["vip_elig_tids"]:
                                    penalty += rule.weight * len(vip_in_unit)
                            else:
                                if t.distance_from_stage > 1:
                                    penalty += rule.weight * (t.distance_from_stage - 1) * len(vip_in_unit)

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
            t_can_mv_heat = (
                t.id in reserved_mv_tables
                or (getattr(t, "movable_heater_eligible", True) and len(reserved_mv_tables) < max_mv_tables)
            )
            t_is_warm = t.near_heater or t_can_mv_heat
            for g in unit:
                if cfg.comfort_preferences:
                    if g.elderly and not t.near_heater:
                        if t_can_mv_heat:
                            # Prefer fixed heated over movable, and movable over cold
                            penalty += min(weights.elderly_no_heater // 3, weights.heater_unit_cost)
                        else:
                            penalty += weights.elderly_no_heater
                    if g.prefers_warm and not t.near_heater and not t_can_mv_heat:
                        penalty += weights.warm_preference
                    if g.grandparent and (not t_is_warm or not t.draught_free):
                        penalty += weights.grandparent_comfort_miss
                    if g.draught_sensitive and not t.draught_free:
                        penalty += weights.draught_preference
                    if weights.comfort_facility > 0:
                        for pref in g.comfort_preferences:
                            if pref not in ("heater", "draught_free") and pref not in facs_at_t:
                                penalty += weights.comfort_facility

                # Resource conservation tie-breakers: preserve scarce accessible/heated seats while priority guests remain
                if not g.wheelchair and t.accessible and remaining_wc_guests > 0:
                    penalty += 25
                if not g.needs_warmth() and t.near_heater and remaining_warm_guests > 0:
                    penalty += 15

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

        remaining_wc_guests = max(0, remaining_wc_guests - unit_wc_cnt)
        remaining_warm_guests = max(0, remaining_warm_guests - unit_warm_cnt)

        if best_table_id is None:
            unplaced_guests.extend(unit)
            continue

        chosen_table = next((tb for tb in avail_tables if tb.id == best_table_id), None)
        if chosen_table and need_mand_warm and not chosen_table.near_heater:
            reserved_mv_tables.add(best_table_id)

        for g in unit:
            _assign_guest(g, best_table_id)

    heater_assignments = _select_greedy_movable_heaters(problem, assignments)
    # Guarantee any mandatory warmth table stayed in heater_assignments
    for tid in sorted(reserved_mv_tables):
        if tid not in heater_assignments and len(heater_assignments) < max_mv_tables:
            heater_assignments.append(tid)
    heater_assignments = sorted(set(heater_assignments))

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    violations, breakdown = evaluate_solution(
        problem,
        assignments,
        heater_assignments=heater_assignments,
        allow_partial=is_best_possible,
    )
    unallocated_details, resource_summary = build_resource_summary_and_reasons(
        problem,
        assignments,
        heater_assignments=heater_assignments,
        status="FEASIBLE" if not violations else "INVALID",
    )

    if unplaced_guests and not is_best_possible:
        names = ", ".join(f"#{g.id} ({g.name})" for g in unplaced_guests[:5])
        if len(unplaced_guests) > 5:
            names += f" and {len(unplaced_guests) - 5} more"
        return SeatingSolution(
            solver_name="Greedy",
            status="INCOMPLETE",
            feasible=False,
            allocation_mode=eff_mode,
            allocation_status="infeasible",
            assignments=assignments,
            heater_assignments=heater_assignments,
            unallocated_guests=unallocated_details,
            resource_summary=resource_summary,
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
            warnings=warnings,
        )

    alloc_status = (
        "invalid"
        if violations
        else ("partial" if unplaced_guests else "complete")
    )
    if unplaced_guests and is_best_possible and not violations:
        warnings = list(warnings) + [
            DiagnosticIssue(
                code="PARTIAL_ALLOCATION",
                severity="warning",
                message=(
                    f"Best-possible Greedy safely seated {len(assignments)}/{len(active_guests)} guests; "
                    f"{len(unplaced_guests)} guest(s) await suitable capacity."
                ),
                suggestion="Review unallocated guest reasons and resource recommendations below.",
            )
        ]

    return SeatingSolution(
        solver_name="Greedy",
        status="FEASIBLE" if not violations else "INVALID",
        feasible=len(violations) == 0,
        allocation_mode=eff_mode,
        allocation_status=alloc_status,
        assignments=assignments,
        heater_assignments=heater_assignments,
        unallocated_guests=unallocated_details,
        resource_summary=resource_summary,
        solve_time_ms=elapsed_ms,
        breakdown=breakdown,
        hard_violations=violations,
        objective_value=float(breakdown.total_penalty),
        warnings=warnings,
    )
