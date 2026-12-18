# Extended System Architecture — Shunya (Phase 4A)

## 1. High-Level Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                     React 19 + Tailwind v4 Frontend (Jaipur UI)              │
│  ┌─────────────────────┐  ┌──────────────────────┐  ┌─────────────────────┐  │
│  │ SeatingCanvas &     │  │ SocialGraphPanel     │  │ GuestExplainDrawer  │  │
│  │ Phase2Workspace     │  │ • Sparse SVG Network │  │ • "Why this seat?"  │  │
│  │ • Floor Plan / Grid │  │ • Edge/Group Editor  │  │ • "Why was I moved?"│  │
│  │ • Dynamic Events    │  │ • Search & Ego Focus │  │ • Counterfactuals   │  │
│  └──────────┬──────────┘  └──────────┬───────────┘  └──────────┬──────────┘  │
└─────────────┼────────────────────────┼─────────────────────────┼─────────────┘
              │ REST / JSON            │ REST / JSON             │ REST / JSON
              ▼                        ▼                         ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                         FastAPI Backend (backend/app.py)                     │
│  /api/phase1/*   │  /api/phase2/session/*   │  /api/relationships/* &        │
│  /api/compare    │  (Stateful Sessions)     │  /api/explain/* (Stateless)    │
└─────────┬────────┴─────────────┬────────────┴────────────────┬───────────────┘
          │                      │                             │
          │                      ▼                             ▼
          │        ┌──────────────────────────┐  ┌─────────────────────────────┐
          │        │ ReallocationService      │  │ explainer.py (WHY Engine)   │
          │        │ • Copy-on-Write Mutation │  │ • Rule-Based Fact Verifier  │
          │        │ • Event-ID Idempotency   │  │ • Deep-Copy Counterfactuals │
          │        │ • Atomic Commit/Rollback │  │ • Stay-Put Relocation Proof │
          │        └─────────────┬────────────┘  └──────────────┬──────────────┘
          │                      │                              │
          ▼                      ▼                              ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                   Core Optimisation & Graph Domain (src/shaadi_solver/)      │
│  ┌──────────────────────┐  ┌──────────────────────┐  ┌────────────────────┐  │
│  │ relationships.py     │  │ cpsat_solver.py      │  │ validator.py       │  │
│  │ • Sparse Edge/Adj    │  │ • Weighted & Lexico  │  │ • Hard H1..H7, H_GP│  │
│  │ • Anti-Double-Count  │  │ • Sparse rel_apart/z │  │ • Exact Breakdown  │  │
│  │ • Safety Precedence  │  │ • forced_assignments │  │ • Pre-Diagnostics  │  │
│  └──────────────────────┘  │ • Warm-Start + LNS   │  └────────────────────┘  │
│                            └──────────────────────┘  ┌────────────────────┐  │
│                                                      │ greedy_solver.py   │  │
│                                                      └────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. End-to-End Request-Response Trace: Clicking a Seated Guest & Running a Counterfactual

1. **Guest Click (`SeatingCanvas.jsx` / `Phase2Workspace.jsx`)**:
   - User clicks Guest `#101` seated at Table `1`.
   - React sets `explainedGuestId = 101`, opening `GuestExplainDrawer.jsx`.
2. **`POST /api/explain/guest`**:
   - Payload carries `{ problem, assignments, guest_id: 101, solver_name, solver_status, mode }`.
   - `backend/app.py` deserialises `SeatingProblem.from_dict(req.problem)` and calls `explain_guest_seat(...)` in `explainer.py`.
   - If `seat_explanation.relocated` is `True`, `backend/app.py` also invokes `explain_relocated_guest(...)`, which runs a bounded stay-put counterfactual (`forced_assignments={101: previous_table}`).
   - Frontend renders verified hard constraints, accommodated friendships, avoided dislikes, and relocation necessity.
3. **Counterfactual Query (`POST /api/explain/alternative`)**:
   - Organiser selects `Table 3` and clicks **Simulate Table**.
   - `explain_alternative_table()` checks immutable local hard blockers, evaluates 0-displacement direct seating if open space exists, then clones `isolated_problem = copy.deepcopy(problem)` and executes `solve_cpsat(..., forced_assignments={101: 3}, time_limit_seconds=3.5)`.
   - Returns deterministic classification (`FEASIBLE_WORSE_OBJECTIVE`, `EQUALLY_GOOD_ALTERNATIVE`, `INVALID_HARD_CONSTRAINT`, etc.), exact $\Delta$ metrics, displaced guest list, and optimality caveats — leaving the live seating plan completely untouched.

---

## 3. Verified Phase 4A Scalability Benchmarks (20 to 400 Guests)

Measured via `.venv/bin/python benchmarks/run_phase4a_benchmarks.py` (`benchmarks/phase4a_results.json`, 6.0 s CP-SAT time limit):

| Guests | Tables | Sparse Edges / Max Dense | CP-SAT Vars (No Graph → With Graph) | Greedy Time | Greedy Penalty (Rel Score) | CP-SAT Time | CP-SAT Status | CP-SAT Penalty (Rel Score) | Family Splits (Greedy vs CP-SAT) |
|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| **20** | 3×8 | `17 / 190` | `74 → 91` (+17) | `0.34 ms` | `484` (`+20`) | `9.90 ms` | `OPTIMAL` | `246` (`+58`) | `4` vs **`2`** |
| **50** | 6×10 | `39 / 1,225` | `387 → 426` (+39) | `0.80 ms` | `1,444` (`+26`) | `123.20 ms` | `OPTIMAL` | `172` (`+48`) | `13` vs **`0`** |
| **100** | 11×10 | `79 / 4,950` | `1,420 → 1,499` (+79) | `2.08 ms` | `3,116` (`+42`) | `6,072.11 ms` | `FEASIBLE` | `402` (`+106`) | `28` vs **`0`** |
| **200** | 22×10 | `134 / 19,900` | `5,452 → 5,586` (+134) | `4.15 ms` | `5,412` (`+50`) | `6,090.73 ms` | `FEASIBLE` | `510` (`+152`) | `48` vs **`0`** |
| **400** | 44×10 | `244 / 79,800` | `21,815 → 22,059` (+244) | `11.53 ms` | `10,416` (`+52`) | `6,511.45 ms` | `FEASIBLE` | `880` (`+288`) | `93` vs **`0`** |

### Dynamic Reallocation at 400 Guests (+5 Unexpected Arrivals, `lexicographic` mode)
- **CP-SAT**: Proven `OPTIMAL` in **`580.15 ms`**, **`0` existing guests relocated (`400/400` retained)**, relationship score preserved (`+236 → +236`), total penalty `1,082`.
- **State-Aware Greedy**: `3` existing guests relocated, total penalty `1,982`.

---

## 4. AWS Deployment Implications

1. **Stateless Explanation & Graph Endpoints**: `/api/relationships/*`, `/api/explain/guest`, and `/api/explain/alternative` are **100% stateless** (accepting self-contained JSON payloads), making them horizontally scalable across concurrent AWS Lambda container instances behind Amazon API Gateway without shared memory.
2. **Container Packaging**: `ortools` includes native C++ shared libraries (`libortools`), requiring **AWS Lambda Container Image (ECR)** (`python:3.12-slim` + `mangum` ASGI adapter, `3008–4096 MB` RAM for 4 vCPU threads, `30 s` API timeout) rather than a 250 MB unzipped Lambda ZIP archive.
3. **Bounded Counterfactual Latency**: `time_limit_seconds` on `/api/explain/alternative` is capped (`default 3.0s`, `max 30.0s`) so interactive UI explanations remain well inside API Gateway's 29-second synchronous timeout.

---

## 5. Generalised Event Platform & Strategy Architecture

Shunya separates event configuration, resource models, typed constraints, and solver execution from the 7 deterministic developer benchmarks so **one unified optimisation engine** solves arbitrary weddings, receptions, conferences, corporate galas, and custom events:

1. **Typed Event & Constraint Schema (`src/shaadi_solver/constraints.py`)**:
   - `EventConfig` captures `event_name`, `event_type` (`wedding`, `reception`, `conference`, `corporate_event`, `custom`), `default_table_capacity`, `reserved_seats_default`, and `optimisation_mode` (`weighted` vs `lexicographic`).
   - `ConstraintConfig` and `CONSTRAINT_CATALOG` declare 17 typed rules with hard constraints (`unique_allocation`, `table_capacity`, `wheelchair_accessibility`, `mandatory_separation`, `mandatory_grouping`, `table_availability`, `locked_assignments`, `reserved_seats`, `grandparent_comfort`, `cancelled_excluded`) cleanly separated from soft objective preferences.
2. **Generalised Domain Models (`src/shaadi_solver/models.py`)**:
   - `Guest` supports overlapping `social_groups`, `age_category`, `accessibility_needs`, `comfort_preferences`, tiered `vip_priority`, mandatory companions (`must_sit_with`), `conflicts`, `previous_table`, `locked`, and `arrival_status`.
   - `Table` supports variable `capacity`, `reserved_seats` (hard capacity buffer), `facilities` (`heater`, `draught_free`, `fan`, `shade`, `quiet`), `zone`, `(x, y)` coordinates, and `landmark_distances`.
3. **Solver Strategy Pattern (`src/shaadi_solver/strategies.py`)**:
   - `SolverStrategy` Protocol (`GreedyStrategy`, `CpsatStrategy`) routed through `run_optimisation()` guarantees that both Greedy and CP-SAT consume the exact same `SeatingProblem`, enforce identical `ConstraintConfig`, and return identically scored `ScoreBreakdown` + independent `validate_hard_constraints()` outputs.
4. **Platform Endpoints (`backend/app.py`) & UI Separation**:
   - Main **Event Planning** uses `GET /api/platform/schema`, `POST /api/events/create`, and `POST /api/events/solve`.
   - **Developer Mode · Lab** (`DeveloperLabPanel.jsx`) isolates the 7 Phase 1 deterministic regression fixtures, custom test fixtures, and measured benchmark reports (`GET /api/benchmarks/report`).
   - Trade-off: keeping single-process FastAPI + pure-Python dataclasses/strategies avoids microservice overhead while keeping every solver & explanation call stateless for AWS Lambda container deployment.
