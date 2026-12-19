"""Pre-solve input validation, infeasibility diagnostics, and unified solution verification."""

from __future__ import annotations

from collections import Counter
from typing import Any, Optional

from .models import DiagnosticIssue, ScoreBreakdown, SeatingProblem


def _effective_heater_capacity(problem: SeatingProblem) -> int:
    """Total heated seat-units possible using fixed heated tables plus movable heater inventory."""
    avail_tables = problem.available_tables()
    fixed_seats = sum(problem.effective_table_capacity(t) for t in avail_tables if t.near_heater)
    mv_units = max(0, int(getattr(problem.event_config, "available_movable_heaters", 0) or 0))
    if mv_units <= 0:
        return fixed_seats
    per_unit = max(1, int(getattr(problem.event_config, "heater_tables_per_unit", 1) or 1))
    max_mv_tables = mv_units * per_unit
    cold_eligible = sorted(
        (
            problem.effective_table_capacity(t)
            for t in avail_tables
            if not t.near_heater and getattr(t, "movable_heater_eligible", True)
        ),
        reverse=True,
    )
    return fixed_seats + sum(cold_eligible[:max_mv_tables])


def _effective_accessible_bays(problem: SeatingProblem) -> tuple[int, int]:
    """Return (accessible_seat_units, physical_wheelchair_bays) across genuinely available accessible tables."""
    avail_tables = problem.available_tables()
    acc_seats = sum(
        problem.effective_table_capacity(t)
        for t in avail_tables
        if t.accessible and (t.wheelchair_spots is None or t.wheelchair_spots > 0)
    )
    acc_bays = sum(
        min(
            problem.effective_table_capacity(t),
            (t.wheelchair_spots if t.wheelchair_spots is not None else problem.effective_table_capacity(t)),
        )
        for t in avail_tables
        if t.accessible
    )
    return acc_seats, acc_bays


def _split_diagnostics(
    problem: SeatingProblem,
) -> tuple[list[DiagnosticIssue], list[DiagnosticIssue]]:
    """Separate (fatal_structural_blockers, resource_shortage_warnings)."""
    fatal: list[DiagnosticIssue] = []
    warnings: list[DiagnosticIssue] = []

    # 1. Duplicate IDs & invalid capacities (always fatal)
    guest_counts = Counter(g.id for g in problem.guests)
    for gid, count in guest_counts.items():
        if count > 1:
            fatal.append(
                DiagnosticIssue(
                    code="DUPLICATE_GUEST_ID",
                    message=f"Guest ID {gid} appears {count} times.",
                    suggestion="Ensure every guest has a unique integer ID.",
                )
            )

    table_counts = Counter(t.id for t in problem.tables)
    for tid, count in table_counts.items():
        if count > 1:
            fatal.append(
                DiagnosticIssue(
                    code="DUPLICATE_TABLE_ID",
                    message=f"Table ID {tid} appears {count} times.",
                    suggestion="Ensure every table has a unique integer ID.",
                )
            )

    for t in problem.tables:
        if t.capacity < 0:
            fatal.append(
                DiagnosticIssue(
                    code="NEGATIVE_CAPACITY",
                    message=f"Table {t.id} has negative capacity ({t.capacity}).",
                    suggestion=f"Set capacity of Table {t.id} to 0 or greater.",
                )
            )

    active_guests = problem.active_guests()
    for g in active_guests:
        if g.id in g.conflicts:
            fatal.append(
                DiagnosticIssue(
                    code="SELF_CONFLICT",
                    message=f"Guest {g.id} ({g.name}) lists themselves in conflicts.",
                    suggestion=f"Remove {g.id} from Guest {g.id}'s conflicts list.",
                )
            )

    # 2. Total physical space capacity check
    avail_tables = problem.available_tables()
    total_guests = len(active_guests)
    total_space_required = sum(max(1, g.space_required) for g in active_guests)
    total_available_seats = sum(problem.effective_table_capacity(t) for t in avail_tables)
    reserved_total = sum(
        t.reserved_seats for t in avail_tables if problem.constraints.reserved_seats
    )
    if total_space_required > total_available_seats:
        deficit = total_space_required - total_available_seats
        unavailable_count = len(problem.tables) - len(avail_tables)
        res_hint = (
            f" ({reserved_total} seat(s) held in reserve)"
            if reserved_total > 0
            else ""
        )
        extra_hint = (
            f" or reopen unavailable table(s) ({unavailable_count} currently unavailable)"
            if unavailable_count > 0
            else ""
        )
        warnings.append(
            DiagnosticIssue(
                code="INSUFFICIENT_CAPACITY",
                message=(
                    f"{total_guests} active guests require {total_space_required} physical seat-unit(s), "
                    f"but only {total_available_seats} allocatable seat-unit(s) exist{res_hint} (short by {deficit})."
                ),
                suggestion=f"Add at least {deficit} more seat-unit(s){extra_hint}.",
            )
        )

    # 3. Wheelchair accessibility & physical bay capacity check
    wheelchair_guests = [g for g in active_guests if g.wheelchair]
    wheelchair_space_needed = sum(max(1, g.space_required) for g in wheelchair_guests)
    accessible_seats, accessible_wc_spots = _effective_accessible_bays(problem)
    if problem.constraints.wheelchair_accessibility and (
        wheelchair_space_needed > accessible_seats or len(wheelchair_guests) > accessible_wc_spots
    ):
        deficit_space = max(0, wheelchair_space_needed - accessible_seats)
        deficit_spots = max(0, len(wheelchair_guests) - accessible_wc_spots)
        warnings.append(
            DiagnosticIssue(
                code="INSUFFICIENT_ACCESSIBLE_CAPACITY",
                message=(
                    f"{len(wheelchair_guests)} wheelchair guest(s) need {wheelchair_space_needed} accessible "
                    f"seat-unit(s) and {len(wheelchair_guests)} wheelchair bay(s), but only "
                    f"{accessible_seats} accessible seat-unit(s) and {accessible_wc_spots} bay(s) are available."
                ),
                suggestion=(
                    f"Add accessible table(s) or increase wheelchair bays "
                    f"(need +{max(deficit_space, deficit_spots)} more accessible space/spots)."
                ),
            )
        )

    # 3b. Elderly / thermal comfort & explicit mandatory warmth/draught checks
    warm_guests = [g for g in active_guests if g.needs_warmth()]
    if warm_guests:
        warm_space_needed = sum(max(1, g.space_required) for g in warm_guests)
        max_heated_seats = _effective_heater_capacity(problem)
        if warm_space_needed > max_heated_seats:
            heat_deficit = warm_space_needed - max_heated_seats
            warnings.append(
                DiagnosticIssue(
                    code="INSUFFICIENT_HEATED_CAPACITY",
                    severity="warning",
                    message=(
                        f"{len(warm_guests)} elderly/warm-preferring guest(s) need {warm_space_needed} heated seat-unit(s), "
                        f"but only {max_heated_seats} heated seat-unit(s) exist (short by {heat_deficit})."
                    ),
                    suggestion=f"Add movable heaters or mark more tables near_heater to cover +{heat_deficit} seat-unit(s).",
                )
            )

    mandatory_warm_guests = [g for g in active_guests if g.has_mandatory_warmth(problem.constraints)]
    if mandatory_warm_guests:
        mw_space = sum(max(1, g.space_required) for g in mandatory_warm_guests)
        max_heated_seats = _effective_heater_capacity(problem)
        if mw_space > max_heated_seats:
            warnings.append(
                DiagnosticIssue(
                    code="INSUFFICIENT_GRANDPARENT_WARM_DRAUGHT_FREE",
                    message=(
                        f"{len(mandatory_warm_guests)} guest(s) require mandatory heated seating ({mw_space} seat-units), "
                        f"but only {max_heated_seats} heated seat-units exist."
                    ),
                    suggestion="Increase heated tables or movable heaters, or relax mandatory thermal lock.",
                )
            )

    mandatory_df_guests = [g for g in active_guests if g.has_mandatory_draught_free(problem.constraints)]
    if mandatory_df_guests:
        df_space = sum(max(1, g.space_required) for g in mandatory_df_guests)
        warm_df_seats = sum(
            problem.effective_table_capacity(t)
            for t in avail_tables
            if (t.near_heater or problem.event_config.available_movable_heaters > 0) and t.draught_free
        )
        if df_space > warm_df_seats:
            deficit = df_space - warm_df_seats
            warnings.append(
                DiagnosticIssue(
                    code="INSUFFICIENT_GRANDPARENT_WARM_DRAUGHT_FREE",
                    message=(
                        f"{len(mandatory_df_guests)} guest(s) require mandatory warm, draught-free seat-unit(s), "
                        f"but only {warm_df_seats} exist (short by {deficit})."
                    ),
                    suggestion=f"Mark additional tables as near_heater and draught_free (need +{deficit} seat-unit(s)).",
                )
            )

    # 4. Locked seating checks (active guests only — ALWAYS fatal if contradicting lock/safety!)
    table_map = problem.table_map()
    locked_by_table: dict[int, list[int]] = {}
    for g in active_guests:
        if not g.locked:
            continue
        if g.previous_table is None:
            fatal.append(
                DiagnosticIssue(
                    code="LOCKED_WITHOUT_TABLE",
                    message=f"Guest {g.id} ({g.name}) is locked but has no previous_table.",
                    suggestion=f"Set previous_table for Guest {g.id} or set locked=false.",
                )
            )
            continue
        t = table_map.get(g.previous_table)
        if t is None:
            fatal.append(
                DiagnosticIssue(
                    code="LOCKED_UNKNOWN_TABLE",
                    message=(
                        f"Guest {g.id} ({g.name}) is locked to unknown Table {g.previous_table}."
                    ),
                    suggestion=f"Assign Guest {g.id} to an existing table or unlock them.",
                )
            )
            continue
        if not t.available:
            fatal.append(
                DiagnosticIssue(
                    code="LOCKED_UNAVAILABLE_TABLE",
                    message=(
                        f"Guest {g.id} ({g.name}) is locked to Table {t.id}, "
                        f"which is marked unavailable."
                    ),
                    suggestion=f"Unlock Guest {g.id} so they can be reallocated, or reopen Table {t.id}.",
                )
            )
            continue
        if g.wheelchair and problem.constraints.wheelchair_accessibility and (
            not t.accessible or (t.wheelchair_spots is not None and t.wheelchair_spots <= 0)
        ):
            fatal.append(
                DiagnosticIssue(
                    code="LOCKED_WHEELCHAIR_INACCESSIBLE",
                    message=(
                        f"Wheelchair Guest {g.id} ({g.name}) is locked to non-accessible Table {t.id}."
                    ),
                    suggestion=f"Unlock Guest {g.id} or mark Table {t.id} as accessible.",
                )
            )
        if g.has_mandatory_warmth(problem.constraints) and not t.near_heater and (
            problem.event_config.available_movable_heaters <= 0 or not getattr(t, "movable_heater_eligible", True)
        ):
            fatal.append(
                DiagnosticIssue(
                    code="LOCKED_GRANDPARENT_COLD_OR_DRAUGHTY",
                    message=(
                        f"Guest {g.id} ({g.name}) has a mandatory warmth requirement and is locked to cold Table {t.id}."
                    ),
                    suggestion=f"Unlock Guest {g.id} or assign a heater to Table {t.id}.",
                )
            )
        if g.has_mandatory_draught_free(problem.constraints) and not t.draught_free:
            fatal.append(
                DiagnosticIssue(
                    code="LOCKED_GRANDPARENT_COLD_OR_DRAUGHTY",
                    message=(
                        f"Guest {g.id} ({g.name}) requires draught-free seating and is locked to draught-exposed Table {t.id}."
                    ),
                    suggestion=f"Unlock Guest {g.id} or mark Table {t.id} as draught_free.",
                )
            )
        locked_by_table.setdefault(t.id, []).append(g.id)

    guest_map_diag = problem.guest_map()
    for tid, gids in locked_by_table.items():
        t_obj = table_map[tid]
        eff_cap = problem.effective_table_capacity(t_obj)
        locked_space = sum(max(1, guest_map_diag[gid].space_required) for gid in gids)
        if locked_space > eff_cap:
            fatal.append(
                DiagnosticIssue(
                    code="LOCKED_CAPACITY_EXCEEDED",
                    message=(
                        f"Locked guests at Table {tid} require {locked_space} seat-units, exceeding its allocatable capacity of {eff_cap}."
                    ),
                    suggestion=f"Unlock guest(s) at Table {tid}, lower reserved seats, or increase capacity.",
                )
            )
        if t_obj.wheelchair_spots is not None:
            locked_wc = sum(1 for gid in gids if guest_map_diag[gid].wheelchair)
            if locked_wc > t_obj.wheelchair_spots:
                fatal.append(
                    DiagnosticIssue(
                        code="LOCKED_WHEELCHAIR_SPOTS_EXCEEDED",
                        message=(
                            f"{locked_wc} wheelchair guest(s) locked to Table {tid}, exceeding {t_obj.wheelchair_spots} wheelchair spot(s)."
                        ),
                        suggestion=f"Unlock wheelchair guest(s) at Table {tid} or increase wheelchair_spots.",
                    )
                )

    conflicts = problem.symmetric_conflicts()
    for a, b in conflicts:
        ga = guest_map_diag[a]
        gb = guest_map_diag[b]
        if (
            ga.locked
            and gb.locked
            and ga.previous_table is not None
            and ga.previous_table == gb.previous_table
        ):
            fatal.append(
                DiagnosticIssue(
                    code="LOCKED_CONFLICT",
                    message=(
                        f"Conflicting guests {ga.id} ({ga.name}) and {gb.id} ({gb.name}) "
                        f"are both locked to Table {ga.previous_table}."
                    ),
                    suggestion="Unlock at least one of these conflicting guests.",
                )
            )

    # 5. Mandatory sit-together grouping checks
    for comp in problem.mandatory_grouping_components():
        comp_set = set(comp)
        comp_guests = [guest_map_diag[gid] for gid in comp]
        for a, b in conflicts:
            if a in comp_set and b in comp_set:
                fatal.append(
                    DiagnosticIssue(
                        code="MANDATORY_GROUP_CONFLICT",
                        message=(
                            f"Guests {a} ({guest_map_diag[a].name}) and {b} ({guest_map_diag[b].name}) "
                            f"are linked via must_sit_with AND have a strict conflict."
                        ),
                        suggestion="Remove either the mandatory sit-together link or the conflict.",
                    )
                )
        locked_tids = {
            g.previous_table for g in comp_guests if g.locked and g.previous_table is not None
        }
        if len(locked_tids) > 1:
            fatal.append(
                DiagnosticIssue(
                    code="MANDATORY_GROUP_LOCK_MISMATCH",
                    message=(
                        f"Mandatory sit-together group {comp} has members locked to different tables {sorted(locked_tids)}."
                    ),
                    suggestion="Unlock conflicting members or lock them to the same table.",
                )
            )
        comp_space = sum(max(1, g.space_required) for g in comp_guests)
        comp_wc = sum(1 for g in comp_guests if g.wheelchair)
        comp_df = any(g.has_mandatory_draught_free(problem.constraints) for g in comp_guests)
        fitting_tables = [
            t
            for t in avail_tables
            if problem.effective_table_capacity(t) >= comp_space
            and (
                not problem.constraints.wheelchair_accessibility
                or comp_wc == 0
                or (t.accessible and (t.wheelchair_spots is None or t.wheelchair_spots >= comp_wc))
            )
            and (not comp_df or t.draught_free)
            and (not locked_tids or t.id in locked_tids)
        ]
        if not fitting_tables:
            warnings.append(
                DiagnosticIssue(
                    code="MANDATORY_GROUP_NO_ELIGIBLE_TABLE",
                    message=(
                        f"Mandatory sit-together group {comp} ({comp_space} seat-units) cannot fit together at any available table."
                    ),
                    suggestion="Increase table capacity, add accessibility/heater support, or split must_sit_with links.",
                )
            )

    # 6. Pre-solve diagnostics for HARD diplomacy rules
    zone_map = problem.venue_zone_buckets()
    distinct_zones = set(zone_map.values())
    for rule in problem.active_diplomacy_rules():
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
                member_set = set(members)
                for a, b in conflicts:
                    if a in member_set and b in member_set:
                        fatal.append(
                            DiagnosticIssue(
                                code="DIPLOMACY_INTERNAL_CONFLICT",
                                message=(
                                    f"Diplomacy rule '{rule.label}' requires guests {members} to sit together, "
                                    f"but guests #{a} and #{b} have a strict conflict."
                                ),
                                suggestion="Remove the conflict or change this diplomacy rule to soft/adjust the group.",
                            )
                        )
                        break
                need_space = sum(max(1, guest_map_diag[gid].space_required) for gid in members)
                need_wc = sum(1 for gid in members if guest_map_diag[gid].wheelchair)
                fitting = [
                    t
                    for t in avail_tables
                    if problem.effective_table_capacity(t) >= need_space
                    and (
                        not problem.constraints.wheelchair_accessibility
                        or need_wc == 0
                        or (t.accessible and (t.wheelchair_spots is None or t.wheelchair_spots >= need_wc))
                    )
                ]
                if not fitting:
                    fatal.append(
                        DiagnosticIssue(
                            code="DIPLOMACY_GROUP_TOO_LARGE",
                            message=(
                                f"Hard diplomacy rule '{rule.label}' groups {len(members)} guests ({need_space} seat-units), "
                                f"which cannot fit together at any eligible available table."
                            ),
                            suggestion="Switch this rule to 'prefer_proximity' (nearby tables), make it Soft, or increase table capacity.",
                        )
                    )
        elif rule.rule_type == "keep_distance" and src and tgt and len(distinct_zones) < 2:
            fatal.append(
                DiagnosticIssue(
                    code="DIPLOMACY_INSUFFICIENT_ZONES",
                    message=(
                        f"Hard keep-distance rule '{rule.label}' requires at least 2 distinct venue zones/rows, "
                        f"but only {len(distinct_zones)} zone exists."
                    ),
                    suggestion="Assign distinct table zones (e.g. North Wing / South Wing) or make the rule Soft.",
                )
            )
        elif rule.rule_type == "vip_protocol":
            members = src or tgt
            if members and rule.pinned_table_id is not None:
                t_pin = table_map.get(rule.pinned_table_id)
                if t_pin is None or not t_pin.available:
                    fatal.append(
                        DiagnosticIssue(
                            code="DIPLOMACY_VIP_TABLE_UNAVAILABLE",
                            message=(
                                f"Hard VIP protocol rule '{rule.label}' pins guests to Table {rule.pinned_table_id}, "
                                f"which does not exist or is unavailable."
                            ),
                            suggestion="Choose an available table or change enforcement to Soft.",
                        )
                    )
                else:
                    need_space = sum(max(1, guest_map_diag[gid].space_required) for gid in members)
                    if need_space > problem.effective_table_capacity(t_pin):
                        fatal.append(
                            DiagnosticIssue(
                                code="DIPLOMACY_VIP_CAPACITY_EXCEEDED",
                                message=(
                                    f"Hard VIP protocol rule '{rule.label}' pins {need_space} seat-units to Table {t_pin.id}, "
                                    f"exceeding its capacity of {problem.effective_table_capacity(t_pin)}."
                                ),
                                suggestion="Pin fewer guests or use a VIP zone instead of a single table.",
                            )
                        )
            elif members and rule.target_zones:
                target_z = {z.lower() for z in rule.target_zones}
                elig_tables = [
                    t
                    for t in avail_tables
                    if ((t.zone or "").strip().lower() in target_z or zone_map.get(t.id, "") in target_z)
                ]
                elig_cap = sum(problem.effective_table_capacity(t) for t in elig_tables)
                need_space = sum(max(1, guest_map_diag[gid].space_required) for gid in members)
                if need_space > elig_cap:
                    fatal.append(
                        DiagnosticIssue(
                            code="DIPLOMACY_VIP_ZONE_CAPACITY",
                            message=(
                                f"Hard VIP protocol rule '{rule.label}' requires {need_space} seat-units in zones "
                                f"{rule.target_zones}, but only {elig_cap} available seat-units exist there."
                            ),
                            suggestion="Add more tables to the VIP zone or switch the rule to Soft.",
                        )
                    )

    return fatal, warnings


def analyze_resource_shortages(problem: SeatingProblem) -> list[DiagnosticIssue]:
    """Return non-fatal resource shortage warnings with actionable capacity recommendations."""
    _, warnings = _split_diagnostics(problem)
    return warnings


def validate_and_diagnose(
    problem: SeatingProblem,
    *,
    allocation_mode: Optional[str] = None,
) -> list[DiagnosticIssue]:
    """Check input integrity and return blocking issues (all issues in strict mode; only fatal in best_possible)."""
    mode = (allocation_mode or problem.event_config.allocation_mode or "best_possible").strip().lower()
    fatal, warnings = _split_diagnostics(problem)
    if mode == "strict":
        return fatal + [w for w in warnings if w.code != "INSUFFICIENT_HEATED_CAPACITY"]
    return fatal


def _evaluate_diplomacy_rules(
    problem: SeatingProblem,
    assignments: dict[int, int],
) -> tuple[list[str], int, int, int, int]:
    """Evaluate all enabled diplomacy rules against an assignment.

    Returns (hard_violations, diplomacy_unmet, diplomacy_penalty, rules_satisfied, rules_total).
    """
    rules = problem.active_diplomacy_rules()
    if not rules:
        return [], 0, 0, 0, 0

    table_map = problem.table_map()
    zone_map = problem.venue_zone_buckets()
    hard_viols: list[str] = []
    unmet_total = 0
    penalty_total = 0
    satisfied_rules = 0

    for rule in rules:
        src = problem.resolve_diplomacy_selector(
            rule.source_family_id, rule.source_group, rule.source_guest_ids
        )
        tgt = problem.resolve_diplomacy_selector(
            rule.target_family_id, rule.target_group, rule.target_guest_ids
        )
        rule_ok = True

        if rule.rule_type == "must_sit_together":
            members = sorted(set(src) | set(tgt))
            if len(members) >= 2:
                used_tables = {assignments[gid] for gid in members if gid in assignments}
                extra = max(0, len(used_tables) - 1)
                if extra > 0:
                    rule_ok = False
                    if rule.enforcement == "hard":
                        hard_viols.append(
                            f"Diplomacy ({rule.label}): Must-sit-together group split across {len(used_tables)} tables ({sorted(used_tables)})."
                        )
                    else:
                        unmet_total += extra
                        penalty_total += rule.weight * extra

        elif rule.rule_type == "must_stay_separate":
            if src and tgt:
                src_by_t: dict[int, set[int]] = {}
                for a in src:
                    if a in assignments:
                        src_by_t.setdefault(assignments[a], set()).add(a)
                shared_tids: list[int] = []
                for b in tgt:
                    if b in assignments:
                        tid = assignments[b]
                        if tid in src_by_t and any(a != b for a in src_by_t[tid]):
                            if tid not in shared_tids:
                                shared_tids.append(tid)
                if shared_tids:
                    rule_ok = False
                    if rule.enforcement == "hard":
                        hard_viols.append(
                            f"Diplomacy ({rule.label}): Must-stay-separate groups share table(s) {sorted(shared_tids)}."
                        )
                    else:
                        unmet_total += len(shared_tids)
                        penalty_total += rule.weight * len(shared_tids)

        elif rule.rule_type == "prefer_proximity":
            if src and tgt:
                src_zones = {zone_map[assignments[a]] for a in src if a in assignments and assignments[a] in zone_map}
                tgt_zones = {zone_map[assignments[b]] for b in tgt if b in assignments and assignments[b] in zone_map}
                if src_zones and tgt_zones and src_zones != tgt_zones:
                    rule_ok = False
                    if rule.enforcement == "hard":
                        hard_viols.append(
                            f"Diplomacy ({rule.label}): Groups expected in nearby/same zone were placed in {sorted(src_zones)} vs {sorted(tgt_zones)}."
                        )
                    else:
                        unmet_total += 1
                        penalty_total += rule.weight

        elif rule.rule_type == "keep_distance":
            if src and tgt:
                src_zones = {zone_map[assignments[a]] for a in src if a in assignments and assignments[a] in zone_map}
                tgt_zones = {zone_map[assignments[b]] for b in tgt if b in assignments and assignments[b] in zone_map}
                overlap = sorted(src_zones & tgt_zones)
                if overlap:
                    rule_ok = False
                    if rule.enforcement == "hard":
                        hard_viols.append(
                            f"Diplomacy ({rule.label}): Keep-distance groups share venue zone(s) {overlap}."
                        )
                    else:
                        unmet_total += len(overlap)
                        penalty_total += rule.weight * len(overlap)

        elif rule.rule_type == "vip_protocol":
            members = src or tgt
            if members:
                if rule.pinned_table_id is not None:
                    missed = [gid for gid in members if assignments.get(gid) != rule.pinned_table_id]
                    if missed:
                        rule_ok = False
                        if rule.enforcement == "hard":
                            hard_viols.append(
                                f"Diplomacy ({rule.label}): VIP guest(s) {missed} not seated at pinned Table {rule.pinned_table_id}."
                            )
                        else:
                            unmet_total += len(missed)
                            penalty_total += rule.weight * len(missed)
                elif rule.target_zones:
                    target_z = {z.lower() for z in rule.target_zones}
                    missed = []
                    for gid in members:
                        tid = assignments.get(gid)
                        t_obj = table_map.get(tid) if tid is not None else None
                        if t_obj is None:
                            missed.append(gid)
                        else:
                            tz = (t_obj.zone or "").strip().lower()
                            if tz not in target_z and zone_map.get(tid, "") not in target_z:
                                missed.append(gid)
                    if missed:
                        rule_ok = False
                        if rule.enforcement == "hard":
                            hard_viols.append(
                                f"Diplomacy ({rule.label}): VIP guest(s) {missed} not placed in priority zone(s) {rule.target_zones}."
                            )
                        else:
                            unmet_total += len(missed)
                            penalty_total += rule.weight * len(missed)
                else:
                    # Front-row stage priority
                    extra_dist_sum = 0
                    non_front = []
                    for gid in members:
                        tid = assignments.get(gid)
                        t_obj = table_map.get(tid) if tid is not None else None
                        if t_obj is not None and t_obj.distance_from_stage > 1:
                            non_front.append(gid)
                            extra_dist_sum += t_obj.distance_from_stage - 1
                    if non_front:
                        rule_ok = False
                        if rule.enforcement == "hard":
                            hard_viols.append(
                                f"Diplomacy ({rule.label}): VIP guest(s) {non_front} not seated at front-row tables (StageDist=1)."
                            )
                        else:
                            unmet_total += len(non_front)
                            penalty_total += rule.weight * extra_dist_sum

        if rule_ok:
            satisfied_rules += 1

    return hard_viols, unmet_total, penalty_total, satisfied_rules, len(rules)


def evaluate_solution(
    problem: SeatingProblem,
    assignments: dict[int, int],
    *,
    heater_assignments: Optional[list[int]] = None,
    allow_partial: Optional[bool] = None,
) -> tuple[list[str], ScoreBreakdown]:
    """Verify hard constraints (strict or best-possible partial) and compute exact soft penalties."""
    import math

    eff_partial = (
        problem.event_config.allocation_mode == "best_possible"
        if allow_partial is None
        else allow_partial
    )
    violations: list[str] = []
    active_guests = problem.active_guests()
    cancelled_ids = {g.id for g in problem.cancelled_guests()}
    guest_map = problem.guest_map()
    table_map = problem.table_map()
    movable_heated_set = {int(tid) for tid in (heater_assignments or [])}

    # Check movable heater inventory conservation
    mv_avail = max(0, int(getattr(problem.event_config, "available_movable_heaters", 0) or 0))
    per_unit = max(1, int(getattr(problem.event_config, "heater_tables_per_unit", 1) or 1))
    valid_mv_tables: set[int] = set()
    for tid in sorted(movable_heated_set):
        t_obj = table_map.get(tid)
        if t_obj is None or not t_obj.available or not getattr(t_obj, "movable_heater_eligible", True):
            violations.append(f"H_HEATER: Movable heater assigned to ineligible/unavailable Table {tid}.")
        elif not t_obj.near_heater:
            valid_mv_tables.add(tid)
    movable_heaters_used = math.ceil(len(valid_mv_tables) / per_unit) if valid_mv_tables else 0
    if movable_heaters_used > mv_avail:
        violations.append(
            f"H_HEATER: Used {movable_heaters_used} movable heater unit(s), exceeding inventory ({mv_avail})."
        )

    def _is_heated_table(t_obj) -> bool:
        return bool(t_obj.near_heater or t_obj.id in valid_mv_tables)

    # H1: Unique allocation for active guests (only a violation when complete allocation is required)
    unallocated_active = [g for g in active_guests if g.id not in assignments]
    if not eff_partial:
        for g in unallocated_active:
            violations.append(f"H1 (Unassigned): Guest {g.id} ({g.name}) has no table assignment.")
    else:
        for g in active_guests:
            if g.locked and g.id not in assignments:
                violations.append(f"H6 (Locked): Locked guest {g.id} ({g.name}) was left unallocated.")

    for gid in assignments:
        if gid not in guest_map:
            violations.append(f"H1 (Unknown guest): Assignment contains unknown guest ID {gid}.")
        elif gid in cancelled_ids:
            violations.append(
                f"H7 (Cancelled guest): Cancelled guest {gid} ({guest_map[gid].name}) appears in assignment."
            )

    # Track per-table occupancy
    occupancy: dict[int, list[int]] = {t.id: [] for t in problem.tables}
    for gid, tid in assignments.items():
        if gid in cancelled_ids or gid not in guest_map:
            continue
        if tid not in table_map:
            violations.append(f"H1 (Unknown table): Guest {gid} assigned to unknown Table {tid}.")
            continue
        t = table_map[tid]
        # H5: Table availability
        if not t.available:
            violations.append(
                f"H5 (Unavailable table): Guest {gid} assigned to unavailable Table {tid}."
            )
        # H3: Accessibility
        g = guest_map.get(gid)
        if problem.constraints.wheelchair_accessibility and g and g.wheelchair and not t.accessible:
            violations.append(
                f"H3 (Accessibility): Wheelchair guest {g.id} ({g.name}) assigned to non-accessible Table {tid}."
            )
        # H_GP / Medical safety: Mandatory warmth & draught-free (only when explicitly mandatory)
        if g and g.has_mandatory_warmth(problem.constraints) and not _is_heated_table(t):
            violations.append(
                f"H_MED_WARMTH: Guest {g.id} ({g.name}) requires mandatory heated seating, unavailable at Table {tid}."
            )
        if g and g.has_mandatory_draught_free(problem.constraints) and not t.draught_free:
            violations.append(
                f"H_MED_DRAUGHT: Guest {g.id} ({g.name}) requires mandatory draught-free seating, unavailable at Table {tid}."
            )
        # H6: Locked seating
        if problem.constraints.locked_assignments and g and g.locked and g.previous_table != tid:
            violations.append(
                f"H6 (Locked seating): Locked guest {g.id} ({g.name}) moved from Table {g.previous_table} to Table {tid}."
            )
        occupancy[tid].append(gid)

    # H2 & H_RES: Table physical space capacity (respecting reserved_seats) & H3b: Wheelchair bays
    for t in problem.tables:
        used_space = sum(max(1, guest_map[gid].space_required) for gid in occupancy[t.id])
        eff_cap = problem.effective_table_capacity(t)
        if used_space > eff_cap:
            res_msg = (
                f" (capacity {t.capacity} minus {t.reserved_seats} reserved)"
                if problem.constraints.reserved_seats and t.reserved_seats > 0
                else ""
            )
            violations.append(
                f"H2 (Capacity): Table {t.id} uses {used_space} seat-units ({len(occupancy[t.id])} guests), "
                f"exceeding allocatable capacity {eff_cap}{res_msg}."
            )
        if problem.constraints.wheelchair_accessibility and t.wheelchair_spots is not None:
            wc_count = sum(1 for gid in occupancy[t.id] if guest_map[gid].wheelchair)
            if wc_count > t.wheelchair_spots:
                violations.append(
                    f"H3b (Wheelchair Space): Table {t.id} has {wc_count} wheelchair guest(s), exceeding {t.wheelchair_spots} physical wheelchair spot(s)."
                )

    # H4: Guest conflicts (active guests only, including graph strict_conflict edges)
    all_conflicts = problem.symmetric_conflicts()
    conflict_violations_count = 0
    for a, b in all_conflicts:
        if a in assignments and b in assignments and assignments[a] == assignments[b]:
            ga = guest_map[a]
            gb = guest_map[b]
            conflict_violations_count += 1
            violations.append(
                f"H4 (Conflict): Guests {a} ({ga.name}) and {b} ({gb.name}) share Table {assignments[a]}."
            )

    # H_GROUP: Mandatory sit-together pairs
    mandatory_pairs = problem.mandatory_grouping_pairs()
    mandatory_components = problem.mandatory_grouping_components()
    for a, b in mandatory_pairs:
        if a in assignments and b in assignments and assignments[a] != assignments[b]:
            ga = guest_map[a]
            gb = guest_map[b]
            violations.append(
                f"H_GROUP (Mandatory Grouping): {a} ({ga.name}) at Table {assignments[a]} must sit with {b} ({gb.name}) at Table {assignments[b]}."
            )

    # Soft constraints scoring (active guests only)
    weights = problem.weights
    constraints_cfg = problem.constraints

    # S1: Family splits (extra tables beyond 1 per active family of size >= 2)
    family_splits = 0
    for _fam_id, member_ids in problem.families().items():
        tables_used = {assignments[mid] for mid in member_ids if mid in assignments}
        if len(tables_used) > 1:
            family_splits += len(tables_used) - 1
    family_split_penalty = (
        family_splits * weights.family_split if constraints_cfg.family_grouping else 0
    )

    # S_GRP: Overlapping social_groups splits (extra tables beyond 1 per group)
    social_group_splits = 0
    for _grp_id, member_ids in problem.social_groups_map().items():
        tables_used = {assignments[mid] for mid in member_ids if mid in assignments}
        if len(tables_used) > 1:
            social_group_splits += len(tables_used) - 1
    social_group_split_penalty = (
        social_group_splits * weights.social_group_split
        if constraints_cfg.social_groups_grouping
        else 0
    )

    # S2: Elderly without heater (fixed OR movable heater)
    elderly_without_heater = 0
    grandparents_without_warm = 0
    draught_unmet = 0
    for g in active_guests:
        if g.id not in assignments:
            continue
        t = table_map.get(assignments[g.id])
        if not t:
            continue
        heated = _is_heated_table(t)
        if g.elderly and not heated:
            elderly_without_heater += 1
        if g.grandparent and (not heated or not t.draught_free):
            grandparents_without_warm += 1
        if (g.grandparent or "draught_free" in g.comfort_preferences) and not t.draught_free:
            draught_unmet += 1
    elderly_penalty = (
        elderly_without_heater * weights.elderly_no_heater
        if constraints_cfg.comfort_preferences
        else 0
    )

    # S3: Minimum movement (only previously seated active guests; never new or cancelled)
    guests_moved = 0
    guests_retained = 0
    for g in active_guests:
        if g.previous_table is not None and g.id in assignments:
            if assignments[g.id] != g.previous_table:
                guests_moved += 1
            else:
                guests_retained += 1
    movement_penalty = (
        guests_moved * weights.guest_movement if constraints_cfg.minimum_movement else 0
    )

    # S4: VIP distance from stage weighted by vip_priority
    vip_distance_sum = 0
    for g in active_guests:
        eff_vip = g.vip_priority if g.vip_priority > 0 else (1 if g.vip else 0)
        if eff_vip > 0 and g.id in assignments:
            t = table_map.get(assignments[g.id])
            if t:
                vip_distance_sum += eff_vip * t.distance_from_stage
    vip_penalty = (
        vip_distance_sum * weights.vip_distance
        if constraints_cfg.vip_stage_proximity
        else 0
    )

    # S5: Individual warm-table preferences (fixed OR movable heater)
    warm_pref_unmet = 0
    for g in active_guests:
        if g.prefers_warm and g.id in assignments:
            t = table_map.get(assignments[g.id])
            if t and not _is_heated_table(t):
                warm_pref_unmet += 1
    warm_pref_penalty = (
        warm_pref_unmet * weights.warm_preference
        if constraints_cfg.comfort_preferences
        else 0
    )

    # Unique warm-need guest accounting (no double-counting across elderly / grandparent / prefers_warm)
    warm_need_guests = [g for g in active_guests if g.needs_warmth()]
    elderly_warm_requested = len(warm_need_guests)
    elderly_warm_satisfied = sum(
        1
        for g in warm_need_guests
        if g.id in assignments and g.id in guest_map and assignments[g.id] in table_map and _is_heated_table(table_map[assignments[g.id]])
    )
    elderly_warm_unmet = elderly_warm_requested - elderly_warm_satisfied
    wheelchair_unallocated = sum(1 for g in active_guests if g.wheelchair and g.id not in assignments)

    # S_COMFORT: Extended facility comfort preferences (fan, shade, quiet)
    comfort_unmet = 0
    for g in active_guests:
        if g.id not in assignments:
            continue
        t = table_map.get(assignments[g.id])
        if not t:
            continue
        facs = set(t.facilities)
        for pref in g.comfort_preferences:
            if pref in ("heater", "draught_free"):
                continue  # Handled explicitly by S2/S5/H_GP so never double-counted
            if pref not in facs:
                comfort_unmet += 1
    comfort_penalty = (
        comfort_unmet * weights.comfort_facility
        if constraints_cfg.comfort_preferences
        else 0
    )

    # S6: Weighted Social Relationship Graph
    resolved_rels, _, _ = problem.resolved_relationship_graph()
    rel_scale = (
        max(0, weights.relationship_scale)
        if constraints_cfg.relationship_compatibility
        else 0
    )
    relationship_penalty = 0
    relationship_score = 0
    pos_total = 0
    pos_satisfied = 0
    neg_total = 0
    neg_avoided = 0
    neg_violated = 0

    for rel in resolved_rels:
        if rel.is_hard_conflict:
            continue
        both_seated = rel.guest_a in assignments and rel.guest_b in assignments
        same_table = both_seated and (assignments[rel.guest_a] == assignments[rel.guest_b])
        eff_w = rel.effective_objective_weight * rel_scale

        if rel.raw_weight > 0:
            pos_total += 1
            if same_table:
                pos_satisfied += 1
                relationship_score += eff_w
        elif rel.raw_weight < 0:
            neg_total += 1
            if same_table:
                neg_violated += 1
                relationship_score += eff_w  # eff_w is negative here
            elif both_seated:
                neg_avoided += 1

        if eff_w > 0 and not same_table:
            relationship_penalty += eff_w
        elif eff_w < 0 and same_table:
            relationship_penalty += abs(eff_w)

    strict_conflicts_total = len(all_conflicts)
    strict_conflicts_respected = sum(
        1
        for (a, b) in all_conflicts
        if a in assignments and b in assignments and assignments[a] != assignments[b]
    )

    (
        dip_hard_viols,
        diplomacy_unmet,
        diplomacy_penalty,
        diplomacy_satisfied,
        diplomacy_total,
    ) = _evaluate_diplomacy_rules(problem, assignments)
    violations.extend(dip_hard_viols)

    heater_cost_penalty = movable_heaters_used * max(0, getattr(weights, "heater_unit_cost", 15) or 0)
    total_penalty = (
        family_split_penalty
        + social_group_split_penalty
        + elderly_penalty
        + movement_penalty
        + vip_penalty
        + warm_pref_penalty
        + comfort_penalty
        + heater_cost_penalty
        + relationship_penalty
        + diplomacy_penalty
    )
    reserved_seats_total = sum(
        t.reserved_seats for t in problem.available_tables() if constraints_cfg.reserved_seats
    )
    breakdown = ScoreBreakdown(
        total_penalty=total_penalty,
        family_splits=family_splits,
        family_split_penalty=family_split_penalty,
        elderly_without_heater=elderly_without_heater,
        elderly_penalty=elderly_penalty,
        guests_moved=guests_moved,
        movement_penalty=movement_penalty,
        vip_distance_sum=vip_distance_sum,
        vip_penalty=vip_penalty,
        guests_retained=guests_retained,
        warm_pref_unmet=warm_pref_unmet,
        warm_pref_penalty=warm_pref_penalty,
        relationship_penalty=relationship_penalty,
        relationship_score=relationship_score,
        positive_relationships_satisfied=pos_satisfied,
        positive_relationships_total=pos_total,
        negative_relationships_avoided=neg_avoided,
        negative_relationships_violated=neg_violated,
        negative_relationships_total=neg_total,
        strict_conflicts_respected=strict_conflicts_respected,
        strict_conflicts_total=strict_conflicts_total,
        social_group_splits=social_group_splits,
        social_group_split_penalty=social_group_split_penalty,
        comfort_unmet=comfort_unmet,
        comfort_penalty=comfort_penalty,
        reserved_seats_total=reserved_seats_total,
        mandatory_groups_count=len(mandatory_components),
        diplomacy_unmet=diplomacy_unmet,
        diplomacy_penalty=diplomacy_penalty,
        diplomacy_rules_satisfied=diplomacy_satisfied,
        diplomacy_rules_total=diplomacy_total,
        grandparents_without_warm=grandparents_without_warm,
        draught_unmet=draught_unmet,
        unallocated_count=len(unallocated_active),
        wheelchair_unallocated=wheelchair_unallocated,
        elderly_warm_requested=elderly_warm_requested,
        elderly_warm_satisfied=elderly_warm_satisfied,
        elderly_warm_unmet=elderly_warm_unmet,
        movable_heaters_used=movable_heaters_used,
    )
    return violations, breakdown


def build_resource_summary_and_reasons(
    problem: SeatingProblem,
    assignments: dict[int, int],
    *,
    heater_assignments: Optional[list[int]] = None,
    status: str = "FEASIBLE",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Compute exact non-double-counted resource metrics, per-guest unallocated reasons, and advice."""
    import math

    active_guests = problem.active_guests()
    avail_tables = problem.available_tables()
    table_map = problem.table_map()
    guest_map = problem.guest_map()
    mv_set = {
        int(tid)
        for tid in (heater_assignments or [])
        if int(tid) in table_map and table_map[int(tid)].available and not table_map[int(tid)].near_heater
    }
    per_unit = max(1, int(getattr(problem.event_config, "heater_tables_per_unit", 1) or 1))
    mv_avail = max(0, int(getattr(problem.event_config, "available_movable_heaters", 0) or 0))
    mv_used = math.ceil(len(mv_set) / per_unit) if mv_set else 0

    def _is_heated(t) -> bool:
        return bool(t.near_heater or t.id in mv_set)

    occupancy: dict[int, list[int]] = {t.id: [] for t in problem.tables}
    for gid, tid in assignments.items():
        if gid in guest_map and not guest_map[gid].cancelled and tid in occupancy:
            occupancy[tid].append(gid)

    used_space_by_t = {
        t.id: sum(max(1, guest_map[gid].space_required) for gid in occupancy[t.id])
        for t in avail_tables
    }
    wc_used_by_t = {
        t.id: sum(1 for gid in occupancy[t.id] if guest_map[gid].wheelchair)
        for t in avail_tables
    }

    acc_tables = [t for t in avail_tables if t.accessible]
    acc_bays_avail = sum(
        min(
            problem.effective_table_capacity(t),
            (t.wheelchair_spots if t.wheelchair_spots is not None else problem.effective_table_capacity(t)),
        )
        for t in acc_tables
    )
    acc_bays_used = sum(wc_used_by_t[t.id] for t in acc_tables)

    wc_guests = [g for g in active_guests if g.wheelchair]
    wc_seated = [g for g in wc_guests if g.id in assignments]
    wc_unalloc = [g for g in wc_guests if g.id not in assignments]

    warm_guests = [g for g in active_guests if g.needs_warmth()]
    warm_sat = [
        g
        for g in warm_guests
        if g.id in assignments and assignments[g.id] in table_map and _is_heated(table_map[assignments[g.id]])
    ]
    elderly_guests = [g for g in active_guests if g.elderly]
    elderly_warm = [
        g
        for g in elderly_guests
        if g.id in assignments and assignments[g.id] in table_map and _is_heated(table_map[assignments[g.id]])
    ]
    draught_guests = [g for g in active_guests if g.grandparent or "draught_free" in g.comfort_preferences]
    draught_sat = [
        g
        for g in draught_guests
        if g.id in assignments and assignments[g.id] in table_map and table_map[assignments[g.id]].draught_free
    ]

    fixed_heated_tables = [t for t in avail_tables if t.near_heater]
    fixed_heated_seats_avail = sum(problem.effective_table_capacity(t) for t in fixed_heated_tables)
    fixed_heated_seats_used = sum(used_space_by_t[t.id] for t in fixed_heated_tables)
    all_heated_tables = [t for t in avail_tables if _is_heated(t)]
    total_heated_seats_used = sum(used_space_by_t[t.id] for t in all_heated_tables)

    # Compute exact unallocated reasons
    total_seats_required = sum(max(1, g.space_required) for g in active_guests)
    total_seats_available = sum(problem.effective_table_capacity(t) for t in avail_tables)
    chairs_short = max(0, total_seats_required - total_seats_available)
    avg_cap = (
        max(1, round(total_seats_available / len(avail_tables)))
        if avail_tables
        else max(1, int(getattr(problem.event_config, "default_table_capacity", 10) or 10))
    )
    tables_short = math.ceil(chairs_short / avg_cap) if chairs_short > 0 else 0
    total_free_space = sum(max(0, problem.effective_table_capacity(t) - used_space_by_t[t.id]) for t in avail_tables)
    acc_free_bays = max(0, acc_bays_avail - acc_bays_used)
    conflict_adj: dict[int, set[int]] = {}
    for a, b in problem.symmetric_conflicts():
        conflict_adj.setdefault(a, set()).add(b)
        conflict_adj.setdefault(b, set()).add(a)

    unallocated_list: list[dict[str, Any]] = []
    for g in active_guests:
        if g.id in assignments:
            continue
        reqs: list[str] = []
        if g.wheelchair:
            reqs.append("wheelchair")
        if g.elderly:
            reqs.append("elderly")
        if g.grandparent:
            reqs.append("grandparent")
        if g.prefers_warm:
            reqs.append("warmth")
        if g.mandatory_requirements:
            reqs.extend(g.mandatory_requirements)

        need = max(1, g.space_required)
        if g.wheelchair and problem.constraints.wheelchair_accessibility:
            if not acc_tables or acc_bays_avail == 0:
                code = "NO_ACCESSIBLE_BAYS"
                reason = "No wheelchair-accessible tables or wheelchair bays are configured at this venue."
            elif acc_free_bays == 0:
                code = "WHEELCHAIR_BAYS_FULL"
                reason = f"All {acc_bays_avail} wheelchair bay(s) on accessible tables are already occupied by seated wheelchair users."
            else:
                code = "ACCESSIBLE_CAPACITY_OR_CONFLICT"
                reason = f"Accessible tables lack {need} contiguous seat-unit(s) free of conflicts."
        elif g.has_mandatory_warmth(problem.constraints):
            code = "MANDATORY_WARMTH_UNAVAILABLE"
            reason = "No remaining heated table capacity can satisfy this guest's mandatory medical warmth requirement."
        elif g.has_mandatory_draught_free(problem.constraints):
            code = "MANDATORY_DRAUGHT_FREE_UNAVAILABLE"
            reason = "No remaining draught-free table capacity satisfies this guest's mandatory requirement."
        elif g.must_sit_with:
            code = "MANDATORY_GROUP_BLOCKED"
            reason = f"Mandatory sit-together group {g.must_sit_with} could not fit together safely."
        elif total_free_space < need:
            code = "CAPACITY_EXHAUSTED"
            reason = f"Remaining open seats across venue ({total_free_space}) are fewer than {need} seat-unit(s) needed."
        elif any(conflict_adj.get(g.id, set()) & set(occupancy[t.id]) for t in avail_tables):
            code = "CONFLICT_BLOCKED"
            reason = "All tables with remaining open capacity contain a declared conflict partner."
        elif status == "UNKNOWN":
            code = "SOLVER_TIME_LIMIT"
            reason = "Optimisation reached time limit before assigning this guest."
        else:
            code = "RESOURCE_SHORTAGE"
            reason = "Could not be accommodated without violating mandatory constraints."

        unallocated_list.append(
            {
                "guest_id": g.id,
                "guest_name": g.name,
                "family_id": g.family_id,
                "space_required": need,
                "requirements": sorted(set(reqs)),
                "reason_code": code,
                "reason": reason,
            }
        )

    # Actionable recommendations derived from real shortages
    recommendations: list[dict[str, Any]] = []
    if chairs_short > 0:
        recommendations.append(
            {
                "type": "insufficient_tables_and_chairs",
                "title": f"{tables_short} table(s) and {chairs_short} chair(s) are insufficient",
                "detail": (
                    f"Showing valid seating plan for {len(assignments)}/{len(active_guests)} guests "
                    f"(prioritized by wheelchair safety, heated elderly comfort, and family proximity; "
                    f"{len(unallocated_list)} guest(s) remain unseated)."
                ),
                "deficit": chairs_short,
            }
        )
    if wc_unalloc:
        recommendations.append(
            {
                "type": "add_wheelchair_bays",
                "title": f"Add {len(wc_unalloc)} wheelchair bay(s) / accessible table(s)",
                "detail": (
                    f"{len(wc_unalloc)} wheelchair user(s) could not be safely seated across {acc_bays_avail} available bay(s)."
                ),
                "deficit": len(wc_unalloc),
            }
        )
    cold_warm_unmet = len(warm_guests) - len(warm_sat)
    if cold_warm_unmet > 0:
        cap_per_table = max(1, round(sum(problem.effective_table_capacity(t) for t in avail_tables) / max(1, len(avail_tables))))
        suggested_heaters = max(1, math.ceil(cold_warm_unmet / (cap_per_table * per_unit)))
        recommendations.append(
            {
                "type": "add_heaters",
                "title": f"Add {suggested_heaters} portable heater(s) or warm seating for {cold_warm_unmet} elderly/warm guest(s)",
                "detail": (
                    f"{len(warm_sat)}/{len(warm_guests)} elderly/warm guests are at heated tables; {cold_warm_unmet} still lack warm seating."
                ),
                "deficit": cold_warm_unmet,
            }
        )
    non_wc_unalloc_space = sum(max(1, g.space_required) for g in active_guests if g.id not in assignments and not g.wheelchair)
    if chairs_short == 0 and non_wc_unalloc_space > total_free_space:
        short_seats = non_wc_unalloc_space - total_free_space
        recommendations.append(
            {
                "type": "add_table_capacity",
                "title": f"Add {short_seats} more seat(s) / reopen unavailable tables",
                "detail": f"{len(unallocated_list)} guest(s) remain unallocated; need at least +{short_seats} open seat-unit(s).",
                "deficit": short_seats,
            }
        )
    if draught_guests and len(draught_sat) < len(draught_guests):
        d_unmet = len(draught_guests) - len(draught_sat)
        recommendations.append(
            {
                "type": "rearrange_tables",
                "title": f"Move {d_unmet} senior guest(s) or rearrange draught-free tables",
                "detail": f"{d_unmet} draught-sensitive guest(s) could not be placed in draught-free zones.",
                "deficit": d_unmet,
            }
        )

    comfort_unmet_total = max(0, len(warm_guests) - len(warm_sat)) + max(0, len(draught_guests) - len(draught_sat))

    summary = {
        "total_active_guests": len(active_guests),
        "allocated_guests": len(assignments),
        "unallocated_guests_count": len(unallocated_list),
        "total_seats_required": total_seats_required,
        "total_seats_available": total_seats_available,
        "chairs_short": chairs_short,
        "tables_short": tables_short,
        "wheelchair_requested": len(wc_guests),
        "wheelchair_accommodated": len(wc_seated),
        "wheelchair_unallocated": len(wc_unalloc),
        "wheelchair_bays_available": acc_bays_avail,
        "wheelchair_bays_used": acc_bays_used,
        "accessible_tables_available": len(acc_tables),
        "accessible_tables_used": sum(1 for t in acc_tables if len(occupancy[t.id]) > 0),
        "elderly_requested": len(elderly_guests),
        "elderly_warm_seated": len(elderly_warm),
        "elderly_cold_or_unmet": len(elderly_guests) - len(elderly_warm),
        "elderly_and_warm_requested": len(warm_guests),
        "elderly_warm_satisfied": len(warm_sat),
        "elderly_warm_unmet": len(warm_guests) - len(warm_sat),
        "draught_free_requested": len(draught_guests),
        "draught_free_satisfied": len(draught_sat),
        "fixed_heated_tables": len(fixed_heated_tables),
        "fixed_heated_seats_available": fixed_heated_seats_avail,
        "fixed_heated_seats_used": fixed_heated_seats_used,
        "movable_heaters_available": mv_avail,
        "movable_heaters_used": mv_used,
        "heater_tables_per_unit": per_unit,
        "movable_heater_tables": sorted(mv_set),
        "total_heated_tables": len(all_heated_tables),
        "total_heated_seats_used": total_heated_seats_used,
        "comfort_preferences_unmet": comfort_unmet_total,
        "recommendations": recommendations,
    }
    return unallocated_list, summary


def validate_hard_constraints(
    problem: SeatingProblem,
    assignments: dict[int, int],
    include_phase2: bool = False,
    *,
    allow_partial: Optional[bool] = None,
    heater_assignments: Optional[list[int]] = None,
) -> dict[str, object]:
    """Independently check a solver's assignment map against hard constraints.

    When include_phase2=False (default), checks the core hard constraints.
    When include_phase2=True, also includes explicit check rows for locked seating,
    table availability, and cancelled guest exclusion.
    """
    import math

    eff_partial = (
        problem.event_config.allocation_mode == "best_possible"
        if allow_partial is None
        else allow_partial
    )
    active_guests = problem.active_guests()
    cancelled_guests = problem.cancelled_guests()
    cancelled_ids = {g.id for g in cancelled_guests}
    guest_map = problem.guest_map()
    table_map = problem.table_map()
    movable_heated_set = {int(tid) for tid in (heater_assignments or [])}

    unique_violations: list[str] = []
    capacity_violations: list[str] = []
    accessibility_violations: list[str] = []
    grandparent_violations: list[str] = []
    heater_violations: list[str] = []
    conflict_violations: list[str] = []
    locked_violations: list[str] = []
    availability_violations: list[str] = []
    cancelled_violations: list[str] = []

    mv_avail = max(0, int(getattr(problem.event_config, "available_movable_heaters", 0) or 0))
    per_unit = max(1, int(getattr(problem.event_config, "heater_tables_per_unit", 1) or 1))
    valid_mv_tables: set[int] = set()
    for tid in sorted(movable_heated_set):
        t_obj = table_map.get(tid)
        if t_obj is None or not t_obj.available or not getattr(t_obj, "movable_heater_eligible", True):
            heater_violations.append(f"Movable heater assigned to ineligible/unavailable Table {tid}.")
        elif not t_obj.near_heater:
            valid_mv_tables.add(tid)
    movable_heaters_used = math.ceil(len(valid_mv_tables) / per_unit) if valid_mv_tables else 0
    if movable_heaters_used > mv_avail:
        heater_violations.append(
            f"Used {movable_heaters_used} movable heater unit(s), exceeding inventory ({mv_avail})."
        )

    def _is_heated_table(t_obj) -> bool:
        return bool(t_obj is not None and (t_obj.near_heater or t_obj.id in valid_mv_tables))

    unallocated_ids: list[int] = []
    occupancy: dict[int, list[int]] = {t.id: [] for t in problem.tables}

    # 1. Unique allocation (in strict mode every active guest is assigned; in best_possible only invalid table/unknown guest IDs violate)
    for g in active_guests:
        if g.id not in assignments:
            unallocated_ids.append(g.id)
            if not eff_partial:
                unique_violations.append(f"Guest #{g.id} ({g.name}) is unallocated.")
        else:
            tid = assignments[g.id]
            t = table_map.get(tid)
            if t is None:
                unique_violations.append(f"Guest #{g.id} assigned to unknown Table {tid}.")
            else:
                occupancy[tid].append(g.id)
                if not t.available:
                    msg = f"Guest #{g.id} ({g.name}) assigned to unavailable Table {tid}."
                    availability_violations.append(msg)
                    if not include_phase2:
                        unique_violations.append(msg)

    for gid in assignments:
        if gid not in guest_map:
            unique_violations.append(f"Unknown guest ID #{gid} present in assignment.")
        elif gid in cancelled_ids:
            cancelled_violations.append(
                f"Cancelled guest #{gid} ({guest_map[gid].name}) must not appear in allocation."
            )

    # 2. Table physical space capacity (respecting reserved_seats)
    for t in problem.tables:
        used_space = sum(max(1, guest_map[gid].space_required) for gid in occupancy[t.id])
        eff_cap = problem.effective_table_capacity(t)
        if used_space > eff_cap:
            res_msg = (
                f" (capacity {t.capacity} minus {t.reserved_seats} reserved)"
                if problem.constraints.reserved_seats and t.reserved_seats > 0
                else ""
            )
            capacity_violations.append(
                f"Table {t.id} uses {used_space} seat-units ({len(occupancy[t.id])} guests), exceeding allocatable capacity {eff_cap}{res_msg}."
            )

    # 3. Wheelchair accessibility & physical space bays
    wheelchair_guests = [g for g in active_guests if g.wheelchair]
    for g in wheelchair_guests:
        if not problem.constraints.wheelchair_accessibility:
            break
        if g.id not in assignments:
            if not eff_partial:
                accessibility_violations.append(
                    f"Wheelchair guest #{g.id} ({g.name}) was not assigned an accessible table."
                )
            continue
        t = table_map.get(assignments[g.id])
        if t is None or not t.accessible:
            accessibility_violations.append(
                f"Wheelchair guest #{g.id} ({g.name}) assigned to non-accessible Table {assignments[g.id]}."
            )
    if problem.constraints.wheelchair_accessibility:
        for t in problem.tables:
            if t.wheelchair_spots is not None:
                wc_count = sum(1 for gid in occupancy[t.id] if guest_map[gid].wheelchair)
                if wc_count > t.wheelchair_spots:
                    accessibility_violations.append(
                        f"Table {t.id} has {wc_count} wheelchair guest(s), exceeding {t.wheelchair_spots} physical wheelchair bay(s)."
                    )

    # 3b. Mandatory medical warmth / draught-free requirements
    mandatory_warmth_guests = [
        g for g in active_guests if g.has_mandatory_warmth(problem.constraints) or g.has_mandatory_draught_free(problem.constraints)
    ]
    for g in mandatory_warmth_guests:
        if g.id not in assignments:
            if not eff_partial:
                grandparent_violations.append(
                    f"Guest #{g.id} ({g.name}) requires mandatory warm/draught-free seating but was left unallocated."
                )
            continue
        t = table_map.get(assignments[g.id])
        if g.has_mandatory_warmth(problem.constraints) and not _is_heated_table(t):
            grandparent_violations.append(
                f"Guest #{g.id} ({g.name}) assigned to unheated Table {assignments[g.id]} despite mandatory warmth requirement."
            )
        if g.has_mandatory_draught_free(problem.constraints) and (t is None or not t.draught_free):
            grandparent_violations.append(
                f"Guest #{g.id} ({g.name}) assigned to draughty Table {assignments[g.id]} despite mandatory draught-free requirement."
            )

    # 4. Guest conflicts
    for a, b in problem.symmetric_conflicts():
        if a in assignments and b in assignments and assignments[a] == assignments[b]:
            conflict_violations.append(
                f"Conflicting guests #{a} ({guest_map[a].name}) and #{b} ({guest_map[b].name}) share Table {assignments[a]}."
            )

    # 4b. Mandatory sit-together grouping
    mandatory_pairs = problem.mandatory_grouping_pairs()
    mandatory_group_violations: list[str] = []
    for a, b in mandatory_pairs:
        if a in assignments and b in assignments and assignments[a] != assignments[b]:
            mandatory_group_violations.append(
                f"Mandatory sit-together guests #{a} ({guest_map[a].name}) and #{b} ({guest_map[b].name}) were separated (T{assignments[a]} vs T{assignments[b]})."
            )

    # 5. Locked seating (Phase 2 — always hard even in best_possible)
    locked_guests = [g for g in active_guests if g.locked]
    for g in locked_guests:
        if g.id not in assignments:
            locked_violations.append(
                f"Locked guest #{g.id} ({g.name}) was not assigned to Table {g.previous_table}."
            )
        elif g.previous_table is None or assignments[g.id] != g.previous_table:
            locked_violations.append(
                f"Locked guest #{g.id} ({g.name}) moved from Table {g.previous_table} to Table {assignments[g.id]}."
            )

    allocated_count = len(active_guests) - len(unallocated_ids)
    seated_wheelchair_count = sum(1 for g in wheelchair_guests if g.id in assignments)

    checks = [
        {
            "id": "unique_allocation",
            "label": "Unique Allocation",
            "description": (
                "Seated guests occupy one valid table without duplicate/invalid entries"
                if eff_partial
                else "Every active guest is assigned to exactly one valid table"
            ),
            "passed": len(unique_violations) == 0,
            "detail": (
                f"{allocated_count}/{len(active_guests)} active guests safely seated"
                + (" (partial best-possible)" if eff_partial and unallocated_ids else "")
                if not unique_violations
                else f"{len(unallocated_ids)} unallocated ({len(unique_violations)} issue(s))"
            ),
            "violations": unique_violations,
        },
        {
            "id": "table_capacity",
            "label": "Table Capacity & Physical Space",
            "description": "No table exceeds its physical seat-unit capacity (including wheelchair clearance)",
            "passed": len(capacity_violations) == 0,
            "detail": (
                f"All {len(problem.tables)} tables within physical capacity"
                if not capacity_violations
                else f"{len(capacity_violations)} table(s) over capacity"
            ),
            "violations": capacity_violations,
        },
        {
            "id": "wheelchair_accessibility",
            "label": "Wheelchair Accessibility & Space",
            "description": "Seated wheelchair users are on accessible tables within physical wheelchair bay limits",
            "passed": len(accessibility_violations) == 0,
            "detail": (
                f"{seated_wheelchair_count}/{len(wheelchair_guests)} wheelchair guest(s) placed on accessible tables within physical bay limits"
                if not accessibility_violations
                else f"{len(accessibility_violations)} accessibility/space violation(s)"
            ),
            "violations": accessibility_violations,
        },
        {
            "id": "guest_conflicts",
            "label": "Guest Conflicts",
            "description": "Conflicting guests do not share a table",
            "passed": len(conflict_violations) == 0,
            "detail": (
                f"All {len(problem.symmetric_conflicts())} conflict pair(s) separated"
                if not conflict_violations
                else f"{len(conflict_violations)} conflict pair(s) sharing a table"
            ),
            "violations": conflict_violations,
        },
    ]

    if heater_violations or mv_avail > 0 or valid_mv_tables:
        checks.append(
            {
                "id": "heater_inventory",
                "label": "Movable Heater Inventory",
                "description": "Activated movable heaters stay within physical inventory and eligible tables",
                "passed": len(heater_violations) == 0,
                "detail": (
                    f"{movable_heaters_used}/{mv_avail} movable heater unit(s) used"
                    if not heater_violations
                    else f"{len(heater_violations)} heater inventory violation(s)"
                ),
                "violations": heater_violations,
            }
        )

    if mandatory_warmth_guests:
        checks.append(
            {
                "id": "grandparent_warm_draught_free",
                "label": "Mandatory Warm & Draught-Free",
                "description": "Guests with mandatory warmth/draught-free requirements are placed safely",
                "passed": len(grandparent_violations) == 0,
                "detail": (
                    f"All {sum(1 for g in mandatory_warmth_guests if g.id in assignments)}/{len(mandatory_warmth_guests)} mandatory warmth guest(s) accommodated"
                    if not grandparent_violations
                    else f"{len(grandparent_violations)} mandatory warmth placement violation(s)"
                ),
                "violations": grandparent_violations,
            }
        )

    if mandatory_pairs:
        checks.append(
            {
                "id": "mandatory_grouping",
                "label": "Mandatory Sit-Together Grouping",
                "description": "Guests linked via must_sit_with share the same table",
                "passed": len(mandatory_group_violations) == 0,
                "detail": (
                    f"All {len(mandatory_pairs)} mandatory sit-together pair(s) grouped"
                    if not mandatory_group_violations
                    else f"{len(mandatory_group_violations)} mandatory group separation violation(s)"
                ),
                "violations": mandatory_group_violations,
            }
        )

    hard_diplomacy_rules = [r for r in problem.active_diplomacy_rules() if r.enforcement == "hard"]
    if hard_diplomacy_rules:
        dip_hard_viols, _, _, _, _ = _evaluate_diplomacy_rules(problem, assignments)
        checks.append(
            {
                "id": "diplomacy_rules",
                "label": "Diplomacy & Protocol Rules",
                "description": "All strict (hard) diplomacy, separation, zone-distance, and VIP protocol rules are satisfied",
                "passed": len(dip_hard_viols) == 0,
                "detail": (
                    f"All {len(hard_diplomacy_rules)} strict diplomacy rule(s) satisfied"
                    if not dip_hard_viols
                    else f"{len(dip_hard_viols)} strict diplomacy violation(s)"
                ),
                "violations": dip_hard_viols,
            }
        )

    if include_phase2 or locked_violations or availability_violations or cancelled_violations:
        unavailable_count = len([t for t in problem.tables if not t.available])
        checks.extend(
            [
                {
                    "id": "locked_seating",
                    "label": "Locked Seating",
                    "description": "Locked guests must retain their previous table",
                    "passed": len(locked_violations) == 0,
                    "detail": (
                        f"All {len(locked_guests)} locked guest(s) retained"
                        if not locked_violations
                        else f"{len(locked_violations)} locked guest violation(s)"
                    ),
                    "violations": locked_violations,
                },
                {
                    "id": "table_availability",
                    "label": "Table Availability",
                    "description": "Unavailable tables must not receive any guests",
                    "passed": len(availability_violations) == 0,
                    "detail": (
                        f"0 guests on {unavailable_count} unavailable table(s)"
                        if not availability_violations
                        else f"{len(availability_violations)} guest(s) on unavailable table(s)"
                    ),
                    "violations": availability_violations,
                },
                {
                    "id": "cancelled_excluded",
                    "label": "Cancelled Guests Excluded",
                    "description": "Cancelled guests must not appear in the updated allocation",
                    "passed": len(cancelled_violations) == 0,
                    "detail": (
                        f"All {len(cancelled_guests)} cancelled guest(s) excluded"
                        if not cancelled_violations
                        else f"{len(cancelled_violations)} cancelled guest(s) still allocated"
                    ),
                    "violations": cancelled_violations,
                },
            ]
        )

    total_violations = sum(len(c["violations"]) for c in checks)

    return {
        "all_passed": all(c["passed"] for c in checks),
        "complete_allocation": len(unallocated_ids) == 0,
        "allocated_count": allocated_count,
        "unallocated_guest_ids": unallocated_ids,
        "total_violations": total_violations,
        "checks": checks,
    }
