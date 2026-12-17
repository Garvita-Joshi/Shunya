"""Shaadi Seating Solver — Constraint Optimisation Engine for Indian Weddings."""

from .cpsat_solver import solve_cpsat
from .greedy_solver import solve_greedy
from .models import (
    DiagnosticIssue,
    Guest,
    ScoreBreakdown,
    SeatingProblem,
    SeatingSolution,
    SolverWeights,
    Table,
)
from .reallocation import (
    PHASE2_DEFAULT_WEIGHTS,
    ReallocationEvent,
    ReallocationResult,
    ReallocationService,
    SeatingSession,
    serialize_phase2_solution,
)
from .validator import (
    evaluate_solution,
    validate_and_diagnose,
    validate_hard_constraints,
)

__all__ = [
    "DiagnosticIssue",
    "Guest",
    "PHASE2_DEFAULT_WEIGHTS",
    "ReallocationEvent",
    "ReallocationResult",
    "ReallocationService",
    "ScoreBreakdown",
    "SeatingProblem",
    "SeatingSession",
    "SeatingSolution",
    "SolverWeights",
    "Table",
    "evaluate_solution",
    "serialize_phase2_solution",
    "solve_cpsat",
    "solve_greedy",
    "validate_and_diagnose",
    "validate_hard_constraints",
]
