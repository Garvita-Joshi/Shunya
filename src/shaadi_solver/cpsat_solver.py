"""Google OR-Tools CP-SAT constraint optimisation solver for Shaadi Seating Solver."""

from __future__ import annotations

import time
from ortools.sat.python import cp_model

from .models import DiagnosticIssue, SeatingProblem, SeatingSolution
from .validator import evaluate_solution, validate_and_diagnose


def solve_cpsat(
    problem: SeatingProblem,
    time_limit_seconds: float = 10.0,
    num_workers: int = 4,
) -> SeatingSolution:
    """Solve the wedding seating problem using Google OR-Tools CP-SAT.

    Enforces all hard constraints (unique allocation, capacity, accessibility,
    conflicts, table availability, locked seating) and minimises the weighted
    soft-constraint objective (family splits, elderly heater comfort, guest
    movement, and optional VIP stage distance).
    """
    start = time.perf_counter()

    # Fast pre-solve diagnostics for obvious infeasibilities
    issues = validate_and_diagnose(problem)
    if issues:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return SeatingSolution(
            solver_name="CP-SAT",
            status="INFEASIBLE",
            feasible=False,
            assignments={},
            solve_time_ms=elapsed_ms,
            diagnostics=issues,
        )

    avail_tables = problem.available_tables()
    if not problem.guests:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        _, breakdown = evaluate_solution(problem, {})
        return SeatingSolution(
            solver_name="CP-SAT",
            status="OPTIMAL",
            feasible=True,
            assignments={},
            solve_time_ms=elapsed_ms,
            breakdown=breakdown,
        )

    model = cp_model.CpModel()

    # Decision variables: x[(guest_id, table_id)] in {0, 1}
    # Creating variables only for available & wheelchair-compatible tables directly encodes H3 & H5.
    x: dict[tuple[int, int], cp_model.IntVar] = {}
    eligible_tables_for_guest: dict[int, list[int]] = {}
    eligible_guests_for_table: dict[int, list[int]] = {t.id: [] for t in avail_tables}

    for g in problem.guests:
        eligible_tids: list[int] = []
        for t in avail_tables:
            if g.wheelchair and not t.accessible:
                continue
            var = model.NewBoolVar(f"x_g{g.id}_t{t.id}")
            x[(g.id, t.id)] = var
            eligible_tids.append(t.id)
            eligible_guests_for_table[t.id].append(g.id)
        eligible_tables_for_guest[g.id] = eligible_tids

    # H1: Every guest gets assigned to exactly one eligible table
    for g in problem.guests:
        tids = eligible_tables_for_guest[g.id]
        model.AddExactlyOne(x[(g.id, tid)] for tid in tids)

    # H2: Table capacity cannot be exceeded
    for t in avail_tables:
        gids = eligible_guests_for_table[t.id]
        if gids:
            model.Add(sum(x[(gid, t.id)] for gid in gids) <= t.capacity)

    # H4: Conflicting guests cannot share the same table
    for a, b in problem.symmetric_conflicts():
        for t in avail_tables:
            if (a, t.id) in x and (b, t.id) in x:
                model.Add(x[(a, t.id)] + x[(b, t.id)] <= 1)

    # H6: Locked guests stay at their previous_table
    for g in problem.guests:
        if g.locked and g.previous_table is not None:
            model.Add(x[(g.id, g.previous_table)] == 1)

    # Soft constraint objective terms (to minimise)
    weights = problem.weights
    objective_terms: list[cp_model.LinearExpr] = []

    # S1: Family grouping — minimise extra tables a family is split across
    if weights.family_split > 0:
        for fam_id, member_ids in problem.families().items():
            fam_table_vars: list[cp_model.IntVar] = []
            for t in avail_tables:
                members_at_t = [gid for gid in member_ids if (gid, t.id) in x]
                if not members_at_t:
                    continue
                y = model.NewBoolVar(f"y_{fam_id}_t{t.id}")
                for gid in members_at_t:
                    model.Add(x[(gid, t.id)] <= y)
                fam_table_vars.append(y)
            if fam_table_vars:
                # sum(y) >= 1 always holds because every family member must sit somewhere.
                # (sum(y) - 1) equals the exact number of extra tables this family is split across.
                objective_terms.append(weights.family_split * (sum(fam_table_vars) - 1))

    # S2: Elderly comfort — penalise elderly guests seated away from heaters
    if weights.elderly_no_heater > 0:
        for g in problem.guests:
            if not g.elderly:
                continue
            for t in avail_tables:
                if not t.near_heater and (g.id, t.id) in x:
                    objective_terms.append(weights.elderly_no_heater * x[(g.id, t.id)])

    # S3: Minimum movement — penalise relocating previously seated guests
    if weights.guest_movement > 0:
        for g in problem.guests:
            if g.previous_table is None:
                continue
            if (g.id, g.previous_table) in x:
                objective_terms.append(
                    weights.guest_movement * (1 - x[(g.id, g.previous_table)])
                )
            else:
                # Previous table is unavailable or inaccessible -> guest must move
                objective_terms.append(weights.guest_movement)

    # S4: Optional VIP proximity to stage
    if weights.vip_distance > 0:
        for g in problem.guests:
            if not g.vip:
                continue
            for t in avail_tables:
                if (g.id, t.id) in x and t.distance_from_stage > 0:
                    objective_terms.append(
                        (weights.vip_distance * t.distance_from_stage)
                        * x[(g.id, t.id)]
                    )

    if objective_terms:
        model.Minimize(sum(objective_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = num_workers

    status_code = solver.Solve(model)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    status_name = solver.StatusName(status_code)

    if status_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        if status_code == cp_model.INFEASIBLE:
            diag = DiagnosticIssue(
                code="SOLVER_INFEASIBLE",
                message=(
                    "CP-SAT proved that no valid seating arrangement satisfies all hard "
                    "constraints simultaneously (capacity, accessibility, conflicts, and locks)."
                ),
                suggestion=(
                    "Increase table capacity, add an accessible table, or relax conflicting constraints."
                ),
            )
        elif status_code == cp_model.UNKNOWN:
            diag = DiagnosticIssue(
                code="SOLVER_TIMEOUT",
                message=(
                    f"CP-SAT reached the {time_limit_seconds:.1f}s time limit without finding a "
                    f"solution or proving infeasibility (status: UNKNOWN)."
                ),
                suggestion="Increase the solver time limit or simplify the constraint set.",
            )
        else:
            diag = DiagnosticIssue(
                code="SOLVER_ERROR",
                message=f"CP-SAT terminated with non-solution status: {status_name}.",
                suggestion="Check the input model for invalid parameters.",
            )
        return SeatingSolution(
            solver_name="CP-SAT",
            status=status_name,
            feasible=False,
            assignments={},
            solve_time_ms=elapsed_ms,
            diagnostics=[diag],
        )

    assignments: dict[int, int] = {}
    for g in problem.guests:
        for tid in eligible_tables_for_guest[g.id]:
            if solver.Value(x[(g.id, tid)]) == 1:
                assignments[g.id] = tid
                break

    violations, breakdown = evaluate_solution(problem, assignments)
    return SeatingSolution(
        solver_name="CP-SAT",
        status=status_name,
        feasible=len(violations) == 0,
        assignments=assignments,
        solve_time_ms=elapsed_ms,
        breakdown=breakdown,
        hard_violations=violations,
    )
