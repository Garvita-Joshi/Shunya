"""FastAPI backend exposing the Shaadi Seating Solver engine for the interactive UI."""

from __future__ import annotations

import asyncio
import copy
import json
import sys
import threading
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .core.config import get_allowed_origins, get_settings
from .core.database import check_database_health, get_db, get_session_factory
from .core.logging import CorrelationIdMiddleware, configure_structured_logging, get_correlation_id
from .core.rate_limit import (
    enforce_authenticated_solver_rate_limit,
    enforce_public_solver_rate_limit,
)
from .core.rbac import (
    AuthContext,
    assert_wedding_access,
    assert_wedding_planner_access,
    require_planner_context,
    require_runtime_operator,
    resolve_token_auth_context,
)
from .core.solver_limits import (
    enforce_authenticated_solver_limits,
    enforce_public_phase1_limits,
    solver_gate,
)
from .services.dynamodb_runtime import get_dynamodb_repository
from .services.job_queue import get_job_queue_backend
from .services.redis_runtime import (
    IdempotencyConflictError,
    JobRecord,
    RedisStrictModeError,
    VersionConflictError,
    idempotency_guard,
    job_manager,
    redis_backend,
    result_cache,
    ws_hub,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from shaadi_solver import (  # noqa: E402
    DEFAULT_RELATIONSHIP_WEIGHTS,
    DIPLOMACY_RULE_METADATA,
    DIPLOMACY_RULE_TYPES,
    EVENT_TYPES,
    EVENT_TYPE_LABELS,
    EVENT_TYPE_PROFILES,
    PHASE2_DEFAULT_WEIGHTS,
    RELATIONSHIP_LABELS,
    RELATIONSHIP_TYPES,
    ConstraintConfig,
    DiplomacyRule,
    EventConfig,
    Guest,
    ReallocationEvent,
    ReallocationService,
    SeatingProblem,
    SeatingSolution,
    SessionVersionConflictError,
    SolverWeights,
    Table,
    build_relationship_graph_payload,
    constraint_catalog_dicts,
    explain_alternative_table,
    explain_guest_seat,
    explain_relocated_guest,
    interpret_chatbot_command,
    run_optimisation,
    solve_cpsat,
    solve_greedy,
    validate_and_diagnose,
    validate_hard_constraints,
)
from shaadi_solver.generator import (  # noqa: E402
    create_unexpected_guests,
    generate_event_scenario,
    generate_social_relationships,
    generate_wedding_scenario,
)
from shaadi_solver.phase1_scenarios import (  # noqa: E402
    PHASE1_WEIGHTS,
    get_phase1_scenarios,
    normalize_phase1_problem,
)

DATA_DIR = ROOT_DIR / "data"

app = FastAPI(
    title="Shaadi Seating Solver API",
    description="Intelligent Explainable Constraint Optimisation Engine (OR-Tools CP-SAT + Greedy Baseline)",
    version="0.4.0",
)

class DynamicCORSMiddleware(CORSMiddleware):
    """Evaluate CORS_ALLOW_ORIGINS per request while keeping explicit allow-origin responses."""

    def is_allowed_origin(self, origin: str) -> bool:
        allowed = get_allowed_origins()
        if "*" in allowed:
            return True
        return origin.rstrip("/") in allowed


configure_structured_logging(json_logs=get_settings().log_json)

app.add_middleware(CorrelationIdMiddleware)
app.add_middleware(
    DynamicCORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RedisStrictModeError)
async def _redis_strict_mode_handler(_request: Request, exc: RedisStrictModeError) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": str(exc),
            "code": "REDIS_UNAVAILABLE",
            "correlation_id": get_correlation_id(),
        },
    )


class CompareRequest(BaseModel):
    problem: dict[str, Any]
    time_limit_seconds: float = Field(default=8.0, ge=0.5, le=120.0)


class UnexpectedGuestsRequest(BaseModel):
    problem: dict[str, Any]
    current_assignments: dict[str, int] = Field(default_factory=dict)
    count: int = Field(default=3, ge=1)
    time_limit_seconds: float = Field(default=8.0, ge=0.5, le=120.0)


def _load_presets() -> list[dict[str, Any]]:
    p1 = SeatingProblem.from_json_file(DATA_DIR / "level1_basic_10.json")
    p2 = SeatingProblem.from_json_file(DATA_DIR / "level2_constraints_20.json")
    p2_realloc = SeatingProblem.from_json_file(DATA_DIR / "level2_reallocation_18.json")
    p3 = generate_wedding_scenario(
        num_guests=50,
        num_tables=6,
        table_capacity=10,
        seed=42,
        name="Level 3 — Medium Shaadi (50 guests, 6 tables)",
    )
    p4 = generate_wedding_scenario(
        num_guests=400,
        num_tables=44,
        table_capacity=10,
        seed=2026,
        name="Level 4 — Grand Shaadi Scale (400 guests, 44 tables)",
    )

    return [
        {
            "id": "level1_basic_10",
            "badge": "Level 1",
            "title": "Basic Allocation (10 guests)",
            "description": "10 guests across 2 tables — verifies unique allocation and exact capacity.",
            "problem": p1.to_dict(),
        },
        {
            "id": "level2_constraints_20",
            "badge": "Level 2",
            "title": "Multi-Constraint (20 guests)",
            "description": "Families, wheelchair users, elderly near heaters, VIPs & conflicts. Highlights CP-SAT (0 splits) vs Greedy (5 splits).",
            "problem": p2.to_dict(),
        },
        {
            "id": "level2_reallocation_18",
            "badge": "Dynamic",
            "title": "Unexpected Arrivals (15 + 3 guests)",
            "description": "15 seated guests (1 locked elder) + 3 unexpected arrivals with minimum guest movement.",
            "problem": p2_realloc.to_dict(),
        },
        {
            "id": "level3_medium_50",
            "badge": "Level 3",
            "title": "Medium Shaadi (50 guests)",
            "description": "50 guests across 6 tables of 10 — great for testing live arrivals, locks, and offline tables.",
            "problem": p3.to_dict(),
        },
        {
            "id": "level4_scale_400",
            "badge": "Level 4",
            "title": "Grand Shaadi (400 guests)",
            "description": "Full hackathon scale: 400 guests across 44 tables (40 free buffer seats) with real CP-SAT optimisation.",
            "problem": p4.to_dict(),
        },
    ]


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/health/live")
def health_live() -> dict[str, str]:
    return {"status": "alive", "correlation_id": get_correlation_id()}


@app.get("/api/health/ready")
def health_ready() -> JSONResponse:
    settings = get_settings()
    db_status = check_database_health()
    redis_status = redis_backend.health_check()
    components: dict[str, Any] = {
        "database": db_status,
        "redis": redis_status,
    }
    ready = bool(db_status.get("ok", db_status.get("status") == "ok"))
    if settings.redis_strict_mode and not bool(redis_status.get("ok", redis_status.get("status") == "ok")):
        ready = False
    if settings.runtime_backend == "dynamodb":
        ddb_repo = get_dynamodb_repository()
        ddb_status = ddb_repo.health_check() if ddb_repo is not None else {"status": "error", "error": "DynamoDB repository not configured"}
        components["dynamodb"] = ddb_status
        if not bool(ddb_status.get("ok", ddb_status.get("status") == "ok")):
            ready = False
    payload = {
        "status": "ready" if ready else "degraded",
        "runtime_backend": settings.runtime_backend,
        "queue_backend": settings.queue_backend,
        "correlation_id": get_correlation_id(),
        "components": components,
    }
    return JSONResponse(status_code=200 if ready else 503, content=payload)


@app.get("/api/presets")
def get_presets() -> dict[str, Any]:
    return {"presets": _load_presets()}


@app.post("/api/compare")
def compare_solvers(
    req: CompareRequest,
    request: Request,
    ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    enforce_authenticated_solver_rate_limit(request, user_id=ctx.user.id)
    try:
        problem = SeatingProblem.from_dict(req.problem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc

    effective_time = enforce_authenticated_solver_limits(problem, req.time_limit_seconds)
    norm_problem = problem.to_dict()
    cache_key = result_cache.build_key(
        "compare",
        norm_problem,
        {
            "time_limit_seconds": effective_time,
            "tenant_org_id": ctx.organisation_id,
            "tenant_user_id": ctx.user.id,
        },
    )
    cached = result_cache.get(cache_key)
    if cached is not None:
        return {**cached, "cache": {"hit": True, "key": cache_key, "backend_mode": redis_backend.mode}}

    with solver_gate.acquire(is_public=False):
        greedy_sol = solve_greedy(problem)
        cpsat_sol = solve_cpsat(problem, time_limit_seconds=effective_time)

    payload = {
        "problem": norm_problem,
        "greedy": greedy_sol.to_dict(),
        "cpsat": cpsat_sol.to_dict(),
    }
    result_cache.put(cache_key, payload)
    return {**payload, "cache": {"hit": False, "key": cache_key, "backend_mode": redis_backend.mode}}


@app.post("/api/unexpected")
def simulate_unexpected(
    req: UnexpectedGuestsRequest,
    request: Request,
    ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    enforce_authenticated_solver_rate_limit(request, user_id=ctx.user.id)
    try:
        problem = SeatingProblem.from_dict(copy.deepcopy(req.problem))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc

    # Freeze current seating as previous_table so movement penalty accurately counts relocations
    for g in problem.guests:
        assigned = req.current_assignments.get(str(g.id))
        if assigned is not None:
            g.previous_table = int(assigned)

    new_guests = create_unexpected_guests(problem.guests, count=req.count)
    problem.guests.extend(new_guests)
    effective_time = enforce_authenticated_solver_limits(problem, req.time_limit_seconds)

    with solver_gate.acquire(is_public=False):
        greedy_sol = solve_greedy(problem)
        cpsat_sol = solve_cpsat(problem, time_limit_seconds=effective_time)

    return {
        "problem": problem.to_dict(),
        "added_guest_ids": [g.id for g in new_guests],
        "greedy": greedy_sol.to_dict(),
        "cpsat": cpsat_sol.to_dict(),
    }


# ---------------------------------------------------------------------------
# Phase 1 Minimal Testing Endpoints (Independent Validation + Single/Compare)
# ---------------------------------------------------------------------------


def _serialize_phase1_result(
    problem: SeatingProblem, solution: SeatingSolution
) -> dict[str, Any]:
    """Attach independent hard-constraint validation metrics to any solver output."""
    validation = validate_hard_constraints(problem, solution.assignments)
    payload = solution.to_dict()
    payload["validation"] = validation
    payload["allocated_count"] = validation["allocated_count"]
    payload["unallocated_guest_ids"] = validation["unallocated_guest_ids"]
    payload["hard_violation_count"] = validation["total_violations"]
    # Only CP-SAT INFEASIBLE (or proven mathematical impossibility) proves infeasibility
    payload["proves_infeasibility"] = (
        solution.solver_name == "CP-SAT" and solution.status == "INFEASIBLE"
    )
    return payload


@app.get("/api/phase1/scenarios")
def get_phase1_test_scenarios() -> dict[str, Any]:
    return {
        "weights": {
            "family_split": PHASE1_WEIGHTS.family_split,
            "elderly_no_heater": PHASE1_WEIGHTS.elderly_no_heater,
        },
        "scenarios": get_phase1_scenarios(DATA_DIR),
    }


@app.post("/api/phase1/solve/greedy")
def phase1_solve_greedy(req: CompareRequest, request: Request) -> dict[str, Any]:
    enforce_public_solver_rate_limit(request)
    try:
        problem = normalize_phase1_problem(req.problem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc

    enforce_public_phase1_limits(problem, req.time_limit_seconds)
    with solver_gate.acquire(is_public=True):
        greedy_sol = solve_greedy(problem)
    return {
        "problem": problem.to_dict(),
        "result": _serialize_phase1_result(problem, greedy_sol),
    }


@app.post("/api/phase1/solve/cpsat")
def phase1_solve_cpsat(req: CompareRequest, request: Request) -> dict[str, Any]:
    enforce_public_solver_rate_limit(request)
    try:
        problem = normalize_phase1_problem(req.problem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc

    effective_time = enforce_public_phase1_limits(problem, req.time_limit_seconds)
    with solver_gate.acquire(is_public=True):
        cpsat_sol = solve_cpsat(problem, time_limit_seconds=effective_time)
    return {
        "problem": problem.to_dict(),
        "result": _serialize_phase1_result(problem, cpsat_sol),
    }


@app.post("/api/phase1/compare")
def phase1_compare(req: CompareRequest, request: Request) -> dict[str, Any]:
    enforce_public_solver_rate_limit(request)
    try:
        problem = normalize_phase1_problem(req.problem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc

    effective_time = enforce_public_phase1_limits(problem, req.time_limit_seconds)
    norm_problem = problem.to_dict()
    cache_key = result_cache.build_key("phase1_compare", norm_problem, {"time_limit_seconds": effective_time})
    cached = result_cache.get(cache_key)
    if cached is not None:
        return {**cached, "cache": {"hit": True, "key": cache_key, "backend_mode": redis_backend.mode}}

    with solver_gate.acquire(is_public=True):
        greedy_sol = solve_greedy(problem)
        cpsat_sol = solve_cpsat(problem, time_limit_seconds=effective_time)
    payload = {
        "problem": norm_problem,
        "greedy": _serialize_phase1_result(problem, greedy_sol),
        "cpsat": _serialize_phase1_result(problem, cpsat_sol),
    }
    result_cache.put(cache_key, payload)
    return {**payload, "cache": {"hit": False, "key": cache_key, "backend_mode": redis_backend.mode}}


# ---------------------------------------------------------------------------
# Phase 2 Dynamic Reallocation Endpoints (Session + Idempotent Events + Rollback)
# ---------------------------------------------------------------------------

reallocation_service = ReallocationService()
_SESSION_ACL_LOCK = threading.RLock()
_SESSION_ACL: dict[str, dict[str, Any]] = {}


def _bind_session_owner(session_id: str, ctx: AuthContext, wedding_id: Optional[int] = None) -> None:
    with _SESSION_ACL_LOCK:
        _SESSION_ACL[session_id] = {
            "owner_user_id": ctx.user.id,
            "organisation_id": ctx.organisation_id,
            "wedding_id": wedding_id,
        }


def _assert_session_access(db: Session, ctx: AuthContext, session_id: str) -> dict[str, Any]:
    if session_id not in reallocation_service._sessions:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
    with _SESSION_ACL_LOCK:
        acl = dict(_SESSION_ACL.get(session_id) or {})
    if ctx.role_code == "admin":
        return acl
    if not acl:
        raise HTTPException(status_code=403, detail="Access denied: session ownership could not be verified.")
    wedding_id = acl.get("wedding_id")
    if wedding_id is not None:
        assert_wedding_planner_access(db, ctx, int(wedding_id), allow_employee=True)
        return acl
    if acl.get("owner_user_id") == ctx.user.id:
        return acl
    if (
        ctx.role_code == "organisation"
        and acl.get("organisation_id") is not None
        and acl.get("organisation_id") == ctx.organisation_id
    ):
        return acl
    raise HTTPException(status_code=403, detail="Access denied: you do not own this seating session.")


def _assert_job_access(db: Session, ctx: AuthContext, job: JobRecord) -> None:
    if ctx.role_code == "admin":
        return
    if job.wedding_id is not None:
        assert_wedding_planner_access(db, ctx, int(job.wedding_id), allow_employee=True)
        return
    if job.session_id is not None:
        _assert_session_access(db, ctx, job.session_id)
        return
    if job.owner_user_id == ctx.user.id:
        return
    if (
        ctx.role_code == "organisation"
        and job.organisation_id is not None
        and job.organisation_id == ctx.organisation_id
    ):
        return
    raise HTTPException(status_code=403, detail="Access denied: you do not own this optimisation job.")


class Phase2InitRequest(BaseModel):
    scenario_id: Optional[str] = None
    problem: Optional[dict[str, Any]] = None
    initial_assignments: Optional[dict[str, int]] = None
    initial_heater_assignments: Optional[list[int]] = None
    wedding_id: Optional[int] = Field(default=None, ge=1)
    mode: str = Field(default="lexicographic", pattern="^(weighted|lexicographic)$")
    time_limit_seconds: float = Field(default=10.0, ge=0.5, le=120.0)


class Phase2EventRequest(BaseModel):
    event_id: Optional[str] = None
    event_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    mode: str = Field(default="lexicographic", pattern="^(weighted|lexicographic)$")
    time_limit_seconds: float = Field(default=10.0, ge=0.5, le=120.0)
    expected_version: Optional[int] = Field(default=None, ge=1)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class Phase2ResetRequest(BaseModel):
    mode: str = Field(default="lexicographic", pattern="^(weighted|lexicographic)$")
    time_limit_seconds: float = Field(default=10.0, ge=0.5, le=120.0)
    expected_version: Optional[int] = Field(default=None, ge=1)


class GenerateDatasetRequest(BaseModel):
    name: str = Field(default="", max_length=120)
    num_guests: int = Field(default=30, ge=2, le=2500)
    num_tables: int = Field(default=4, ge=1, le=300)
    table_capacity: int = Field(default=10, ge=2, le=100)
    seed: int = Field(default=42, ge=0, le=999999)
    include_relationships: bool = Field(default=False)


class ValidateDatasetRequest(BaseModel):
    problem: dict[str, Any]


def _summarize_problem(problem: SeatingProblem) -> dict[str, Any]:
    active = problem.active_guests()
    avail_tables = problem.available_tables()
    return {
        "name": problem.name or "Custom Dataset",
        "guest_count": len(problem.guests),
        "active_guest_count": len(active),
        "table_count": len(problem.tables),
        "available_table_count": len(avail_tables),
        "total_seats": sum(max(0, t.capacity) for t in avail_tables),
        "allocatable_seats": sum(problem.effective_table_capacity(t) for t in avail_tables),
        "reserved_seats": sum(
            t.reserved_seats for t in avail_tables if problem.constraints.reserved_seats
        ),
        "accessible_seats": sum(problem.effective_table_capacity(t) for t in avail_tables if t.accessible),
        "heater_seats": sum(problem.effective_table_capacity(t) for t in avail_tables if t.near_heater),
        "family_count": len(problem.families()),
        "social_group_count": len(problem.social_groups_map()),
        "mandatory_group_count": len(problem.mandatory_grouping_components()),
        "elderly_count": sum(1 for g in active if g.elderly),
        "grandparent_count": sum(1 for g in active if g.grandparent),
        "wheelchair_count": sum(1 for g in active if g.wheelchair),
        "vip_count": sum(1 for g in active if g.vip or g.vip_priority > 0),
        "conflict_pairs": len(problem.symmetric_conflicts()),
        "relationship_edges": len(problem.relationships),
        "relationship_groups": len(problem.relationship_groups),
        "diplomacy_rules_count": len(problem.active_diplomacy_rules()),
        "event_type": problem.event_config.event_type,
    }


@app.post("/api/datasets/generate")
def generate_custom_dataset(
    req: GenerateDatasetRequest,
    _ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    problem = generate_wedding_scenario(
        num_guests=req.num_guests,
        num_tables=req.num_tables,
        table_capacity=req.table_capacity,
        seed=req.seed,
        name=req.name.strip()
        or f"Generated Shaadi ({req.num_guests} guests, {req.num_tables}×{req.table_capacity})",
        include_relationships=req.include_relationships,
    )
    diagnostics = validate_and_diagnose(problem)
    return {
        "problem": problem.to_dict(),
        "summary": _summarize_problem(problem),
        "diagnostics": [
            {"code": d.code, "message": d.message, "suggestion": d.suggestion}
            for d in diagnostics
        ],
    }


@app.post("/api/datasets/validate")
def validate_custom_dataset(
    req: ValidateDatasetRequest,
    _ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    raw = req.problem
    if not isinstance(raw, dict):
        raise HTTPException(status_code=400, detail="Dataset must be a JSON object.")
    if not isinstance(raw.get("guests"), list) or len(raw["guests"]) == 0:
        raise HTTPException(
            status_code=400, detail="Dataset must contain a non-empty 'guests' array."
        )
    if not isinstance(raw.get("tables"), list) or len(raw["tables"]) == 0:
        raise HTTPException(
            status_code=400, detail="Dataset must contain a non-empty 'tables' array."
        )
    try:
        problem = SeatingProblem.from_dict(raw)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid dataset format: {exc}") from exc

    diagnostics = validate_and_diagnose(problem)
    return {
        "problem": problem.to_dict(),
        "summary": _summarize_problem(problem),
        "diagnostics": [
            {"code": d.code, "message": d.message, "suggestion": d.suggestion}
            for d in diagnostics
        ],
    }


def _load_phase2_scenarios() -> list[dict[str, Any]]:
    s20 = generate_wedding_scenario(
        num_guests=20,
        num_tables=3,
        table_capacity=8,
        seed=202,
        name="Live-Event — Small Wedding (20 guests, 3×8 tables)",
    )
    s50 = generate_wedding_scenario(
        num_guests=50,
        num_tables=6,
        table_capacity=10,
        seed=505,
        name="Live-Event — Medium Wedding (50 guests, 6×10 tables)",
    )
    s100 = generate_wedding_scenario(
        num_guests=100,
        num_tables=11,
        table_capacity=10,
        seed=1001,
        name="Live-Event — Large Wedding (100 guests, 11×10 tables)",
    )
    s400 = generate_wedding_scenario(
        num_guests=400,
        num_tables=44,
        table_capacity=10,
        seed=4004,
        name="Live-Event — Grand Wedding Scale (400 guests, 44×10 tables)",
    )
    return [
        {
            "id": "p2_small_20",
            "title": "Small Wedding — 20 guests, 3 tables (8 seats each)",
            "description": "Fast interactive testing of arrivals, locks, cancellations, and offline tables.",
            "guests": 20,
            "tables": 3,
            "seats": 24,
            "problem": s20.to_dict(),
        },
        {
            "id": "p2_medium_50",
            "title": "Medium Wedding — 50 guests, 6 tables (10 seats each)",
            "description": "10 free buffer seats for testing +1/+5 arrivals and table outages.",
            "guests": 50,
            "tables": 6,
            "seats": 60,
            "problem": s50.to_dict(),
        },
        {
            "id": "p2_large_100",
            "title": "Large Wedding — 100 guests, 11 tables (10 seats each)",
            "description": "100 guests across 11 tables to compare Greedy vs CP-SAT movement.",
            "guests": 100,
            "tables": 11,
            "seats": 110,
            "problem": s100.to_dict(),
        },
        {
            "id": "p2_grand_400",
            "title": "Grand Wedding — 400 guests, 44 tables (10 seats each)",
            "description": "Hackathon target scale: 400 guests, 440 seats (40 free buffer seats).",
            "guests": 400,
            "tables": 44,
            "seats": 440,
            "problem": s400.to_dict(),
        },
    ]


@app.get("/api/phase2/scenarios")
def get_phase2_scenarios() -> dict[str, Any]:
    return {
        "default_weights": {
            "family_split": PHASE2_DEFAULT_WEIGHTS.family_split,
            "elderly_no_heater": PHASE2_DEFAULT_WEIGHTS.elderly_no_heater,
            "guest_movement": PHASE2_DEFAULT_WEIGHTS.guest_movement,
        },
        "scenarios": _load_phase2_scenarios(),
    }


@app.post("/api/phase2/session/init")
def init_phase2_session(
    req: Phase2InitRequest,
    request: Request,
    ctx: AuthContext = Depends(require_planner_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_authenticated_solver_rate_limit(request, user_id=ctx.user.id)
    if req.wedding_id is not None:
        assert_wedding_planner_access(db, ctx, req.wedding_id, allow_employee=True)

    if req.problem is not None:
        problem = SeatingProblem.from_dict(req.problem)
    elif req.scenario_id is not None:
        scenarios = {s["id"]: s["problem"] for s in _load_phase2_scenarios()}
        if req.scenario_id not in scenarios:
            raise HTTPException(status_code=404, detail=f"Unknown scenario_id: {req.scenario_id}")
        problem = SeatingProblem.from_dict(scenarios[req.scenario_id])
    else:
        raise HTTPException(status_code=400, detail="Provide either scenario_id or problem payload.")

    parsed_init = (
        {int(k): int(v) for k, v in req.initial_assignments.items()}
        if req.initial_assignments is not None
        else None
    )

    effective_time = enforce_authenticated_solver_limits(problem, req.time_limit_seconds)
    try:
        with solver_gate.acquire(is_public=False):
            sess, payload = reallocation_service.create_session(
                problem=problem,
                mode=req.mode,
                time_limit_seconds=effective_time,
                initial_assignments=parsed_init,
                initial_heater_assignments=req.initial_heater_assignments,
            )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    _bind_session_owner(sess.session_id, ctx, wedding_id=req.wedding_id)
    if get_settings().runtime_backend == "dynamodb":
        ddb = get_dynamodb_repository()
        if ddb is not None:
            ddb.create_session(
                session_id=sess.session_id,
                problem_dict=sess.problem.to_dict(),
                assignments=payload.get("current_assignments") or {},
                owner_user_id=ctx.user.id,
                organisation_id=ctx.organisation_id,
                wedding_id=req.wedding_id,
            )
    return payload


@app.post("/api/phase2/session/{session_id}/event")
def apply_phase2_event(
    session_id: str,
    req: Phase2EventRequest,
    request: Request,
    response: Response,
    idempotency_key_header: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: AuthContext = Depends(require_planner_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_authenticated_solver_rate_limit(request, user_id=ctx.user.id)
    acl = _assert_session_access(db, ctx, session_id)
    sess_obj = reallocation_service._sessions.get(session_id)
    effective_time = (
        enforce_authenticated_solver_limits(sess_obj.problem, req.time_limit_seconds)
        if sess_obj is not None
        else min(req.time_limit_seconds, 30.0)
    )
    effective_idem_key = (idempotency_key_header or req.idempotency_key or "").strip() or None
    idem_scope = f"phase2_event:{session_id}"
    req_fingerprint = {
        "event_type": req.event_type,
        "payload": req.payload,
        "mode": req.mode,
        "time_limit_seconds": req.time_limit_seconds,
        "expected_version": req.expected_version,
    }

    try:
        replayed, payload_hash = idempotency_guard.acquire(idem_scope, effective_idem_key, req_fingerprint)
    except IdempotencyConflictError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    if replayed is not None:
        response.headers["X-Idempotency-Replayed"] = "true"
        return replayed

    event = (
        ReallocationEvent(
            event_id=req.event_id,
            event_type=req.event_type,
            payload=req.payload,
        )
        if req.event_id
        else ReallocationEvent(
            event_type=req.event_type,
            payload=req.payload,
        )
    )
    try:
        with solver_gate.acquire(is_public=False):
            result = reallocation_service.apply_event(
                session_id=session_id,
                event=event,
                mode=req.mode,
                time_limit_seconds=effective_time,
                expected_version=req.expected_version,
            )
    except SessionVersionConflictError as exc:
        idempotency_guard.release(idem_scope, effective_idem_key)
        raise HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "code": "VERSION_CONFLICT",
                "expected_version": exc.expected_version,
                "current_version": exc.current_version,
            },
        ) from exc
    except KeyError as exc:
        idempotency_guard.release(idem_scope, effective_idem_key)
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception:
        idempotency_guard.release(idem_scope, effective_idem_key)
        raise

    out = result.to_dict()
    if get_settings().runtime_backend == "dynamodb" and out.get("committed") and not out.get("idempotent_replay"):
        ddb = get_dynamodb_repository()
        if ddb is not None:
            expected_v = req.expected_version if req.expected_version is not None else max(int(out.get("version", 1)) - 1, 0)
            try:
                ddb.record_event_idempotent(
                    session_id=session_id,
                    event_id=str(event.event_id),
                    event_type=str(event.event_type),
                    version=int(out.get("version", 1)),
                    committed=True,
                    result_summary={
                        "message": out.get("message"),
                        "relocated_guest_ids": out.get("relocated_guest_ids") or [],
                        "added_guest_ids": out.get("added_guest_ids") or [],
                    },
                )
                ddb.update_session_cas(
                    session_id=session_id,
                    expected_version=expected_v,
                    problem_dict=out.get("problem") or {},
                    assignments=out.get("after_assignments") or {},
                )
            except VersionConflictError as exc:
                idempotency_guard.release(idem_scope, effective_idem_key)
                raise HTTPException(
                    status_code=409,
                    detail={
                        "message": str(exc),
                        "code": "VERSION_CONFLICT",
                        "expected_version": exc.expected_version,
                        "current_version": exc.current_version,
                    },
                ) from exc
    idempotency_guard.complete(idem_scope, effective_idem_key, payload_hash, out)

    if out.get("committed") and not out.get("idempotent_replay"):
        targets = [f"session:{session_id}", "global"]
        if acl.get("wedding_id") is not None:
            targets.append(f"wedding:{acl['wedding_id']}")
        ws_hub.broadcast(
            targets,
            {
                "type": "seating.updated",
                "channel": f"session:{session_id}",
                "session_id": session_id,
                "version": out.get("version"),
                "event_type": out.get("event_type"),
                "message": out.get("message"),
                "assignments": out.get("after_assignments"),
                "relocated_guest_ids": out.get("relocated_guest_ids"),
                "added_guest_ids": out.get("added_guest_ids"),
                "problem": out.get("problem"),
                "cpsat": out.get("cpsat"),
            },
        )
    return out


@app.post("/api/phase2/session/{session_id}/reset")
def reset_phase2_session(
    session_id: str,
    req: Phase2ResetRequest,
    request: Request,
    ctx: AuthContext = Depends(require_planner_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_authenticated_solver_rate_limit(request, user_id=ctx.user.id)
    acl = _assert_session_access(db, ctx, session_id)
    try:
        with solver_gate.acquire(is_public=False):
            out = reallocation_service.reset_session(
                session_id=session_id,
                mode=req.mode,
                time_limit_seconds=min(req.time_limit_seconds, 30.0),
                expected_version=req.expected_version,
            )
    except SessionVersionConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "code": "VERSION_CONFLICT",
                "expected_version": exc.expected_version,
                "current_version": exc.current_version,
            },
        ) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    targets = [f"session:{session_id}", "global"]
    if acl.get("wedding_id") is not None:
        targets.append(f"wedding:{acl['wedding_id']}")
    ws_hub.broadcast(
        targets,
        {
            "type": "seating.reset",
            "channel": f"session:{session_id}",
            "session_id": session_id,
            "version": out.get("version"),
            "assignments": out.get("assignments"),
            "problem": out.get("problem"),
            "cpsat": out.get("cpsat"),
        },
    )
    return out


# ---------------------------------------------------------------------------
# Phase 4A — Social Relationship Graph & Explainable WHY / Counterfactual APIs
# ---------------------------------------------------------------------------


def _parse_assignments_map(raw: Optional[dict[str, int]]) -> dict[int, int]:
    if not raw:
        return {}
    return {int(k): int(v) for k, v in raw.items()}


class RelationshipGraphRequest(BaseModel):
    problem: dict[str, Any]
    assignments: Optional[dict[str, int]] = None


class SeedDemoRelationshipsRequest(BaseModel):
    problem: dict[str, Any]
    seed: int = Field(default=42, ge=0, le=999999)


class GuestExplainRequest(BaseModel):
    problem: dict[str, Any]
    assignments: dict[str, int] = Field(default_factory=dict)
    guest_id: int
    solver_name: str = Field(default="CP-SAT")
    solver_status: str = Field(default="OPTIMAL")
    include_relocation: bool = Field(default=True)
    mode: str = Field(default="lexicographic", pattern="^(weighted|lexicographic)$")
    time_limit_seconds: float = Field(default=3.0, ge=0.2, le=30.0)
    heater_assignments: list[int] = Field(default_factory=list)


class AlternativeExplainRequest(BaseModel):
    problem: dict[str, Any]
    assignments: dict[str, int] = Field(default_factory=dict)
    guest_id: int
    target_table_id: int
    mode: str = Field(default="weighted", pattern="^(weighted|lexicographic)$")
    time_limit_seconds: float = Field(default=3.0, ge=0.2, le=30.0)
    baseline_solver_status: str = Field(default="OPTIMAL")


@app.get("/api/relationships/types")
def get_relationship_types() -> dict[str, Any]:
    return {
        "types": list(RELATIONSHIP_TYPES),
        "default_weights": dict(DEFAULT_RELATIONSHIP_WEIGHTS),
        "labels": dict(RELATIONSHIP_LABELS),
    }


@app.post("/api/relationships/graph")
def inspect_relationship_graph(
    req: RelationshipGraphRequest,
    _ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    try:
        problem = SeatingProblem.from_dict(req.problem)
        assigns = _parse_assignments_map(req.assignments) if req.assignments is not None else None
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid relationship graph payload: {exc}") from exc
    return build_relationship_graph_payload(problem, assigns)


@app.post("/api/relationships/demo-seed")
def seed_demo_relationships(
    req: SeedDemoRelationshipsRequest,
    _ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    """Explicit organiser-invoked synthetic relationship generator for testing & demos."""
    try:
        problem = SeatingProblem.from_dict(copy.deepcopy(req.problem))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc

    edges, groups = generate_social_relationships(problem.guests, seed=req.seed)
    existing_pairs = {r.canonical_pair() for r in problem.relationships}
    for e in edges:
        if e.canonical_pair() not in existing_pairs:
            problem.relationships.append(e)
            existing_pairs.add(e.canonical_pair())
    existing_group_ids = {g.id for g in problem.relationship_groups}
    for grp in groups:
        if grp.id not in existing_group_ids:
            problem.relationship_groups.append(grp)

    return {
        "problem": problem.to_dict(),
        "graph": build_relationship_graph_payload(problem),
    }


@app.post("/api/explain/guest")
def explain_guest_endpoint(
    req: GuestExplainRequest,
    request: Request,
    ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    """Stateless WHY Engine endpoint: 'Why this seat?' + 'Why was this guest moved?'."""
    enforce_authenticated_solver_rate_limit(request, user_id=ctx.user.id)
    try:
        problem = SeatingProblem.from_dict(req.problem)
        assigns = _parse_assignments_map(req.assignments)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid explanation payload: {exc}") from exc

    effective_time = enforce_authenticated_solver_limits(problem, req.time_limit_seconds)
    try:
        seat_exp = explain_guest_seat(
            problem=problem,
            assignments=assigns,
            guest_id=req.guest_id,
            solver_status=req.solver_status,
            solver_name=req.solver_name,
            heater_assignments=req.heater_assignments,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    relocation_exp = None
    if req.include_relocation and seat_exp.get("relocated"):
        with solver_gate.acquire(is_public=False):
            relocation_exp = explain_relocated_guest(
                problem=problem,
                current_assignments=assigns,
                guest_id=req.guest_id,
                mode=req.mode,
                time_limit_seconds=effective_time,
                baseline_solver_status=req.solver_status,
            )

    return {
        "seat_explanation": seat_exp,
        "relocation_explanation": relocation_exp,
    }


@app.post("/api/explain/alternative")
def explain_alternative_endpoint(
    req: AlternativeExplainRequest,
    request: Request,
    ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    """Stateless counterfactual endpoint: 'Why not Table T?' / 'What if Guest i sat at Table T?'."""
    enforce_authenticated_solver_rate_limit(request, user_id=ctx.user.id)
    try:
        problem = SeatingProblem.from_dict(req.problem)
        assigns = _parse_assignments_map(req.assignments)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid counterfactual payload: {exc}") from exc

    effective_time = enforce_authenticated_solver_limits(problem, req.time_limit_seconds)
    try:
        with solver_gate.acquire(is_public=False):
            return explain_alternative_table(
                problem=problem,
                current_assignments=assigns,
                guest_id=req.guest_id,
                target_table_id=req.target_table_id,
                mode=req.mode,
                time_limit_seconds=effective_time,
                baseline_solver_status=req.baseline_solver_status,
            )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Generalised Event Platform & Developer Mode Endpoints
# ---------------------------------------------------------------------------


class EventCreateRequest(BaseModel):
    event_name: str = Field(default="Shunya Royal Reception", max_length=140)
    event_type: str = Field(default="reception")
    guest_count: int = Field(default=36, ge=1, le=2500)
    table_count: int = Field(default=5, ge=1, le=300)
    default_table_capacity: int = Field(default=10, ge=1, le=100)
    reserved_seats_default: int = Field(default=0, ge=0, le=50)
    mode: str = Field(default="realistic", pattern="^(realistic|blank)$")
    variable_capacities: bool = Field(default=True)
    include_relationships: bool = Field(default=True)
    seed: int = Field(default=2026, ge=0, le=999999)
    constraints: Optional[dict[str, Any]] = None
    weights: Optional[dict[str, Any]] = None


class EventSolveRequest(BaseModel):
    problem: dict[str, Any]
    strategy: str = Field(default="compare", pattern="^(compare|cpsat|greedy)$")
    mode: Optional[str] = Field(default=None, pattern="^(weighted|lexicographic)$")
    time_limit_seconds: float = Field(default=10.0, ge=0.5, le=120.0)


@app.get("/api/platform/schema")
def get_platform_schema() -> dict[str, Any]:
    """Return event types, typed constraint catalog schema, starter weights, and relationship tiers."""
    return {
        "event_types": [
            {
                "id": et,
                "label": EVENT_TYPE_LABELS[et],
                "default_table_capacity": EVENT_TYPE_PROFILES[et]["default_table_capacity"],
                "default_weights": EVENT_TYPE_PROFILES[et]["weights"],
                "zones": EVENT_TYPE_PROFILES[et]["zones"],
            }
            for et in EVENT_TYPES
        ],
        "constraint_catalog": constraint_catalog_dicts(),
        "default_constraints": ConstraintConfig().to_dict(),
        "relationship_types": list(RELATIONSHIP_TYPES),
        "relationship_weights": dict(DEFAULT_RELATIONSHIP_WEIGHTS),
        "relationship_labels": dict(RELATIONSHIP_LABELS),
        "diplomacy_rule_types": list(DIPLOMACY_RULE_TYPES),
        "diplomacy_rule_metadata": dict(DIPLOMACY_RULE_METADATA),
    }


@app.post("/api/events/create")
def create_generalised_event(
    req: EventCreateRequest,
    _ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    """Create either a mixed real-world event roster or an editable parametric custom event."""
    et = req.event_type if req.event_type in EVENT_TYPES else "custom"
    profile = EVENT_TYPE_PROFILES[et]

    if req.mode == "realistic":
        problem = generate_event_scenario(
            event_name=req.event_name.strip() or profile["label"],
            event_type=et,
            num_guests=req.guest_count,
            num_tables=req.table_count,
            default_capacity=req.default_table_capacity,
            reserved_seats_default=req.reserved_seats_default,
            seed=req.seed,
            include_relationships=req.include_relationships,
            variable_capacities=req.variable_capacities,
        )
    else:
        zones = profile["zones"]
        tables = [
            Table(
                id=i + 1,
                name=f"Table {i + 1}",
                capacity=req.default_table_capacity,
                reserved_seats=min(req.reserved_seats_default, max(0, req.default_table_capacity - 1)),
                near_heater=i < max(1, round(req.table_count * 0.4)),
                accessible=i < max(1, round(req.table_count * 0.25)),
                draught_free=True,
                distance_from_stage=(i // 4) + 1,
                available=True,
                zone=zones[i % len(zones)],
            )
            for i in range(req.table_count)
        ]
        guests = [
            Guest(id=101 + i, name=f"Guest {i + 1}")
            for i in range(req.guest_count)
        ]
        problem = SeatingProblem(
            name=req.event_name.strip() or f"Custom {profile['label']}",
            event_config=EventConfig(
                event_name=req.event_name.strip() or f"Custom {profile['label']}",
                event_type=et,
                default_table_capacity=req.default_table_capacity,
                reserved_seats_default=req.reserved_seats_default,
            ),
            constraints=ConstraintConfig(),
            weights=SolverWeights.from_dict(profile["weights"]),
            guests=guests,
            tables=tables,
        )

    if req.constraints:
        problem.constraints = ConstraintConfig.from_dict(req.constraints)
    if req.weights:
        problem.weights = SolverWeights.from_dict({**problem.weights.__dict__, **req.weights})

    diagnostics = validate_and_diagnose(problem)
    return {
        "problem": problem.to_dict(),
        "summary": _summarize_problem(problem),
        "diagnostics": [
            {"code": d.code, "message": d.message, "suggestion": d.suggestion}
            for d in diagnostics
        ],
    }


@app.post("/api/events/solve")
def solve_generalised_event(
    req: EventSolveRequest,
    request: Request,
    response: Response,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    """Run the unified constraint optimisation engine with Redis-style result caching and optional idempotency."""
    enforce_authenticated_solver_rate_limit(request, user_id=ctx.user.id)
    try:
        problem = SeatingProblem.from_dict(req.problem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid event problem payload: {exc}") from exc

    effective_time = enforce_authenticated_solver_limits(problem, req.time_limit_seconds)
    norm_problem = problem.to_dict()
    solve_params = {
        "strategy": req.strategy,
        "mode": req.mode,
        "time_limit_seconds": effective_time,
        "tenant_org_id": ctx.organisation_id,
        "tenant_user_id": ctx.user.id,
    }
    idem_scope = f"events_solve:org{ctx.organisation_id}:u{ctx.user.id}"
    try:
        replayed, payload_hash = idempotency_guard.acquire(
            idem_scope,
            idempotency_key,
            {"problem": norm_problem, **solve_params},
        )
    except IdempotencyConflictError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    if replayed is not None:
        response.headers["X-Idempotency-Replayed"] = "true"
        return replayed

    cache_key = result_cache.build_key("events_solve", norm_problem, solve_params)
    cached = result_cache.get(cache_key)
    if cached is not None:
        out = {**cached, "cache": {"hit": True, "key": cache_key, "backend_mode": redis_backend.mode}}
        idempotency_guard.complete(idem_scope, idempotency_key, payload_hash, out)
        return out

    try:
        with solver_gate.acquire(is_public=False):
            results = run_optimisation(
                problem,
                strategy=req.strategy,
                time_limit_seconds=effective_time,
                mode=req.mode,
            )
    except ValueError as exc:
        idempotency_guard.release(idem_scope, idempotency_key)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    base_payload = {
        "problem": norm_problem,
        "summary": _summarize_problem(problem),
        **results,
    }
    result_cache.put(cache_key, base_payload)
    out = {**base_payload, "cache": {"hit": False, "key": cache_key, "backend_mode": redis_backend.mode}}
    idempotency_guard.complete(idem_scope, idempotency_key, payload_hash, out)
    return out


@app.get("/api/benchmarks/report")
def get_measured_benchmarks_report() -> dict[str, Any]:
    """Return actual measured benchmark JSON files from `benchmarks/` for Developer Mode Lab."""
    bench_dir = ROOT_DIR / "benchmarks"
    phase2_path = bench_dir / "phase2_results.json"
    phase4a_path = bench_dir / "phase4a_results.json"
    return {
        "phase2": json.loads(phase2_path.read_text(encoding="utf-8"))
        if phase2_path.exists()
        else None,
        "phase4a": json.loads(phase4a_path.read_text(encoding="utf-8"))
        if phase4a_path.exists()
        else None,
    }


class ChatbotCommandRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[str] = None
    wedding_id: Optional[int] = Field(default=None, ge=1)
    problem: Optional[dict[str, Any]] = None
    assignments: Optional[dict[int, int]] = None
    mode: str = Field(default="lexicographic", pattern="^(weighted|lexicographic)$")
    time_limit_seconds: float = Field(default=8.0, ge=0.5, le=60.0)
    api_key: Optional[str] = None


@app.get("/api/chatbot/status")
def get_chatbot_status(
    _ctx: AuthContext = Depends(require_planner_context),
) -> dict[str, Any]:
    """Report whether a server-side Gemini/OpenAI API key is configured for the Auto Copilot."""
    from shaadi_solver.chatbot_interpreter import resolve_server_api_key

    key, provider = resolve_server_api_key()
    return {
        "server_api_key_configured": bool(key),
        "provider": provider,
        "supported_intents": [
            "cancel_guest",
            "update_table_facilities",
            "set_table_availability",
            "add_guests",
            "add_table",
            "set_guest_lock",
            "upsert_relationship",
            "set_must_sit_with",
        ],
    }


@app.post("/api/chatbot/command")
def execute_chatbot_command(
    req: ChatbotCommandRequest,
    request: Request,
    ctx: AuthContext = Depends(require_planner_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Interpret an urgent live-event text/voice command and execute atomically via ReallocationService."""
    import uuid

    enforce_authenticated_solver_rate_limit(request, user_id=ctx.user.id)

    init_payload = None
    if req.session_id:
        _assert_session_access(db, ctx, req.session_id)
        try:
            session = reallocation_service.get_session(req.session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Session '{req.session_id}' not found.") from exc
        active_prob = session.problem
        active_assigns = session.assignments
    else:
        if req.wedding_id is not None:
            assert_wedding_planner_access(db, ctx, req.wedding_id, allow_employee=True)
        if req.problem is not None:
            try:
                base_problem = SeatingProblem.from_dict(req.problem)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc
        else:
            scenarios = _load_phase2_scenarios()
            base_problem = SeatingProblem.from_dict(scenarios[0]["problem"])
        active_prob = base_problem
        active_assigns = req.assignments or {}
        session = None

    parsed = interpret_chatbot_command(
        message=req.message,
        problem=active_prob,
        assignments=active_assigns,
        api_key=req.api_key,
    )

    if parsed.get("query_only"):
        return {
            "session_id": session.session_id if session else req.session_id,
            "initialised_session": None,
            "assistant_reply": parsed.get("assistant_reply", ""),
            "provider_used": parsed.get("provider_used", "instant_lookup"),
            "api_key_configured": bool(parsed.get("api_key_configured", False)),
            "llm_fallback_note": parsed.get("llm_fallback_note"),
            "ambiguities": [],
            "actions_parsed": [],
            "action_results": [],
            "latest_event_result": None,
        }

    if session is None:
        session, init_payload = reallocation_service.create_session(
            active_prob,
            mode=req.mode,
            time_limit_seconds=req.time_limit_seconds,
            initial_assignments=req.assignments,
        )
        _bind_session_owner(session.session_id, ctx, wedding_id=req.wedding_id)

    ambiguities = list(parsed.get("ambiguities") or [])
    raw_actions = list(parsed.get("actions") or [])
    action_results: list[dict[str, Any]] = []
    latest_result_dict: Optional[dict[str, Any]] = None

    if not ambiguities and raw_actions:
        for idx, act in enumerate(raw_actions):
            etype = str(act.get("event_type", "")).strip()
            epayload = act.get("payload") or {}
            if not etype:
                continue
            evt = ReallocationEvent(
                event_id=f"chat-{uuid.uuid4().hex[:8]}-{idx}",
                event_type=etype,
                payload=epayload,
            )
            res = reallocation_service.apply_event(
                session.session_id,
                evt,
                mode=req.mode,
                time_limit_seconds=req.time_limit_seconds,
            )
            res_dict = res.to_dict()
            latest_result_dict = res_dict
            action_results.append(
                {
                    "event_type": etype,
                    "payload": epayload,
                    "reason": act.get("reason", ""),
                    "committed": res.committed,
                    "rolled_back": res.rolled_back,
                    "message": res.message,
                }
            )

    reply_text = parsed.get("assistant_reply", "")
    if latest_result_dict and latest_result_dict.get("committed"):
        cp_bd = (latest_result_dict.get("cpsat") or {}).get("breakdown") or {}
        eld_cold = cp_bd.get("elderly_without_heater", 0)
        eld_warm = cp_bd.get("elderly_warm_satisfied", 0)
        seated_cnt = (latest_result_dict.get("cpsat") or {}).get("allocated_count", len(latest_result_dict.get("after_assignments") or {}))
        moved_cnt = len(latest_result_dict.get("relocated_guest_ids") or [])
        reply_text = (
            f"{reply_text} Updated plan: {seated_cnt} seated, {moved_cnt} moved, "
            f"{eld_warm} elderly heated ({eld_cold} without heater)."
        ).strip()

    return {
        "session_id": session.session_id,
        "initialised_session": init_payload,
        "assistant_reply": reply_text,
        "provider_used": parsed.get("provider_used", "deterministic_fallback"),
        "api_key_configured": bool(parsed.get("api_key_configured", False)),
        "llm_fallback_note": parsed.get("llm_fallback_note"),
        "ambiguities": ambiguities,
        "actions_parsed": raw_actions,
        "action_results": action_results,
        "latest_event_result": latest_result_dict,
    }


class OptimiseJobRequest(BaseModel):
    problem: Optional[dict[str, Any]] = None
    session_id: Optional[str] = None
    wedding_id: Optional[int] = Field(default=None, ge=1)
    strategy: str = Field(default="compare", pattern="^(compare|cpsat|greedy)$")
    mode: Optional[str] = Field(default=None, pattern="^(weighted|lexicographic)$")
    time_limit_seconds: float = Field(default=8.0, ge=0.5, le=120.0)
    expected_version: Optional[int] = Field(default=None, ge=1)
    max_retries: int = Field(default=3, ge=1, le=5)
    simulate_transient_failures: int = Field(default=0, ge=0, le=5)


@app.post("/api/jobs/optimise")
def submit_optimisation_job(
    req: OptimiseJobRequest,
    request: Request,
    response: Response,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: AuthContext = Depends(require_planner_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Queue a fault-tolerant optimisation job with exponential-backoff retry, version check, and DLQ."""
    enforce_authenticated_solver_rate_limit(request, user_id=ctx.user.id)
    effective_wedding_id = req.wedding_id
    if req.wedding_id is not None:
        assert_wedding_planner_access(db, ctx, req.wedding_id, allow_employee=True)
    if req.session_id:
        acl = _assert_session_access(db, ctx, req.session_id)
        if effective_wedding_id is None and acl.get("wedding_id") is not None:
            effective_wedding_id = int(acl["wedding_id"])

    idem_scope = f"jobs_optimise:{ctx.user.id}"
    try:
        replayed, payload_hash = idempotency_guard.acquire(idem_scope, idempotency_key, req.model_dump())
    except IdempotencyConflictError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    if replayed is not None:
        response.headers["X-Idempotency-Replayed"] = "true"
        return replayed

    if req.problem is None and not req.session_id:
        idempotency_guard.release(idem_scope, idempotency_key)
        raise HTTPException(status_code=400, detail="Provide either problem or session_id.")

    remaining_failures = {"count": req.simulate_transient_failures}

    def _run_job(job_rec: Any) -> dict[str, Any]:
        if remaining_failures["count"] > 0:
            remaining_failures["count"] -= 1
            raise RuntimeError("Simulated transient worker interruption")

        if req.session_id:
            sess = reallocation_service.get_session(req.session_id)
            if req.expected_version is not None and sess.version != req.expected_version:
                raise VersionConflictError(req.expected_version, sess.version, resource=f"session:{req.session_id}")
            prob = copy.deepcopy(sess.problem)
        else:
            assert req.problem is not None
            prob = SeatingProblem.from_dict(req.problem)

        effective_time = enforce_authenticated_solver_limits(prob, req.time_limit_seconds)
        with solver_gate.acquire(is_public=False, wait_seconds=15.0):
            res = run_optimisation(
                prob,
                strategy=req.strategy,
                time_limit_seconds=effective_time,
                mode=req.mode,
            )
        # Re-check stale version before committing/publishing result
        if req.session_id:
            sess = reallocation_service.get_session(req.session_id)
            if req.expected_version is not None and sess.version != req.expected_version:
                raise VersionConflictError(req.expected_version, sess.version, resource=f"session:{req.session_id}")
            job_rec.committed_version = sess.version
        return {
            "problem": prob.to_dict(),
            "summary": _summarize_problem(prob),
            **res,
        }

    def _broadcast_job(j: Any) -> None:
        targets = ["global"] + ([f"session:{req.session_id}"] if req.session_id else [])
        if effective_wedding_id is not None:
            targets.append(f"wedding:{effective_wedding_id}")
        ws_hub.broadcast(
            targets,
            {
                "type": "job.status",
                "job_id": j.job_id,
                "status": j.status,
                "attempts": j.attempts,
                "error": j.error,
            },
        )

    queue_backend = get_job_queue_backend()
    job_payload: dict[str, Any] = {
        "problem": req.problem,
        "session_id": req.session_id,
        "strategy": req.strategy,
        "mode": req.mode,
        "time_limit_seconds": req.time_limit_seconds,
        "expected_version": req.expected_version,
        "max_retries": req.max_retries,
        "simulate_transient_failures": req.simulate_transient_failures,
        "owner_user_id": ctx.user.id,
        "organisation_id": ctx.organisation_id,
        "wedding_id": effective_wedding_id,
    }
    job_dict = queue_backend.enqueue_optimisation(
        payload=job_payload,
        max_retries=req.max_retries,
        expected_version=req.expected_version,
        owner_user_id=ctx.user.id,
        organisation_id=ctx.organisation_id,
        wedding_id=effective_wedding_id,
        session_id=req.session_id,
        correlation_id=get_correlation_id(),
        local_fn=_run_job,
        on_update=_broadcast_job,
    )
    out = {"job": job_dict}
    idempotency_guard.complete(idem_scope, idempotency_key, payload_hash, out)
    return out


@app.get("/api/jobs/{job_id}")
def get_optimisation_job(
    job_id: str,
    ctx: AuthContext = Depends(require_planner_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = job_manager.get(job_id)
    if job is not None:
        _assert_job_access(db, ctx, job)
        return {"job": job.to_dict()}

    job_dict = get_job_queue_backend().get_job(job_id)
    if job_dict is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    job_stub = JobRecord(
        job_id=str(job_dict.get("job_id", job_id)),
        job_type=str(job_dict.get("job_type", "optimisation")),
        status=str(job_dict.get("status", "QUEUED")),
        owner_user_id=job_dict.get("owner_user_id"),
        organisation_id=job_dict.get("organisation_id"),
        wedding_id=job_dict.get("wedding_id"),
        session_id=job_dict.get("session_id"),
    )
    _assert_job_access(db, ctx, job_stub)
    return {"job": job_dict}


@app.get("/api/runtime/status")
def get_runtime_status(
    _ctx: AuthContext = Depends(require_runtime_operator),
) -> dict[str, Any]:
    """Expose real-time Redis cache, idempotency guard, fault-tolerant job/DLQ, and WebSocket metrics."""
    settings = get_settings()
    return {
        "runtime_backend": settings.runtime_backend,
        "queue_backend": settings.queue_backend,
        "redis_strict_mode": settings.redis_strict_mode,
        "cache": result_cache.stats(),
        "idempotency": idempotency_guard.stats(),
        "jobs": job_manager.snapshot(),
        "websocket": ws_hub.stats(),
        "redis": redis_backend.health_check(),
    }


@app.post("/api/runtime/cache/clear")
def clear_runtime_cache(
    _ctx: AuthContext = Depends(require_runtime_operator),
) -> dict[str, Any]:
    cleared = result_cache.clear()
    return {"cleared_entries": cleared, "cache": result_cache.stats()}


def _is_allowed_ws_origin(websocket: WebSocket) -> bool:
    origin = (websocket.headers.get("origin") or "").strip().rstrip("/")
    if not origin:
        return get_settings().app_env == "development"
    allowed = get_allowed_origins()
    if "*" in allowed or origin in allowed:
        return True
    host_hdr = (websocket.headers.get("host") or "").strip().lower()
    parsed = urlparse(origin)
    if host_hdr and parsed.netloc.lower() == host_hdr and parsed.scheme in {"http", "https"}:
        return True
    return False


def _extract_ws_header_token(websocket: WebSocket) -> str:
    auth_hdr = (websocket.headers.get("authorization") or "").strip()
    if auth_hdr.lower().startswith("bearer "):
        return auth_hdr[7:].strip()
    return ""


def _authorize_ws_channel(ctx: AuthContext, db: Session, channel: str) -> None:
    if channel.startswith("wedding:"):
        raw_wid = channel.split(":", 1)[1]
        try:
            wedding_id = int(raw_wid)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid wedding channel.") from exc
        assert_wedding_access(
            db,
            ctx,
            wedding_id,
            allow_employee=True,
            allow_couple=True,
            allow_guest=True,
        )
    elif channel.startswith("session:"):
        session_id = channel.split(":", 1)[1]
        _assert_session_access(db, ctx, session_id)
    elif channel == "global":
        if ctx.role_code != "admin":
            raise HTTPException(status_code=403, detail="Global channel requires admin role.")
    else:
        raise HTTPException(status_code=403, detail="Unsupported channel.")


@app.websocket("/ws/seating/{channel}")
async def seating_realtime_ws(websocket: WebSocket, channel: str) -> None:
    """Real-time WebSocket stream with Origin check and Bearer header or first-frame auth (no query JWTs)."""
    if not _is_allowed_ws_origin(websocket):
        await websocket.close(code=1008, reason="Origin not allowed.")
        return

    if "token" in websocket.query_params or "access_token" in websocket.query_params:
        await websocket.close(
            code=1008,
            reason="Query token authentication is disabled; authenticate via first-frame message.",
        )
        return

    header_token = _extract_ws_header_token(websocket)
    already_accepted = False
    token = header_token

    if not token:
        await websocket.accept()
        already_accepted = True
        try:
            raw_auth = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
            auth_payload = json.loads(raw_auth)
            if not isinstance(auth_payload, dict) or auth_payload.get("type") != "auth":
                await websocket.close(code=1008, reason="First frame must authenticate.")
                return
            token = str(auth_payload.get("token") or "").strip()
        except Exception:
            await websocket.close(code=1008, reason="Authentication required.")
            return
        if not token:
            await websocket.close(code=1008, reason="Authentication required.")
            return

    db_dep = app.dependency_overrides.get(get_db, get_db)
    db_gen = db_dep()
    db = next(db_gen)
    try:
        try:
            ctx = resolve_token_auth_context(db, token)
            _authorize_ws_channel(ctx, db, channel)
        except HTTPException:
            await websocket.close(code=1008, reason="Not authorised for channel.")
            return
    finally:
        close_fn = getattr(db_gen, "close", None)
        if callable(close_fn):
            close_fn()
        else:
            db.close()

    await ws_hub.connect(channel, websocket, accept=not already_accepted)
    try:
        await websocket.send_json(
            {
                "type": "connected",
                "channel": channel,
                "websocket": ws_hub.stats(),
            }
        )
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong", "channel": channel})
    except WebSocketDisconnect:
        ws_hub.disconnect(channel, websocket)
    except Exception:
        ws_hub.disconnect(channel, websocket)


# Mount Role-Based Wedding Management Platform & Customer Support routes
from .db import init_and_seed_db  # noqa: E402
from .platform_routes import router as platform_rbac_router  # noqa: E402
from .core.bootstrap import bootstrap_saas_auth  # noqa: E402
from .routers.auth_v1 import router as auth_v1_router  # noqa: E402
from .routers.platform_v1 import router as platform_v1_router  # noqa: E402
from .routers.org_workflows_v1 import router as workflows_v1_router  # noqa: E402
from .routers.support_v1 import router as support_v1_router  # noqa: E402
from .routers.notifications_v1 import router as notifications_v1_router  # noqa: E402
from .routers.operations_v1 import router as operations_v1_router  # noqa: E402

init_and_seed_db()
bootstrap_saas_auth()
app.include_router(platform_rbac_router)
app.include_router(auth_v1_router)
app.include_router(platform_v1_router)
app.include_router(workflows_v1_router)
app.include_router(support_v1_router)
app.include_router(notifications_v1_router)
app.include_router(operations_v1_router)

# Optional: serve production frontend build if present
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
