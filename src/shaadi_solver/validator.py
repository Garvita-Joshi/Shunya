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

    # 2. Total physical space capacity check (active non-cancelled guests only)
    avail_tables = problem.available_tables()
    total_guests = len(active_guests)
    total_space_required = sum(max(1, g.space_required) for g in active_guests)
    total_available_seats = sum(max(0, t.capacity) for t in avail_tables)
    if total_space_required > total_available_seats:
        deficit = total_space_required - total_available_seats
        unavailable_count = len(problem.tables) - len(avail_tables)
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
                    f"but only {total_available_seats} available seat-unit(s) exist (short by {deficit})."
                ),
                suggestion=f"Add at least {deficit} more seat-unit(s){extra_hint}.",
            )
        )

    # 3. Wheelchair accessibility & physical space capacity check
    wheelchair_guests = [g for g in active_guests if g.wheelchair]
    wheelchair_space_needed = sum(max(1, g.space_required) for g in wheelchair_guests)
    accessible_seats = sum(
        max(0, t.capacity)
        for t in avail_tables
        if t.accessible and (t.wheelchair_spots is None or t.wheelchair_spots > 0)
    )
    accessible_wc_spots = sum(
        (t.wheelchair_spots if t.wheelchair_spots is not None else max(0, t.capacity))
        for t in avail_tables
        if t.accessible
    )
    if wheelchair_space_needed > accessible_seats or len(wheelchair_guests) > accessible_wc_spots:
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
    if grandparent_guests:
        gp_space_needed = sum(max(1, g.space_required) for g in grandparent_guests)
        warm_df_seats = sum(
            max(0, t.capacity)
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
                max(0, t.capacity)
                for t in avail_tables
                if t.accessible
                and t.near_heater
                and t.draught_free
                and (t.wheelchair_spots is None or t.wheelchair_spots > 0)
            )
            wc_gp_spots = sum(
                (t.wheelchair_spots if t.wheelchair_spots is not None else max(0, t.capacity))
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
        locked_space = sum(max(1, guest_map_diag[gid].space_required) for gid in gids)
        if locked_space > t_obj.capacity:
            issues.append(
                DiagnosticIssue(
                    code="LOCKED_CAPACITY_EXCEEDED",
                    message=(
                        f"Locked guests at Table {tid} require {locked_space} seat-units, exceeding its capacity of {t_obj.capacity}."
                    ),
                    suggestion=f"Unlock guest(s) at Table {tid} or increase its capacity.",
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

    return issues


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
        if g and g.wheelchair and not t.accessible:
            violations.append(
                f"H3 (Accessibility): Wheelchair guest {g.id} ({g.name}) assigned to non-accessible Table {tid}."
            )
        # H_GP: Grandparents must be at warm, draught-free tables
        if g and g.grandparent and (not t.near_heater or not t.draught_free):
            violations.append(
                f"H_GP (Grandparent Warm & Draught-Free): Grandparent {g.id} ({g.name}) assigned to Table {tid} "
                f"(near_heater={t.near_heater}, draught_free={t.draught_free})."
            )
        # H6: Locked seating
        if g and g.locked and g.previous_table != tid:
            violations.append(
                f"H6 (Locked seating): Locked guest {g.id} ({g.name}) moved from Table {g.previous_table} to Table {tid}."
            )
        occupancy[tid].append(gid)

    # H2: Table physical space capacity & H3b: Wheelchair physical spots
    for t in problem.tables:
        used_space = sum(max(1, guest_map[gid].space_required) for gid in occupancy[t.id])
        if used_space > t.capacity:
            violations.append(
                f"H2 (Capacity): Table {t.id} uses {used_space} seat-units ({len(occupancy[t.id])} guests), exceeding capacity {t.capacity}."
            )
        if t.wheelchair_spots is not None:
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

    # Soft constraints scoring (active guests only)
    weights = problem.weights

    # S1: Family splits (extra tables beyond 1 per active family of size >= 2)
    family_splits = 0
    for _fam_id, member_ids in problem.families().items():
        tables_used = {assignments[mid] for mid in member_ids if mid in assignments}
        if len(tables_used) > 1:
            family_splits += len(tables_used) - 1
    family_split_penalty = family_splits * weights.family_split

    # S2: Elderly without heater
    elderly_without_heater = 0
    for g in active_guests:
        if g.elderly and g.id in assignments:
            t = table_map.get(assignments[g.id])
            if t and not t.near_heater:
                elderly_without_heater += 1
    elderly_penalty = elderly_without_heater * weights.elderly_no_heater

    # S3: Minimum movement (only previously seated active guests; never new or cancelled)
    guests_moved = 0
    guests_retained = 0
    for g in active_guests:
        if g.previous_table is not None and g.id in assignments:
            if assignments[g.id] != g.previous_table:
                guests_moved += 1
            else:
                guests_retained += 1
    movement_penalty = guests_moved * weights.guest_movement

    # S4: VIP distance from stage
    vip_distance_sum = 0
    for g in active_guests:
        if g.vip and g.id in assignments:
            t = table_map.get(assignments[g.id])
            if t:
                vip_distance_sum += t.distance_from_stage
    vip_penalty = vip_distance_sum * weights.vip_distance

    # S5: Individual warm-table preferences
    warm_pref_unmet = 0
    for g in active_guests:
        if g.prefers_warm and g.id in assignments:
            t = table_map.get(assignments[g.id])
            if t and not t.near_heater:
                warm_pref_unmet += 1
    warm_pref_penalty = warm_pref_unmet * weights.warm_preference

    # S6: Weighted Social Relationship Graph
    resolved_rels, _, _ = problem.resolved_relationship_graph()
    rel_scale = max(0, weights.relationship_scale)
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

    total_penalty = (
        family_split_penalty
        + elderly_penalty
        + movement_penalty
        + vip_penalty
        + warm_pref_penalty
        + relationship_penalty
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

    # 2. Table physical space capacity
    for t in problem.tables:
        used_space = sum(max(1, guest_map[gid].space_required) for gid in occupancy[t.id])
        if used_space > t.capacity:
            capacity_violations.append(
                f"Table {t.id} uses {used_space} seat-units ({len(occupancy[t.id])} guests), exceeding capacity {t.capacity}."
            )

    # 3. Wheelchair accessibility & physical space bays
    wheelchair_guests = [g for g in active_guests if g.wheelchair]
    for g in wheelchair_guests:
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
    for t in problem.tables:
        if t.wheelchair_spots is not None:
            wc_count = sum(1 for gid in occupancy[t.id] if guest_map[gid].wheelchair)
            if wc_count > t.wheelchair_spots:
                accessibility_violations.append(
                    f"Table {t.id} has {wc_count} wheelchair guest(s), exceeding {t.wheelchair_spots} physical wheelchair bay(s)."
                )

    # 3b. Grandparents guaranteed warm & draught-free
    grandparent_guests = [g for g in active_guests if g.grandparent]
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

    if grandparent_guests:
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
