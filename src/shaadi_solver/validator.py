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

    for g in problem.guests:
        if g.id in g.conflicts:
            issues.append(
                DiagnosticIssue(
                    code="SELF_CONFLICT",
                    message=f"Guest {g.id} ({g.name}) lists themselves in conflicts.",
                    suggestion=f"Remove {g.id} from Guest {g.id}'s conflicts list.",
                )
            )

    # 2. Total capacity check
    avail_tables = problem.available_tables()
    total_guests = len(problem.guests)
    total_available_seats = sum(max(0, t.capacity) for t in avail_tables)
    if total_guests > total_available_seats:
        deficit = total_guests - total_available_seats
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
                    f"{total_guests} guests require seats, but only "
                    f"{total_available_seats} available seats exist (short by {deficit})."
                ),
                suggestion=f"Add at least {deficit} more seat(s){extra_hint}.",
            )
        )

    # 3. Wheelchair accessibility capacity check
    wheelchair_guests = [g for g in problem.guests if g.wheelchair]
    accessible_seats = sum(
        max(0, t.capacity) for t in avail_tables if t.accessible
    )
    if len(wheelchair_guests) > accessible_seats:
        deficit = len(wheelchair_guests) - accessible_seats
        issues.append(
            DiagnosticIssue(
                code="INSUFFICIENT_ACCESSIBLE_CAPACITY",
                message=(
                    f"{len(wheelchair_guests)} wheelchair guest(s) need accessible seating, "
                    f"but only {accessible_seats} accessible seat(s) are available."
                ),
                suggestion=(
                    f"Add an accessible table or mark existing table(s) accessible "
                    f"to provide at least {deficit} more accessible seat(s)."
                ),
            )
        )

    # 4. Locked seating checks
    table_map = problem.table_map()
    locked_by_table: dict[int, list[int]] = {}
    for g in problem.guests:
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
        if g.wheelchair and not t.accessible:
            issues.append(
                DiagnosticIssue(
                    code="LOCKED_WHEELCHAIR_INACCESSIBLE",
                    message=(
                        f"Wheelchair Guest {g.id} ({g.name}) is locked to non-accessible Table {t.id}."
                    ),
                    suggestion=f"Unlock Guest {g.id} or mark Table {t.id} as accessible.",
                )
            )
        locked_by_table.setdefault(t.id, []).append(g.id)

    for tid, gids in locked_by_table.items():
        cap = table_map[tid].capacity
        if len(gids) > cap:
            issues.append(
                DiagnosticIssue(
                    code="LOCKED_CAPACITY_EXCEEDED",
                    message=(
                        f"{len(gids)} guests are locked to Table {tid}, exceeding its capacity of {cap}."
                    ),
                    suggestion=f"Unlock at least {len(gids) - cap} guest(s) at Table {tid} or increase its capacity.",
                )
            )

    # Check conflicts among locked guests on the same table
    conflicts = problem.symmetric_conflicts()
    for a, b in conflicts:
        ga = problem.guest_map()[a]
        gb = problem.guest_map()[b]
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
    guest_map = problem.guest_map()
    table_map = problem.table_map()

    # H1: Unique allocation
    for g in problem.guests:
        if g.id not in assignments:
            violations.append(f"H1 (Unassigned): Guest {g.id} ({g.name}) has no table assignment.")

    for gid in assignments:
        if gid not in guest_map:
            violations.append(f"H1 (Unknown guest): Assignment contains unknown guest ID {gid}.")

    # Track per-table occupancy
    occupancy: dict[int, list[int]] = {t.id: [] for t in problem.tables}
    for gid, tid in assignments.items():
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
        # H6: Locked seating
        if g and g.locked and g.previous_table != tid:
            violations.append(
                f"H6 (Locked seating): Locked guest {g.id} ({g.name}) moved from Table {g.previous_table} to Table {tid}."
            )
        occupancy[tid].append(gid)

    # H2: Table capacity
    for t in problem.tables:
        count = len(occupancy[t.id])
        if count > t.capacity:
            violations.append(
                f"H2 (Capacity): Table {t.id} has {count} guests (capacity {t.capacity})."
            )

    # H4: Guest conflicts
    for a, b in problem.symmetric_conflicts():
        if a in assignments and b in assignments and assignments[a] == assignments[b]:
            ga = guest_map[a]
            gb = guest_map[b]
            violations.append(
                f"H4 (Conflict): Guests {a} ({ga.name}) and {b} ({gb.name}) share Table {assignments[a]}."
            )

    # Soft constraints scoring
    weights = problem.weights

    # S1: Family splits (extra tables beyond 1 per family of size >= 2)
    family_splits = 0
    for _fam_id, member_ids in problem.families().items():
        tables_used = {assignments[mid] for mid in member_ids if mid in assignments}
        if len(tables_used) > 1:
            family_splits += len(tables_used) - 1
    family_split_penalty = family_splits * weights.family_split

    # S2: Elderly without heater
    elderly_without_heater = 0
    for g in problem.guests:
        if g.elderly and g.id in assignments:
            t = table_map.get(assignments[g.id])
            if t and not t.near_heater:
                elderly_without_heater += 1
    elderly_penalty = elderly_without_heater * weights.elderly_no_heater

    # S3: Minimum movement
    guests_moved = 0
    for g in problem.guests:
        if g.previous_table is not None and g.id in assignments:
            if assignments[g.id] != g.previous_table:
                guests_moved += 1
    movement_penalty = guests_moved * weights.guest_movement

    # S4: VIP distance from stage
    vip_distance_sum = 0
    for g in problem.guests:
        if g.vip and g.id in assignments:
            t = table_map.get(assignments[g.id])
            if t:
                vip_distance_sum += t.distance_from_stage
    vip_penalty = vip_distance_sum * weights.vip_distance

    total_penalty = (
        family_split_penalty + elderly_penalty + movement_penalty + vip_penalty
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
    )
    return violations, breakdown


def validate_hard_constraints(
    problem: SeatingProblem, assignments: dict[int, int]
) -> dict[str, object]:
    """Independently check a solver's assignment map against all four Phase 1 hard constraints.

    Returns a structured per-constraint PASS/FAIL report shared across Greedy and CP-SAT.
    """
    guest_map = problem.guest_map()
    table_map = problem.table_map()

    unique_violations: list[str] = []
    capacity_violations: list[str] = []
    accessibility_violations: list[str] = []
    conflict_violations: list[str] = []

    unallocated_ids: list[int] = []
    occupancy: dict[int, list[int]] = {t.id: [] for t in problem.tables}

    # 1. Unique allocation (every guest assigned exactly once to an existing, available table)
    for g in problem.guests:
        if g.id not in assignments:
            unallocated_ids.append(g.id)
            unique_violations.append(f"Guest #{g.id} ({g.name}) is unallocated.")
        else:
            tid = assignments[g.id]
            t = table_map.get(tid)
            if t is None:
                unique_violations.append(f"Guest #{g.id} assigned to unknown Table {tid}.")
            elif not t.available:
                unique_violations.append(f"Guest #{g.id} assigned to unavailable Table {tid}.")
            else:
                occupancy[tid].append(g.id)

    for gid in assignments:
        if gid not in guest_map:
            unique_violations.append(f"Unknown guest ID #{gid} present in assignment.")

    # 2. Table capacity
    for t in problem.tables:
        count = len(occupancy[t.id])
        if count > t.capacity:
            capacity_violations.append(
                f"Table {t.id} has {count} guests, exceeding capacity {t.capacity}."
            )

    # 3. Wheelchair accessibility
    wheelchair_guests = [g for g in problem.guests if g.wheelchair]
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

    # 4. Guest conflicts
    for a, b in problem.symmetric_conflicts():
        if a in assignments and b in assignments and assignments[a] == assignments[b]:
            conflict_violations.append(
                f"Conflicting guests #{a} ({guest_map[a].name}) and #{b} ({guest_map[b].name}) share Table {assignments[a]}."
            )

    allocated_count = len(problem.guests) - len(unallocated_ids)
    total_violations = (
        len(unique_violations)
        + len(capacity_violations)
        + len(accessibility_violations)
        + len(conflict_violations)
    )

    checks = [
        {
            "id": "unique_allocation",
            "label": "Unique Allocation",
            "description": "Every guest is assigned to exactly one valid table",
            "passed": len(unique_violations) == 0,
            "detail": (
                f"{allocated_count}/{len(problem.guests)} guests allocated"
                if not unique_violations
                else f"{len(unallocated_ids)} unallocated ({len(unique_violations)} issue(s))"
            ),
            "violations": unique_violations,
        },
        {
            "id": "table_capacity",
            "label": "Table Capacity",
            "description": "No table exceeds its seat capacity",
            "passed": len(capacity_violations) == 0,
            "detail": (
                f"All {len(problem.tables)} tables within capacity"
                if not capacity_violations
                else f"{len(capacity_violations)} table(s) over capacity"
            ),
            "violations": capacity_violations,
        },
        {
            "id": "wheelchair_accessibility",
            "label": "Wheelchair Accessibility",
            "description": "Wheelchair users are assigned to accessible tables",
            "passed": len(accessibility_violations) == 0,
            "detail": (
                f"All {len(wheelchair_guests)} wheelchair guest(s) on accessible tables"
                if not accessibility_violations
                else f"{len(accessibility_violations)} accessibility violation(s)"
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

    return {
        "all_passed": all(c["passed"] for c in checks),
        "allocated_count": allocated_count,
        "unallocated_guest_ids": unallocated_ids,
        "total_violations": total_violations,
        "checks": checks,
    }
