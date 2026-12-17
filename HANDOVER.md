# Team Handover — Shunya (Shaadi Seating Solver)

**Branch:** `feat/phase2-dynamic-reallocation` (do **not** push directly to `main`; open a PR after review)
**Status:** Phase 1 preserved (19/19 tests) · Phase 2 implemented & verified (14/14 new tests, 33/33 total)

---

## 1. Current State Summary

All core Phase 2 requirements are implemented locally and verified:
- Extended data models (`cancelled`, `is_new`, `guests_retained`, CP-SAT `objective_value`, `objective_bound`, `optimality_gap`, `movement_stage_status`, `proven_minimum_movement`).
- 7 hard constraints enforced and independently checked by `validate_hard_constraints(..., include_phase2=True)`.
- Both **weighted** and **two-stage lexicographic (minimum-disruption)** CP-SAT modes + state-aware Greedy baseline.
- Atomic, idempotent `ReallocationService` with copy-on-write candidate mutation, independent commit gate, rollback on failure, and unresolved-event tracking.
- Multi-run scalability benchmarks (`10` to `400` guests, 44×10 tables, +1/+5/+20 arrivals, cancellations, table outages).
- Minimal Phase 1 / Phase 2 tabbed UI built cleanly into `frontend/dist/`.

---

## 2. Modified & Added Files on This Branch

### Modified
- `src/shaadi_solver/models.py` — Added `cancelled`, `is_new`, `active_guests()`, `cancelled_guests()`, `ScoreBreakdown.guests_retained`, and CP-SAT bound/gap/stage fields on `SeatingSolution`.
- `src/shaadi_solver/validator.py` — Updated `validate_and_diagnose` & `evaluate_solution` for active vs. cancelled guests and `guests_retained`; extended `validate_hard_constraints(..., include_phase2=True)` with `locked_seating`, `table_availability`, and `cancelled_excluded`.
- `src/shaadi_solver/greedy_solver.py` — State-aware active-guest ordering (prioritising valid `previous_table` retention) and `objective_value` reporting.
- `src/shaadi_solver/cpsat_solver.py` — Added `mode="weighted" | "lexicographic"` (two-stage with warm-start hints), LP lower-bound cut `sum(y) >= 1`, `objective_bound`, `optimality_gap`, and strict `proven_minimum_movement` reporting.
- `src/shaadi_solver/generator.py` — Updated default generated weights to Phase 2 defaults (`100 / 50 / 200`).
- `src/shaadi_solver/__init__.py` — Exported `ReallocationService`, `ReallocationEvent`, `ReallocationResult`, `SeatingSession`, `PHASE2_DEFAULT_WEIGHTS`.
- `backend/app.py` — Added `/api/phase2/scenarios`, `/api/phase2/session/init`, `/api/phase2/session/{session_id}/event`, `/api/phase2/session/{session_id}/reset` (all Phase 1 routes untouched).
- `frontend/src/api.js` — Added Phase 2 API client functions.
- `frontend/src/App.jsx` — Added minimal `Phase 1 | Phase 2` header tab switch preserving Phase 1 UI verbatim.
- `README.md` — Updated with Phase 2 features, commands, and layout.

### Added
- `src/shaadi_solver/reallocation.py` — Modular dynamic reallocation service with idempotency, atomic commit, and rollback.
- `tests/test_phase2.py` — 14 deterministic Phase 2 tests covering all required reallocation, rollback, idempotency, and optimality cases.
- `benchmarks/run_benchmarks.py` & `benchmarks/phase2_results.json` — Reproducible multi-run scalability benchmark harness and measured output.
- `frontend/src/components/Phase2Workspace.jsx` — Minimal Phase 2 dynamic testing UI with Before/After views, event controls, 7-constraint validation, and comparison table.
- `docs/phase2_architecture.md` — Phase 2 architecture, weighted vs. lexicographic formulation, system design notes, benchmark results, and known limitations.
- `HANDOVER.md` — This team handover document.

---

## 3. Phase 2 API Contracts

All Phase 1 endpoints (`/api/phase1/*`) remain backward-compatible and unchanged.

### `GET /api/phase2/scenarios`
Returns `{ "default_weights": { "family_split": 100, "elderly_no_heater": 50, "guest_movement": 200 }, "scenarios": [...] }` (20, 50, 100, and 400-guest deterministic scenarios).

### `POST /api/phase2/session/init`
- **Request:** `{ "scenario_id": "p2_small_20", "mode": "lexicographic", "time_limit_seconds": 10.0 }` (or pass `"problem": {...}` instead of `scenario_id`).
- **Response (`200`):** `{ "session_id", "problem", "assignments", "greedy", "cpsat", "unresolved_events": [] }`. Returns `422` if the initial problem has no valid solution.

### `POST /api/phase2/session/{session_id}/event`
- **Request:**
  ```json
  {
    "event_id": "optional-client-idempotency-key",
    "event_type": "add_guests | cancel_guest | set_table_availability | add_table | set_guest_lock | update_weights | reoptimise",
    "payload": {},
    "mode": "lexicographic | weighted",
    "time_limit_seconds": 10.0
  }
  ```
- **Response (`200`):**
  ```json
  {
    "session_id": "sess-...",
    "event_id": "evt-...",
    "event_type": "add_guests",
    "committed": true,
    "idempotent_replay": false,
    "rolled_back": false,
    "preserved_plan_valid_for_requested_change": true,
    "message": "...",
    "before_assignments": {"101": 1},
    "after_assignments": {"101": 1},
    "problem": {},
    "greedy": {},
    "cpsat": {},
    "added_guest_ids": [],
    "relocated_guest_ids": [],
    "retained_guest_ids": [],
    "diagnostics": [],
    "unresolved_events": []
  }
  ```

### `POST /api/phase2/session/{session_id}/reset`
- **Request:** `{ "mode": "lexicographic", "time_limit_seconds": 10.0 }`
- **Response (`200`):** Restores the session cleanly to its initial committed arrangement and clears event/unresolved logs.

---

## 4. Next Steps for the Next Developer Slot (Phase 3 Readiness)

1. **Review & Merge PR:** Open a PR from `feat/phase2-dynamic-reallocation` into `main` after verifying `.venv/bin/pytest -v` and UI manually on `http://127.0.0.1:8000`.
2. **AWS Lambda Container Packaging (Phase 3):** Package `src/shaadi_solver/` + `backend/app.py` with Mangum in a `Dockerfile` (since `ortools` bundles native C++ shared libraries that exceed standard Lambda zip limits).
3. **Optional Persistence Adapter (Phase 3):** Replace the in-memory `ReallocationService._sessions` dict with a thin repository interface backed by DynamoDB if multi-instance Lambda state persistence is needed.
4. **Known Limitations to Keep in Mind:**
   - Sessions are currently stored in-memory (reset on server restart) — intentional for Phase 2 scope.
   - Initial 400-guest allocation from scratch (zero `previous_table` anchors) may return `FEASIBLE` with a non-zero gap within a 4s time limit, whereas dynamic reallocation on 400 guests (anchored by `previous_table`) converges to `OPTIMAL` in ~1s.
