"""Shaadi Seating Solver — Constraint Optimisation Engine for Indian Weddings."""

from .cpsat_solver import solve_cpsat
from .explainer import (
    build_relationship_graph_payload,
    explain_alternative_table,
    explain_guest_seat,
    explain_relocated_guest,
)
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
from .relationships import (
    DEFAULT_RELATIONSHIP_WEIGHTS,
    RELATIONSHIP_LABELS,
    RELATIONSHIP_TYPES,
    RelationshipEdge,
    RelationshipGroup,
    ResolvedRelationship,
    build_sparse_relationship_graph,
)
from .validator import (
    evaluate_solution,
    validate_and_diagnose,
    validate_hard_constraints,
)

__all__ = [
    "DEFAULT_RELATIONSHIP_WEIGHTS",
    "DiagnosticIssue",
    "Guest",
    "PHASE2_DEFAULT_WEIGHTS",
    "RELATIONSHIP_LABELS",
    "RELATIONSHIP_TYPES",
    "ReallocationEvent",
    "ReallocationResult",
    "ReallocationService",
    "RelationshipEdge",
    "RelationshipGroup",
    "ResolvedRelationship",
    "ScoreBreakdown",
    "SeatingProblem",
    "SeatingSession",
    "SeatingSolution",
    "SolverWeights",
    "Table",
    "build_relationship_graph_payload",
    "build_sparse_relationship_graph",
    "evaluate_solution",
    "explain_alternative_table",
    "explain_guest_seat",
    "explain_relocated_guest",
    "serialize_phase2_solution",
    "solve_cpsat",
    "solve_greedy",
    "validate_and_diagnose",
    "validate_hard_constraints",
]
