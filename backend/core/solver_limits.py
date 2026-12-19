"""Resource guards and solver concurrency gates sized for a 2-vCPU, 2-GB EC2 host."""

from __future__ import annotations

import os
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from fastapi import HTTPException

_SRC_DIR = Path(__file__).resolve().parent.parent.parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from shaadi_solver import SeatingProblem  # noqa: E402


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def _env_float(name: str, default: float, minimum: float = 0.5) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return max(minimum, float(raw))
    except ValueError:
        return default


class SolverConcurrencyGate:
    """Bounds concurrent OR-Tools solves so 2-vCPU / 2-GB nodes cannot CPU-starve or OOM."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._global_cap = _env_int("SHUNYA_MAX_CONCURRENT_SOLVERS", 2)
        self._public_cap = min(self._global_cap, _env_int("SHUNYA_MAX_PUBLIC_SOLVERS", 1))
        self._global_sem = threading.BoundedSemaphore(self._global_cap)
        self._public_sem = threading.BoundedSemaphore(self._public_cap)
        self._active_solvers = 0

    def reload_from_env(self) -> None:
        with self._lock:
            self._global_cap = _env_int("SHUNYA_MAX_CONCURRENT_SOLVERS", 2)
            self._public_cap = min(self._global_cap, _env_int("SHUNYA_MAX_PUBLIC_SOLVERS", 1))
            self._global_sem = threading.BoundedSemaphore(self._global_cap)
            self._public_sem = threading.BoundedSemaphore(self._public_cap)
            self._active_solvers = 0

    @property
    def active_count(self) -> int:
        with self._lock:
            return self._active_solvers

    @property
    def max_concurrent(self) -> int:
        return self._global_cap

    @contextmanager
    def acquire(self, *, is_public: bool = False, wait_seconds: float | None = None) -> Iterator[None]:
        pub_acquired = False
        global_acquired = False
        try:
            if is_public:
                pub_timeout = 0.05 if wait_seconds is None else wait_seconds
                pub_acquired = self._public_sem.acquire(timeout=pub_timeout)
                if not pub_acquired:
                    raise HTTPException(
                        status_code=429,
                        detail="Public demo solver is currently busy. Please retry in a few seconds.",
                        headers={"Retry-After": "2"},
                    )
            global_timeout = (0.1 if is_public else 1.5) if wait_seconds is None else wait_seconds
            global_acquired = self._global_sem.acquire(timeout=global_timeout)
            if not global_acquired:
                raise HTTPException(
                    status_code=429,
                    detail=f"Solver concurrency limit reached ({self._global_cap} active solves). Please retry shortly.",
                    headers={"Retry-After": "2"},
                )
            with self._lock:
                self._active_solvers += 1
            yield
        finally:
            if global_acquired:
                with self._lock:
                    self._active_solvers = max(0, self._active_solvers - 1)
                self._global_sem.release()
            if pub_acquired:
                self._public_sem.release()


solver_gate = SolverConcurrencyGate()


def enforce_public_phase1_limits(problem: SeatingProblem, time_limit_seconds: float) -> float:
    """Apply strict payload & time ceilings on unauthenticated public Phase 1 demo solvers."""
    max_guests = _env_int("SHUNYA_PUBLIC_MAX_GUESTS", 60)
    max_tables = _env_int("SHUNYA_PUBLIC_MAX_TABLES", 15)
    max_rels = _env_int("SHUNYA_PUBLIC_MAX_RELATIONSHIPS", 200)
    max_time = _env_float("SHUNYA_PUBLIC_MAX_TIME_SECONDS", 5.0)
    reject_time_above = _env_float("SHUNYA_PUBLIC_REJECT_TIME_ABOVE", 15.0)

    if len(problem.guests) > max_guests:
        raise HTTPException(
            status_code=422,
            detail=f"Public Phase 1 demo accepts at most {max_guests} guests (got {len(problem.guests)}). Sign in for large events.",
        )
    if len(problem.tables) > max_tables:
        raise HTTPException(
            status_code=422,
            detail=f"Public Phase 1 demo accepts at most {max_tables} tables (got {len(problem.tables)}). Sign in for large events.",
        )
    rel_count = len(problem.relationships) + len(getattr(problem, "diplomacy_rules", []))
    if rel_count > max_rels:
        raise HTTPException(
            status_code=422,
            detail=f"Public Phase 1 demo accepts at most {max_rels} relationship rules (got {rel_count}).",
        )
    if float(time_limit_seconds) > reject_time_above:
        raise HTTPException(
            status_code=422,
            detail=f"Public Phase 1 demo time_limit_seconds must be <= {reject_time_above:.1f}s.",
        )
    return min(max(0.5, float(time_limit_seconds)), max_time)


def enforce_authenticated_solver_limits(problem: SeatingProblem, time_limit_seconds: float) -> float:
    """Protect single-instance 2-vCPU / 2-GB RAM host against oversized or long-running solver payloads."""
    max_guests = _env_int("SHUNYA_MAX_GUESTS", 2500)
    max_tables = _env_int("SHUNYA_MAX_TABLES", 300)
    max_rels = _env_int("SHUNYA_MAX_RELATIONSHIPS", 10000)
    max_time = _env_float("SHUNYA_MAX_SOLVE_TIME_SECONDS", 30.0)

    if len(problem.guests) > max_guests:
        raise HTTPException(
            status_code=422,
            detail=f"Problem guest count ({len(problem.guests)}) exceeds server limit of {max_guests}.",
        )
    if len(problem.tables) > max_tables:
        raise HTTPException(
            status_code=422,
            detail=f"Problem table count ({len(problem.tables)}) exceeds server limit of {max_tables}.",
        )
    rel_count = len(problem.relationships) + len(getattr(problem, "diplomacy_rules", []))
    if rel_count > max_rels:
        raise HTTPException(
            status_code=422,
            detail=f"Problem relationship/diplomacy rule count ({rel_count}) exceeds limit of {max_rels}.",
        )
    return min(max(0.2, float(time_limit_seconds)), max_time)
