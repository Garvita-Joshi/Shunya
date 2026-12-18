"""Pre-solve input validation, infeasibility diagnostics, and unified solution verification."""

from __future__ import annotations

from collections import Counter

from .models import DiagnosticIssue, ScoreBreakdown, SeatingProblem


def validate_and_diagnose(problem: SeatingProblem) -> list[DiagnosticIssue]:
    """Check input integrity and detect obvious infeasibility conditions with actionable advice."""
    issues: list[DiagnosticIssue] = []

    # 1. Duplicate IDs
    guest_counts = Counter(g.id for g in problem.guests)
    for gid, count in guest_counts.items():
        if count > 1:
            issues.append(
                DiagnosticIssue(
                    code="DUPLICATE_GUEST_ID",
                    message=f"Guest ID {gid} appears {count} times.",
                    suggestion="Ensure every guest has a unique integer ID.",
                )
            )

    table_counts = Counter(t.id for t in problem.tables)
    for tid, count in table_counts.items():
        if count > 1:
            issues.append(
                DiagnosticIssue(
                    code="DUPLICATE_TABLE_ID",
                    message=f"Table ID {tid} appears {count} times.",
                    suggestion="Ensure every table has a unique integer ID.",
                )
            )

    for t in problem.tables:
        if t.capacity < 0:
            issues.append(
                DiagnosticIssue(
                    code="NEGATIVE_CAPACITY",
                    message=f"Table {t.id} has negative capacity ({t.capacity}).",
                    suggestion=f"Set capacity of Table {t.id} to 0 or greater.",
                )
            )

    active_guests = problem.active_guests()

    for g in active_guests:
        if g.id in g.conflicts:
            issues.append(
                DiagnosticIssue(
                    code="SELF_CONFLICT",
                    message=f"Guest {g.id} ({g.name}) lists themselves in conflicts.",
                    suggestion=f"Remove {g.id} from Guest {g.id}'s conflicts list.",
                )
            )

    # 2. Total physical space capacity check (active non-cancelled guests vs effective table capacity)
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
        issues.append(
            DiagnosticIssue(
                code="INSUFFICIENT_CAPACITY",
                message=(
                    f"{total_guests} active guests require {total_space_required} physical seat-unit(s), "
                    f"but only {total_available_seats} allocatable seat-unit(s) exist{res_hint} (short by {deficit})."
                ),
                suggestion=f"Add at least {deficit} more seat-unit(s){extra_hint}.",
            )
        )

    # 3. Wheelchair accessibility & physical space capacity check
    wheelchair_guests = [g for g in active_guests if g.wheelchair]
    wheelchair_space_needed = sum(max(1, g.space_required) for g in wheelchair_guests)
    accessible_seats = sum(
        problem.effective_table_capacity(t)
        for t in avail_tables
        if t.accessible and (t.wheelchair_spots is None or t.wheelchair_spots > 0)
    )
    accessible_wc_spots = sum(
        min(
            problem.effective_table_capacity(t),
            (t.wheelchair_spots if t.wheelchair_spots is not None else problem.effective_table_capacity(t)),
        )
        for t in avail_tables
        if t.accessible
    )
    if problem.constraints.wheelchair_accessibility and (
        wheelchair_space_needed > accessible_seats or len(wheelchair_guests) > accessible_wc_spots
    ):
        deficit_space = max(0, wheelchair_space_needed - accessible_seats)
        deficit_spots = max(0, len(wheelchair_guests) - accessible_wc_spots)
        issues.append(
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

    # 3b. Grandparents warm & draught-free guaranteed capacity check
    grandparent_guests = [g for g in active_guests if g.grandparent]
    if grandparent_guests and problem.constraints.grandparent_comfort:
        gp_space_needed = sum(max(1, g.space_required) for g in grandparent_guests)
        warm_df_seats = sum(
            problem.effective_table_capacity(t)
            for t in avail_tables
            if t.near_heater and t.draught_free
        )
        if gp_space_needed > warm_df_seats:
            deficit = gp_space_needed - warm_df_seats
            issues.append(
                DiagnosticIssue(
                    code="INSUFFICIENT_GRANDPARENT_WARM_DRAUGHT_FREE",
                    message=(
                        f"{len(grandparent_guests)} grandparent(s) require {gp_space_needed} warm, "
                        f"draught-free seat-unit(s), but only {warm_df_seats} exist (short by {deficit})."
                    ),
                    suggestion=f"Mark additional tables as near_heater and draught_free (need +{deficit} seat-unit(s)).",
                )
            )
        wc_gp = [g for g in grandparent_guests if g.wheelchair]
        if wc_gp:
            wc_gp_space = sum(max(1, g.space_required) for g in wc_gp)
            wc_gp_seats = sum(
                problem.effective_table_capacity(t)
                for t in avail_tables
                if t.accessible
                and t.near_heater
                and t.draught_free
                and (t.wheelchair_spots is None or t.wheelchair_spots > 0)
            )
            wc_gp_spots = sum(
                min(
                    problem.effective_table_capacity(t),
                    (t.wheelchair_spots if t.wheelchair_spots is not None else problem.effective_table_capacity(t)),
                )
                for t in avail_tables
                if t.accessible and t.near_heater and t.draught_free
            )
            if wc_gp_space > wc_gp_seats or len(wc_gp) > wc_gp_spots:
                issues.append(
                    DiagnosticIssue(
                        code="INSUFFICIENT_WHEELCHAIR_GRANDPARENT_SPACE",
                        message=(
                            f"{len(wc_gp)} wheelchair grandparent(s) need accessible, warm, draught-free "
                            f"tables with sufficient wheelchair bays, but capacity is insufficient."
                        ),
                        suggestion="Ensure enough tables are accessible, near_heater, draught_free, and have wheelchair_spots.",
                    )
                )

    # 4. Locked seating checks (active guests only)
    table_map = problem.table_map()
    locked_by_table: dict[int, list[int]] = {}
    for g in active_guests:
        if not g.locked:
            continue
        if g.previous_table is None:
            issues.append(
                DiagnosticIssue(
                    code="LOCKED_WITHOUT_TABLE",
                    message=f"Guest {g.id} ({g.name}) is locked but has no previous_table.",
                    suggestion=f"Set previous_table for Guest {g.id} or set locked=false.",
                )
            )
            continue
        t = table_map.get(g.previous_table)
        if t is None:
            issues.append(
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
            issues.append(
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
        if g.wheelchair and (
            not t.accessible or (t.wheelchair_spots is not None and t.wheelchair_spots <= 0)
        ):
            issues.append(
                DiagnosticIssue(
                    code="LOCKED_WHEELCHAIR_INACCESSIBLE",
                    message=(
                        f"Wheelchair Guest {g.id} ({g.name}) is locked to non-accessible Table {t.id}."
                    ),
                    suggestion=f"Unlock Guest {g.id} or mark Table {t.id} as accessible.",
                )
            )
        if g.grandparent and (not t.near_heater or not t.draught_free):
            issues.append(
                DiagnosticIssue(
                    code="LOCKED_GRANDPARENT_COLD_OR_DRAUGHTY",
                    message=(
                        f"Grandparent Guest {g.id} ({g.name}) is locked to Table {t.id}, "
                        f"which is not both warm (near heater) and draught-free."
                    ),
                    suggestion=f"Unlock Guest {g.id} or mark Table {t.id} as near_heater and draught_free.",
                )
            )
        locked_by_table.setdefault(t.id, []).append(g.id)

    guest_map_diag = problem.guest_map()
    for tid, gids in locked_by_table.items():
        t_obj = table_map[tid]
        eff_cap = problem.effective_table_capacity(t_obj)
        locked_space = sum(max(1, guest_map_diag[gid].space_required) for gid in gids)
        if locked_space > eff_cap:
            issues.append(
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
                issues.append(
                    DiagnosticIssue(
                        code="LOCKED_WHEELCHAIR_SPOTS_EXCEEDED",
                        message=(
                            f"{locked_wc} wheelchair guest(s) locked to Table {tid}, exceeding {t_obj.wheelchair_spots} wheelchair spot(s)."
                        ),
                        suggestion=f"Unlock wheelchair guest(s) at Table {tid} or increase wheelchair_spots.",
                    )
                )

    # Check conflicts among locked guests on the same table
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
            issues.append(
                DiagnosticIssue(
                    code="LOCKED_CONFLICT",
                    message=(
                        f"Conflicting guests {ga.id} ({ga.name}) and {gb.id} ({gb.name}) "
                        f"are both locked to Table {ga.previous_table}."
                    ),
                    suggestion="Unlock at least one of these conflicting guests.",
                )
            )

    # 5. Mandatory sit-together grouping checks (must_sit_with connected components)
    for comp in problem.mandatory_grouping_components():
        comp_set = set(comp)
        comp_guests = [guest_map_diag[gid] for gid in comp]
        # Internal conflict check
        for a, b in conflicts:
            if a in comp_set and b in comp_set:
                issues.append(
                    DiagnosticIssue(
                        code="MANDATORY_GROUP_CONFLICT",
                        message=(
                            f"Guests {a} ({guest_map_diag[a].name}) and {b} ({guest_map_diag[b].name}) "
                            f"are linked via must_sit_with AND have a strict conflict."
                        ),
                        suggestion="Remove either the mandatory sit-together link or the conflict.",
                    )
                )
        # Conflicting locked tables within component
        locked_tids = {
            g.previous_table for g in comp_guests if g.locked and g.previous_table is not None
        }
        if len(locked_tids) > 1:
            issues.append(
                DiagnosticIssue(
                    code="MANDATORY_GROUP_LOCK_MISMATCH",
                    message=(
                        f"Mandatory sit-together group {comp} has members locked to different tables {sorted(locked_tids)}."
                    ),
                    suggestion="Unlock conflicting members or lock them to the same table.",
                )
            )
        # Verify at least one available table can fit the whole component simultaneously
        comp_space = sum(max(1, g.space_required) for g in comp_guests)
        comp_wc = sum(1 for g in comp_guests if g.wheelchair)
        comp_gp = any(g.grandparent for g in comp_guests)
        fitting_tables = [
            t
            for t in avail_tables
            if problem.effective_table_capacity(t) >= comp_space
            and (
                not problem.constraints.wheelchair_accessibility
                or comp_wc == 0
                or (t.accessible and (t.wheelchair_spots is None or t.wheelchair_spots >= comp_wc))
            )
            and (
                not problem.constraints.grandparent_comfort
                or not comp_gp
                or (t.near_heater and t.draught_free)
            )
            and (not locked_tids or t.id in locked_tids)
        ]
        if not fitting_tables:
            issues.append(
                DiagnosticIssue(
                    code="MANDATORY_GROUP_NO_ELIGIBLE_TABLE",
                    message=(
                        f"Mandatory sit-together group {comp} ({comp_space} seat-units) cannot fit together at any available table."
                    ),
                    suggestion="Increase table capacity, add accessibility/heater support, or split must_sit_with links.",
                )
            )

    # 6. Pre-solve feasibility diagnostics for HARD diplomacy rules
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
                        issues.append(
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
                need_gp = any(guest_map_diag[gid].grandparent for gid in members)
                locked_tids = {
                    guest_map_diag[gid].previous_table
                    for gid in members
                    if guest_map_diag[gid].locked and guest_map_diag[gid].previous_table is not None
                }
                fitting = [
                    t
                    for t in avail_tables
                    if problem.effective_table_capacity(t) >= need_space
                    and (
                        not problem.constraints.wheelchair_accessibility
                        or need_wc == 0
                        or (t.accessible and (t.wheelchair_spots is None or t.wheelchair_spots >= need_wc))
                    )
                    and (
                        not problem.constraints.grandparent_comfort
                        or not need_gp
                        or (t.near_heater and t.draught_free)
                    )
                    and (not locked_tids or t.id in locked_tids)
                ]
                if not fitting:
                    issues.append(
                        DiagnosticIssue(
                            code="DIPLOMACY_GROUP_TOO_LARGE",
                            message=(
                                f"Hard diplomacy rule '{rule.label}' groups {len(members)} guests ({need_space} seat-units), "
                                f"which cannot fit together at any eligible available table."
                            ),
                            suggestion="Switch this rule to 'prefer_proximity' (nearby tables), make it Soft, or increase table capacity.",
                        )
                    )

        elif rule.rule_type == "keep_distance":
            if src and tgt and len(distinct_zones) < 2:
                issues.append(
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
                    issues.append(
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
                        issues.append(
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
                    issues.append(
                        DiagnosticIssue(
                            code="DIPLOMACY_VIP_ZONE_CAPACITY",
                            message=(
                                f"Hard VIP protocol rule '{rule.label}' requires {need_space} seat-units in zones "
                                f"{rule.target_zones}, but only {elig_cap} available seat-units exist there."
                            ),
                            suggestion="Add more tables to the VIP zone or switch the rule to Soft.",
                        )
                    )

    return issues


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
    problem: SeatingProblem, assignments: dict[int, int]
) -> tuple[list[str], ScoreBreakdown]:
    """Verify every hard constraint and compute exact soft-constraint penalty breakdown."""
    violations: list[str] = []
    active_guests = problem.active_guests()
    cancelled_ids = {g.id for g in problem.cancelled_guests()}
    guest_map = problem.guest_map()
    table_map = problem.table_map()

    # H1: Unique allocation for active guests
    for g in active_guests:
        if g.id not in assignments:
            violations.append(f"H1 (Unassigned): Guest {g.id} ({g.name}) has no table assignment.")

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
        if gid in cancelled_ids:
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
        # H_GP: Grandparents must be at warm, draught-free tables
        if (
            problem.constraints.grandparent_comfort
            and g
            and g.grandparent
            and (not t.near_heater or not t.draught_free)
        ):
            violations.append(
                f"H_GP (Grandparent Warm & Draught-Free): Grandparent {g.id} ({g.name}) assigned to Table {tid} "
                f"(near_heater={t.near_heater}, draught_free={t.draught_free})."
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

    # S2: Elderly without heater
    elderly_without_heater = 0
    for g in active_guests:
        if g.elderly and g.id in assignments:
            t = table_map.get(assignments[g.id])
            if t and not t.near_heater:
                elderly_without_heater += 1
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

    # S5: Individual warm-table preferences
    warm_pref_unmet = 0
    for g in active_guests:
        if g.prefers_warm and g.id in assignments:
            t = table_map.get(assignments[g.id])
            if t and not t.near_heater:
                warm_pref_unmet += 1
    warm_pref_penalty = (
        warm_pref_unmet * weights.warm_preference
        if constraints_cfg.comfort_preferences
        else 0
    )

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

    total_penalty = (
        family_split_penalty
        + social_group_split_penalty
        + elderly_penalty
        + movement_penalty
        + vip_penalty
        + warm_pref_penalty
        + comfort_penalty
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
    )
    return violations, breakdown


def validate_hard_constraints(
    problem: SeatingProblem,
    assignments: dict[int, int],
    include_phase2: bool = False,
) -> dict[str, object]:
    """Independently check a solver's assignment map against hard constraints.

    When include_phase2=False (default), checks the 4 Phase 1 hard constraints.
    When include_phase2=True, checks all 7 Phase 2 hard constraints (adding
    locked seating, unavailable tables, and cancelled guest exclusion).
    """
    active_guests = problem.active_guests()
    cancelled_guests = problem.cancelled_guests()
    cancelled_ids = {g.id for g in cancelled_guests}
    guest_map = problem.guest_map()
    table_map = problem.table_map()

    unique_violations: list[str] = []
    capacity_violations: list[str] = []
    accessibility_violations: list[str] = []
    grandparent_violations: list[str] = []
    conflict_violations: list[str] = []
    locked_violations: list[str] = []
    availability_violations: list[str] = []
    cancelled_violations: list[str] = []

    unallocated_ids: list[int] = []
    occupancy: dict[int, list[int]] = {t.id: [] for t in problem.tables}

    # 1. Unique allocation (every active guest assigned exactly once to an existing table)
    for g in active_guests:
        if g.id not in assignments:
            unallocated_ids.append(g.id)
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

    # 3b. Grandparents guaranteed warm & draught-free
    grandparent_guests = [g for g in active_guests if g.grandparent]
    if problem.constraints.grandparent_comfort:
        for g in grandparent_guests:
            if g.id not in assignments:
                grandparent_violations.append(
                    f"Grandparent #{g.id} ({g.name}) was not assigned a warm, draught-free table."
                )
                continue
            t = table_map.get(assignments[g.id])
            if t is None or not t.near_heater or not t.draught_free:
                grandparent_violations.append(
                    f"Grandparent #{g.id} ({g.name}) assigned to Table {assignments[g.id]} "
                    f"(near_heater={getattr(t, 'near_heater', False)}, draught_free={getattr(t, 'draught_free', False)})."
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

    # 5. Locked seating (Phase 2)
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

    checks = [
        {
            "id": "unique_allocation",
            "label": "Unique Allocation",
            "description": "Every active guest is assigned to exactly one valid table",
            "passed": len(unique_violations) == 0,
            "detail": (
                f"{allocated_count}/{len(active_guests)} active guests allocated"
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
            "description": "Wheelchair users are on accessible tables within physical wheelchair bay limits",
            "passed": len(accessibility_violations) == 0,
            "detail": (
                f"All {len(wheelchair_guests)} wheelchair guest(s) on accessible tables with physical space"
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

    if grandparent_guests and problem.constraints.grandparent_comfort:
        checks.append(
            {
                "id": "grandparent_warm_draught_free",
                "label": "Grandparents Warm & Draught-Free",
                "description": "Grandparents are guaranteed warm (near heater), draught-free tables",
                "passed": len(grandparent_violations) == 0,
                "detail": (
                    f"All {len(grandparent_guests)} grandparent(s) guaranteed warm & draught-free"
                    if not grandparent_violations
                    else f"{len(grandparent_violations)} grandparent placement violation(s)"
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

    if include_phase2:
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
        "allocated_count": allocated_count,
        "unallocated_guest_ids": unallocated_ids,
        "total_violations": total_violations,
        "checks": checks,
    }
