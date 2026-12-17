"""FastAPI backend exposing the Shaadi Seating Solver engine for the interactive UI."""

from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from shaadi_solver import (  # noqa: E402
    SeatingProblem,
    SeatingSolution,
    solve_cpsat,
    solve_greedy,
    validate_hard_constraints,
)
from shaadi_solver.generator import (  # noqa: E402
    create_unexpected_guests,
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
    description="Constraint Optimisation Engine (Google OR-Tools CP-SAT + Greedy Baseline)",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CompareRequest(BaseModel):
    problem: dict[str, Any]
    time_limit_seconds: float = Field(default=6.0, ge=0.5, le=30.0)


class UnexpectedGuestsRequest(BaseModel):
    problem: dict[str, Any]
    current_assignments: dict[str, int] = Field(default_factory=dict)
    count: int = Field(default=3, ge=1, le=25)
    time_limit_seconds: float = Field(default=6.0, ge=0.5, le=30.0)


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


@app.get("/api/presets")
def get_presets() -> dict[str, Any]:
    return {"presets": _load_presets()}


@app.post("/api/compare")
def compare_solvers(req: CompareRequest) -> dict[str, Any]:
    try:
        problem = SeatingProblem.from_dict(req.problem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc

    greedy_sol = solve_greedy(problem)
    cpsat_sol = solve_cpsat(problem, time_limit_seconds=req.time_limit_seconds)

    return {
        "problem": problem.to_dict(),
        "greedy": greedy_sol.to_dict(),
        "cpsat": cpsat_sol.to_dict(),
    }


@app.post("/api/unexpected")
def simulate_unexpected(req: UnexpectedGuestsRequest) -> dict[str, Any]:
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

    greedy_sol = solve_greedy(problem)
    cpsat_sol = solve_cpsat(problem, time_limit_seconds=req.time_limit_seconds)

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
def phase1_solve_greedy(req: CompareRequest) -> dict[str, Any]:
    try:
        problem = normalize_phase1_problem(req.problem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc

    greedy_sol = solve_greedy(problem)
    return {
        "problem": problem.to_dict(),
        "result": _serialize_phase1_result(problem, greedy_sol),
    }


@app.post("/api/phase1/solve/cpsat")
def phase1_solve_cpsat(req: CompareRequest) -> dict[str, Any]:
    try:
        problem = normalize_phase1_problem(req.problem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc

    cpsat_sol = solve_cpsat(problem, time_limit_seconds=req.time_limit_seconds)
    return {
        "problem": problem.to_dict(),
        "result": _serialize_phase1_result(problem, cpsat_sol),
    }


@app.post("/api/phase1/compare")
def phase1_compare(req: CompareRequest) -> dict[str, Any]:
    try:
        problem = normalize_phase1_problem(req.problem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid problem payload: {exc}") from exc

    greedy_sol = solve_greedy(problem)
    cpsat_sol = solve_cpsat(problem, time_limit_seconds=req.time_limit_seconds)
    return {
        "problem": problem.to_dict(),
        "greedy": _serialize_phase1_result(problem, greedy_sol),
        "cpsat": _serialize_phase1_result(problem, cpsat_sol),
    }


# Optional: serve production frontend build if present
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
