# Shunya — Shaadi Seating Solver

An intelligent **resource allocation, constraint optimisation, and dynamic reallocation engine** for Indian weddings (built for Amazon Winter Hacks). Uses **Google OR-Tools CP-SAT** as the primary solver, a **state-aware Greedy** heuristic as a benchmark baseline, an **independent hard-constraint validator**, **FastAPI**, and a minimal **React + Tailwind CSS** testing dashboard.

---

## What's Implemented

### Phase 1 — Basic Constraint Optimisation & Algorithm Validation
- 4 compulsory hard constraints (unique allocation, table capacity, wheelchair accessibility, symmetric guest conflicts) + 2 soft constraints (family grouping, elderly heater comfort) with fixed shared weights.
- 7 deterministic test scenarios + independent per-constraint `PASS`/`FAIL` validator.
- Minimal developer testing UI with editable guest/table tables, collapsible JSON inspector, top-down SVG seating view, and Greedy vs. CP-SAT comparison.

### Phase 2 — Dynamic Reallocation, Minimum Movement & Scalability
- **Extended models & 7 hard constraints:** `previous_table`, `locked`, `cancelled`, `is_new`, table `available`, and configurable weights (`family_split=100`, `elderly_no_heater=50`, `guest_movement=200`).
- **Weighted vs. Lexicographic CP-SAT:** Supports both single-stage weighted optimisation and two-stage **lexicographic minimum-disruption** optimisation (minimises existing guest movement first, then optimises family/elderly preferences without increasing movement; only claims `proven_minimum_movement` when Stage 1 returns `OPTIMAL`).
- **Atomic, idempotent reallocation service ([reallocation.py](src/shaadi_solver/reallocation.py)):** Copy-on-write candidate mutation, independent 7-constraint commit gate, automatic rollback on infeasibility/timeout (preserving the last valid plan while flagging unresolved events), event-ID idempotency, and duplicate guest ID protection.
- **Scalability benchmarking ([benchmarks/run_benchmarks.py](benchmarks/run_benchmarks.py)):** Reproducible multi-run benchmarks across 10, 20, 50, 100, 200, and 400 guests (44 tables of 10 seats) covering +1/+5/+20 unexpected arrivals, cancellations, and table outages.
- **Minimal Phase 1 / Phase 2 tabbed UI:** Preserves the Phase 1 interface verbatim and adds a Phase 2 tab with Before/After views, event controls, prominent Moved/Retained metrics, 7-constraint validation, and CP-SAT bound/gap reporting.

---

## Quick Start

```bash
# 1. Start the FastAPI server (serves API + built React UI on http://127.0.0.1:8000)
.venv/bin/uvicorn backend.app:app --port 8000

# Optional: run React frontend with hot reload during development (proxies /api -> :8000)
npm --prefix frontend run dev

# Rebuild production frontend bundle after UI changes
npm --prefix frontend run build

# 2. Run all automated Phase 1 + Phase 2 tests (33 tests)
.venv/bin/pytest -v

# 3. Run reproducible scalability benchmarks (10 to 400 guests)
.venv/bin/python benchmarks/run_benchmarks.py --runs 3 --time-limit 4.0
```

---

## Documentation

- Phase 1 scope & CP-SAT math: [docs/scope_and_cpsat_design.md](docs/scope_and_cpsat_design.md)
- Phase 2 architecture, lexicographic vs. weighted math, system design & benchmarks: [docs/phase2_architecture.md](docs/phase2_architecture.md)
- Team developer handover & API contracts: [HANDOVER.md](HANDOVER.md)

---

## Project Layout

```text
├── backend/
│   └── app.py                      # FastAPI endpoints (Phase 1 + Phase 2 sessions & events)
├── benchmarks/
│   ├── run_benchmarks.py           # Reproducible multi-run scalability & dynamic event benchmarks
│   └── phase2_results.json         # Latest measured benchmark metrics
├── data/                           # JSON schema and Level 1–2 datasets
├── docs/
│   ├── scope_and_cpsat_design.md   # Phase 1 design & CP-SAT model
│   └── phase2_architecture.md      # Phase 2 architecture, math, system design & benchmarks
├── frontend/                       # Minimal React + Vite + Tailwind Phase 1 / Phase 2 UI
├── src/shaadi_solver/
│   ├── models.py                   # Guest, Table, SolverWeights, SeatingProblem, SeatingSolution
│   ├── validator.py                # Pre-solve diagnostics, scorer, independent 4/7-constraint validator
│   ├── greedy_solver.py            # State-aware Greedy baseline
│   ├── cpsat_solver.py             # Weighted & two-stage lexicographic OR-Tools CP-SAT solver
│   ├── reallocation.py             # Atomic, idempotent dynamic reallocation service & sessions
│   ├── phase1_scenarios.py         # 7 deterministic Phase 1 test scenarios
│   └── generator.py                # Seeded synthetic wedding & unexpected-arrival generator
├── tests/
│   ├── test_solvers.py             # Phase 1 solver unit tests
│   ├── test_api.py                 # Phase 1 API integration tests
│   └── test_phase2.py              # Phase 2 dynamic reallocation, rollback, idempotency & optimality tests
├── HANDOVER.md                     # Team handover guide for the next developer slot
└── requirements.txt
```
