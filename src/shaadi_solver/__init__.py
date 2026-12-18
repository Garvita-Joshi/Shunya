"""Shaadi Seating Solver — Constraint Optimisation Engine for Indian Weddings."""

from .chatbot_interpreter import (
    interpret_chatbot_command,
    parse_command_deterministic,
)
from .constraints import (
    CONSTRAINT_CATALOG,
    EVENT_TYPE_LABELS,
    EVENT_TYPE_PROFILES,
    EVENT_TYPES,
    ConstraintConfig,
    ConstraintRuleSchema,
    EventConfig,
    constraint_catalog_dicts,
)
from .cpsat_solver import solve_cpsat
from .explainer import (
    build_relationship_graph_payload,
    explain_alternative_table,
    explain_guest_seat,
    explain_relocated_guest,
)
from .greedy_solver import solve_greedy
from .models import (
    DIPLOMACY_RULE_METADATA,
    DIPLOMACY_RULE_TYPES,
    DiagnosticIssue,
    DiplomacyRule,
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
    SessionVersionConflictError,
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
from .strategies import (
    SOLVER_STRATEGIES,
    CpsatStrategy,
    GreedyStrategy,
    SolverStrategy,
    run_optimisation,
    serialize_generalised_solution,
)
from .validator import (
    evaluate_solution,
    validate_and_diagnose,
    validate_hard_constraints,
)

__all__ = [
    "CONSTRAINT_CATALOG",
    "ConstraintConfig",
    "ConstraintRuleSchema",
    "CpsatStrategy",
    "DEFAULT_RELATIONSHIP_WEIGHTS",
    "DIPLOMACY_RULE_METADATA",
    "DIPLOMACY_RULE_TYPES",
    "DiagnosticIssue",
    "DiplomacyRule",
    "EVENT_TYPES",
    "EVENT_TYPE_LABELS",
    "EVENT_TYPE_PROFILES",
    "EventConfig",
    "GreedyStrategy",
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
    "SOLVER_STRATEGIES",
    "ScoreBreakdown",
    "SeatingProblem",
    "SeatingSession",
    "SeatingSolution",
    "SessionVersionConflictError",
    "SolverStrategy",
    "SolverWeights",
    "Table",
    "build_relationship_graph_payload",
    "build_sparse_relationship_graph",
    "constraint_catalog_dicts",
    "evaluate_solution",
    "explain_alternative_table",
    "explain_guest_seat",
    "explain_relocated_guest",
    "interpret_chatbot_command",
    "parse_command_deterministic",
    "run_optimisation",
    "serialize_generalised_solution",
    "serialize_phase2_solution",
    "solve_cpsat",
    "solve_greedy",
    "validate_and_diagnose",
    "validate_hard_constraints",
]
