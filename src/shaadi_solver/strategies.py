"""Strategy Pattern abstraction over Shunya's seating optimisation solvers.

Allows FastAPI endpoints and reallocation services to invoke Greedy, CP-SAT, or
paired comparisons through a uniform interface without duplicating per-event-type logic.
"""

from __future__ import annotations

from typing import Any, Protocol

from .cpsat_solver import solve_cpsat
from .greedy_solver import solve_greedy
from .models import SeatingProblem, SeatingSolution
from .validator import validate_hard_constraints


class SolverStrategy(Protocol):
    """Uniform interface implemented by every seating solver strategy."""

    name: str

    def solve(
        self,
        problem: SeatingProblem,
        *,
        time_limit_seconds: float = 10.0,
        mode: str = "weighted",
        forced_assignments: dict[int, int] | None = None,
        allocation_mode: str | None = None,
    ) -> SeatingSolution: ...


class GreedyStrategy:
    """Fast sequential most-constrained-first baseline strategy."""

    name = "greedy"

    def solve(
        self,
        problem: SeatingProblem,
        *,
        time_limit_seconds: float = 10.0,
        mode: str = "weighted",
        forced_assignments: dict[int, int] | None = None,
        allocation_mode: str | None = None,
    ) -> SeatingSolution:
        del time_limit_seconds, mode, forced_assignments
        return solve_greedy(problem, allocation_mode=allocation_mode)


class CpsatStrategy:
    """Exact Google OR-Tools CP-SAT constraint optimisation strategy."""

    name = "cpsat"

    def solve(
        self,
        problem: SeatingProblem,
        *,
        time_limit_seconds: float = 10.0,
        mode: str = "weighted",
        forced_assignments: dict[int, int] | None = None,
        allocation_mode: str | None = None,
    ) -> SeatingSolution:
        return solve_cpsat(
            problem,
            time_limit_seconds=time_limit_seconds,
            mode=mode,
            forced_assignments=forced_assignments,
            allocation_mode=allocation_mode,
        )


SOLVER_STRATEGIES: dict[str, SolverStrategy] = {
    "greedy": GreedyStrategy(),
    "cpsat": CpsatStrategy(),
}


def serialize_generalised_solution(
    problem: SeatingProblem, solution: SeatingSolution
) -> dict[str, Any]:
    """Attach full independent constraint validation & metrics to a solver output."""
    allow_partial = (
        (solution.allocation_mode == "best_possible")
        if solution.allocation_mode
        else None
    )
    validation = validate_hard_constraints(
        problem,
        solution.assignments,
        include_phase2=True,
        allow_partial=allow_partial,
        heater_assignments=solution.heater_assignments,
    )
    payload = solution.to_dict()
    payload["validation"] = validation
    payload["allocated_count"] = validation["allocated_count"]
    payload["unallocated_guest_ids"] = validation["unallocated_guest_ids"]
    payload["hard_violation_count"] = validation["total_violations"]
    payload["complete_allocation"] = validation.get("complete_allocation", len(validation["unallocated_guest_ids"]) == 0)
    payload["proves_infeasibility"] = (
        solution.solver_name == "CP-SAT" and solution.status == "INFEASIBLE"
    )
    return payload


def run_optimisation(
    problem: SeatingProblem,
    *,
    strategy: str = "compare",
    time_limit_seconds: float = 8.0,
    mode: str | None = None,
    allocation_mode: str | None = None,
) -> dict[str, Any]:
    """Execute one or both solver strategies cleanly through a single unified pipeline."""
    resolved_mode = mode or problem.event_config.optimisation_mode or "weighted"
    resolved_alloc_mode = allocation_mode or problem.event_config.allocation_mode or "best_possible"
    if strategy == "compare":
        greedy_sol = SOLVER_STRATEGIES["greedy"].solve(
            problem, mode=resolved_mode, allocation_mode=resolved_alloc_mode
        )
        cpsat_sol = SOLVER_STRATEGIES["cpsat"].solve(
            problem,
            time_limit_seconds=time_limit_seconds,
            mode=resolved_mode,
            allocation_mode=resolved_alloc_mode,
        )
        return {
            "mode": resolved_mode,
            "allocation_mode": resolved_alloc_mode,
            "greedy": serialize_generalised_solution(problem, greedy_sol),
            "cpsat": serialize_generalised_solution(problem, cpsat_sol),
        }

    strat = SOLVER_STRATEGIES.get(strategy)
    if strat is None:
        raise ValueError(
            f"Unknown solver strategy '{strategy}'. Expected 'greedy', 'cpsat', or 'compare'."
        )
    sol = strat.solve(
        problem,
        time_limit_seconds=time_limit_seconds,
        mode=resolved_mode,
        allocation_mode=resolved_alloc_mode,
    )
    return {
        "mode": resolved_mode,
        "allocation_mode": resolved_alloc_mode,
        strategy: serialize_generalised_solution(problem, sol),
    }
