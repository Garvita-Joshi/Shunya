# Shaadi Seating Solver

An intelligent **resource allocation and constraint optimisation engine** for Indian weddings (built for Amazon Winter Hacks). Uses **Google OR-Tools CP-SAT** as the primary solver and a **Python Greedy** heuristic as a benchmark baseline.

## Phase 1 Completed (Research & Basic Solver)

- Finalised scope, hard/soft constraints, and mathematical formulation: [`docs/scope_and_cpsat_design.md`](docs/scope_and_cpsat_design.md)
- Formal JSON schema and Level 1–2 datasets (10–20 guests): [`data/`](data/)
- Pre-solve input validator & actionable infeasibility diagnostics: [`src/shaadi_solver/validator.py`](src/shaadi_solver/validator.py)
- Baseline Greedy solver: [`src/shaadi_solver/greedy_solver.py`](src/shaadi_solver/greedy_solver.py)
- Google OR-Tools CP-SAT solver: [`src/shaadi_solver/cpsat_solver.py`](src/shaadi_solver/cpsat_solver.py)
- Automated test suite & side-by-side CLI comparison: [`tests/test_solvers.py`](tests/test_solvers.py) & [`run_demo.py`](run_demo.py)

## Quick Start

### 1. Run the Interactive Web App (FastAPI + React/Tailwind SVG Floor Plan)

```bash
# Terminal 1: Start the Python solver API (port 8000)
.venv/bin/uvicorn backend.app:app --reload --port 8000

# Terminal 2: Start the React frontend (port 5173)
npm --prefix frontend run dev
```

Or build the frontend once (`npm --prefix frontend run build`) and serve everything from port `8000` via `.venv/bin/uvicorn backend.app:app --port 8000`.

### 2. Run CLI Tests & Comparison Script

```bash
# Run the test suite (solver + API)
.venv/bin/pytest -v

# Run Greedy vs CP-SAT comparison on all Level 1 & Level 2 datasets
.venv/bin/python run_demo.py
```

## Project Layout

```text
├── data/
│   ├── schema.json
│   ├── level1_basic_10.json
│   ├── level2_constraints_20.json
│   └── level2_reallocation_18.json
├── docs/
│   └── scope_and_cpsat_design.md
├── src/shaadi_solver/
│   ├── __init__.py
│   ├── models.py
│   ├── validator.py
│   ├── greedy_solver.py
│   └── cpsat_solver.py
├── tests/
│   └── test_solvers.py
├── run_demo.py
├── pyproject.toml
└── requirements.txt
```
