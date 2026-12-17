"""Google OR-Tools CP-SAT constraint optimisation solver for Shaadi Seating Solver."""

from __future__ import annotations

import time
from ortools.sat.python import cp_model

from .models import DiagnosticIssue, SeatingProblem, SeatingSolution
from .validator import evaluate_solution, validate_and_diagnose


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


def solve_cpsat(
    problem: SeatingProblem,
    time_limit_seconds: float = 10.0,
    num_workers: int = 4,
    mode: str = "weighted",
) -> SeatingSolution:
    """Solve the wedding seating problem using Google OR-Tools CP-SAT.

    Supports two optimisation modes:
    - "weighted": Single-stage weighted linear objective combining family splits,
      elderly comfort, guest movement, and optional VIP stage distance.
    - "lexicographic": Two-stage minimum-disruption optimisation. Stage 1 minimises
      existing guest movement strictly; Stage 2 optimises family/elderly preferences
      subject to movement <= Stage 1 optimum. Only claims proven_minimum_movement
      when Stage 1 returns OPTIMAL.
    """
    start = time.perf_counter()
    if mode not in ("weighted", "lexicographic"):
        raise ValueError(f"Unsupported optimisation mode: {mode}")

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
            optimisation_mode=mode,
        )

    active_guests = problem.active_guests()
    avail_tables = problem.available_tables()

    if not active_guests:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        _, breakdown = evaluate_solution(problem, {})
        return SeatingSolution(
            solver_name="CP-SAT",
            status="OPTIMAL",
            feasible=True,
            assignments={},
            solve_time_ms=elapsed_ms,
            breakdown=breakdown,
            objective_value=0.0,
            objective_bound=0.0,
            optimality_gap=0.0,
            optimisation_mode=mode,
            movement_stage_status="OPTIMAL" if mode == "lexicographic" else None,
            proven_minimum_movement=True,
        )

    model = cp_model.CpModel()

    # Decision variables: x[(guest_id, table_id)] in {0, 1} for active guests & eligible tables.
    # Skipping cancelled guests, unavailable tables, inaccessible tables, and cold/draughty tables
    # for grandparents directly encodes H3, H5, H7, and H_GP.
    guest_map = problem.guest_map()
    x: dict[tuple[int, int], cp_model.IntVar] = {}
    eligible_tables_for_guest: dict[int, list[int]] = {}
    eligible_guests_for_table: dict[int, list[int]] = {t.id: [] for t in avail_tables}

    for g in active_guests:
        eligible_tids: list[int] = []
        for t in avail_tables:
            if g.wheelchair and (
                not t.accessible
                or (t.wheelchair_spots is not None and t.wheelchair_spots <= 0)
            ):
                continue
            if g.grandparent and (not t.near_heater or not t.draught_free):
                continue
            var = model.NewBoolVar(f"x_g{g.id}_t{t.id}")
            x[(g.id, t.id)] = var
            eligible_tids.append(t.id)
            eligible_guests_for_table[t.id].append(g.id)
        eligible_tables_for_guest[g.id] = eligible_tids

    # H1: Every active guest gets assigned to exactly one eligible table
    for g in active_guests:
        tids = eligible_tables_for_guest[g.id]
        model.AddExactlyOne(x[(g.id, tid)] for tid in tids)

    # H2: Table physical space capacity cannot be exceeded (supports wheelchair extra clearance)
    # H3b: Table physical wheelchair bay limits cannot be exceeded
    for t in avail_tables:
        gids = eligible_guests_for_table[t.id]
        if gids:
            model.Add(
                sum(max(1, guest_map[gid].space_required) * x[(gid, t.id)] for gid in gids)
                <= t.capacity
            )
            if t.wheelchair_spots is not None:
                wc_gids = [gid for gid in gids if guest_map[gid].wheelchair]
                if wc_gids:
                    model.Add(sum(x[(gid, t.id)] for gid in wc_gids) <= t.wheelchair_spots)

    # H4: Conflicting active guests cannot share the same table
    for a, b in problem.symmetric_conflicts():
        for t in avail_tables:
            if (a, t.id) in x and (b, t.id) in x:
                model.Add(x[(a, t.id)] + x[(b, t.id)] <= 1)

    # H6: Locked active guests retain their previous_table
    for g in active_guests:
        if g.locked and g.previous_table is not None:
            model.Add(x[(g.id, g.previous_table)] == 1)

    # Build soft-constraint expressions
    weights = problem.weights
    preference_terms: list[cp_model.LinearExpr] = []
    movement_count_terms: list[cp_model.LinearExpr] = []
    y_vars: list[cp_model.IntVar] = []

    # S1: Family grouping — extra tables beyond 1 per active family of size >= 2
    if weights.family_split > 0:
        for fam_id, member_ids in problem.families().items():
            fam_table_vars: list[cp_model.IntVar] = []
            for t in avail_tables:
                members_at_t = [gid for gid in member_ids if (gid, t.id) in x]
                if not members_at_t:
                    continue
                y = model.NewBoolVar(f"y_{fam_id}_t{t.id}")
                y_vars.append(y)
                for gid in members_at_t:
                    model.Add(x[(gid, t.id)] <= y)
                fam_table_vars.append(y)
            if fam_table_vars:
                # Explicit non-negative split count variable so CP-SAT's domain lower bound is >= 0
                # (avoids negative trivial bounds on large 400-guest instances).
                split_var = model.NewIntVar(
                    0, max(0, len(fam_table_vars) - 1), f"split_{fam_id}"
                )
                model.Add(split_var >= sum(fam_table_vars) - 1)
                preference_terms.append(weights.family_split * split_var)

    # S2: Elderly comfort — penalise elderly guests seated away from heaters
    if weights.elderly_no_heater > 0:
        for g in active_guests:
            if not g.elderly:
                continue
            for t in avail_tables:
                if not t.near_heater and (g.id, t.id) in x:
                    preference_terms.append(weights.elderly_no_heater * x[(g.id, t.id)])

    # S3: Minimum movement — count previously seated active guests assigned to a different table ID
    #     New guests (previous_table is None) and cancelled guests are never counted.
    for g in active_guests:
        if g.previous_table is None:
            continue
        if (g.id, g.previous_table) in x:
            movement_count_terms.append(1 - x[(g.id, g.previous_table)])
        else:
            # Previous table is unavailable or no longer eligible -> relocation is mandatory
            movement_count_terms.append(1)

    # S4: Optional VIP proximity to stage
    if weights.vip_distance > 0:
        for g in active_guests:
            if not g.vip:
                continue
            for t in avail_tables:
                if (g.id, t.id) in x and t.distance_from_stage > 0:
                    preference_terms.append(
                        (weights.vip_distance * t.distance_from_stage)
                        * x[(g.id, t.id)]
                    )

    # S5: Individual warm-table preferences (for any guest with prefers_warm=True)
    if weights.warm_preference > 0:
        for g in active_guests:
            if not g.prefers_warm:
                continue
            for t in avail_tables:
                if not t.near_heater and (g.id, t.id) in x:
                    preference_terms.append(weights.warm_preference * x[(g.id, t.id)])

    has_previous_seating = len(movement_count_terms) > 0
    movement_expr = sum(movement_count_terms) if has_previous_seating else 0
    preference_expr = sum(preference_terms) if preference_terms else 0

    def extract_assignments(solved: cp_model.CpSolver) -> dict[int, int]:
        out: dict[int, int] = {}
        for g in active_guests:
            for tid in eligible_tables_for_guest[g.id]:
                if solved.Value(x[(g.id, tid)]) == 1:
                    out[g.id] = tid
                    break
        return out

    # -----------------------------------------------------------------------
    # Mode A: Lexicographic (Two-Stage Minimum-Disruption Optimisation)
    # -----------------------------------------------------------------------
    if mode == "lexicographic" and has_previous_seating:
        stage1_limit = max(0.5, time_limit_seconds * 0.5)
        model.Minimize(movement_expr)

        solver1 = cp_model.CpSolver()
        solver1.parameters.max_time_in_seconds = stage1_limit
        solver1.parameters.num_search_workers = num_workers

        s1_code = solver1.Solve(model)
        s1_status = solver1.StatusName(s1_code)

        if s1_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return SeatingSolution(
                solver_name="CP-SAT",
                status=s1_status,
                feasible=False,
                assignments={},
                solve_time_ms=elapsed_ms,
                diagnostics=[_non_solution_diagnostic(s1_code, s1_status, stage1_limit)],
                optimisation_mode="lexicographic",
                movement_stage_status=s1_status,
                proven_minimum_movement=False,
            )

        min_moved = int(round(solver1.ObjectiveValue()))
        s1_bound = float(solver1.BestObjectiveBound())
        stage1_assignments = extract_assignments(solver1)
        proven_min_move = s1_code == cp_model.OPTIMAL

        # Warm-start Stage 2 with Stage 1 solution hints
        for var in x.values():
            model.AddHint(var, solver1.Value(var))
        for var in y_vars:
            model.AddHint(var, solver1.Value(var))

        # Pin movement to Stage 1 achieved value and optimise secondary preferences
        model.Add(movement_expr <= min_moved)

        elapsed_s1 = time.perf_counter() - start
        remaining_limit = max(0.5, time_limit_seconds - elapsed_s1)

        if preference_terms:
            model.Minimize(preference_expr)
            solver2 = cp_model.CpSolver()
            solver2.parameters.max_time_in_seconds = remaining_limit
            solver2.parameters.num_search_workers = num_workers

            s2_code = solver2.Solve(model)
            s2_status = solver2.StatusName(s2_code)

            if s2_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                assignments = extract_assignments(solver2)
                pref_val = float(solver2.ObjectiveValue())
                pref_bound = float(solver2.BestObjectiveBound())
                # Overall status is OPTIMAL only if BOTH stages proved OPTIMAL
                final_status = (
                    "OPTIMAL"
                    if (s1_code == cp_model.OPTIMAL and s2_code == cp_model.OPTIMAL)
                    else "FEASIBLE"
                )
            else:
                # Fall back to guaranteed valid Stage 1 solution
                assignments = stage1_assignments
                _, tmp_breakdown = evaluate_solution(problem, assignments)
                pref_val = float(
                    tmp_breakdown.family_split_penalty
                    + tmp_breakdown.elderly_penalty
                    + tmp_breakdown.vip_penalty
                    + tmp_breakdown.warm_pref_penalty
                )
                pref_bound = 0.0
                final_status = "FEASIBLE"
        else:
            assignments = stage1_assignments
            pref_val = 0.0
            pref_bound = 0.0
            final_status = s1_status

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        violations, breakdown = evaluate_solution(problem, assignments)
        obj_val = float(breakdown.total_penalty)
        obj_bound = pref_bound + weights.guest_movement * s1_bound
        if obj_bound > obj_val:
            obj_bound = obj_val

        return SeatingSolution(
            solver_name="CP-SAT",
            status=final_status,
            feasible=len(violations) == 0,
            assignments=assignments,
            solve_time_ms=elapsed_ms,
            breakdown=breakdown,
            hard_violations=violations,
            objective_value=obj_val,
            objective_bound=round(obj_bound, 4),
            optimality_gap=_compute_optimality_gap(obj_val, obj_bound),
            optimisation_mode="lexicographic",
            movement_stage_status=s1_status,
            proven_minimum_movement=proven_min_move,
        )

    # -----------------------------------------------------------------------
    # Mode B: Weighted Single-Stage Optimisation (default & Phase 1)
    # -----------------------------------------------------------------------
    weighted_terms: list[cp_model.LinearExpr] = list(preference_terms)
    if weights.guest_movement > 0 and has_previous_seating:
        weighted_terms.append(weights.guest_movement * movement_expr)

    if weighted_terms:
        model.Minimize(sum(weighted_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = num_workers

    status_code = solver.Solve(model)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    status_name = solver.StatusName(status_code)

    if status_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return SeatingSolution(
            solver_name="CP-SAT",
            status=status_name,
            feasible=False,
            assignments={},
            solve_time_ms=elapsed_ms,
            diagnostics=[_non_solution_diagnostic(status_code, status_name, time_limit_seconds)],
            optimisation_mode=mode,
            movement_stage_status=status_name if mode == "lexicographic" else None,
            proven_minimum_movement=False,
        )

    assignments = extract_assignments(solver)
    violations, breakdown = evaluate_solution(problem, assignments)
    obj_val = float(breakdown.total_penalty)
    obj_bound = float(solver.BestObjectiveBound()) if weighted_terms else 0.0
    if status_code == cp_model.OPTIMAL:
        obj_bound = obj_val

    return SeatingSolution(
        solver_name="CP-SAT",
        status=status_name,
        feasible=len(violations) == 0,
        assignments=assignments,
        solve_time_ms=elapsed_ms,
        breakdown=breakdown,
        hard_violations=violations,
        objective_value=obj_val,
        objective_bound=round(obj_bound, 4),
        optimality_gap=_compute_optimality_gap(obj_val, obj_bound),
        optimisation_mode=mode,
        movement_stage_status="OPTIMAL" if (mode == "lexicographic" and not has_previous_seating) else None,
        proven_minimum_movement=(
            (status_code == cp_model.OPTIMAL and breakdown.guests_moved == 0)
            or (mode == "lexicographic" and not has_previous_seating)
        ),
    )
