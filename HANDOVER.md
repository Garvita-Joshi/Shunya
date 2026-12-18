# Team Handover Guide — Shaadi Seating Solver (Shunya)

Hey teammate! This file explains **everything built so far**, **how to run and test it**, and **what comes next** — written in super simple, plain English so anyone can jump right in.

---

## 1. Git Branch Rules (Read First!)

- **Current branch:** `feat/phase4a-social-graph-why-engine`
- **`main` branch is untouched!** Do **NOT** push directly to `main`.
- When you are ready to merge, push this feature branch and open a Pull Request (PR) on GitHub into `main`.

---

## 2. What Does Shunya Do Now? (In Simple Words)

Think of Shunya as three tabs in one web app:
1. **Event Planning (Main App):** Create any real event (*wedding, reception, conference, corporate gala, or custom*), choose how many guests and tables you have, reserve host/VIP buffer seats (`reserved_seats`), mark people who **must** sit together (`must_sit_with`), add social circles (`social_groups`), and run both **Greedy** and **Google OR-Tools CP-SAT** through one unified engine.
   - **Social Relationship Graph:** Add friendships (`Close Friends +8`, `Colleagues +4`), dislikes (`Prefer to Avoid -5`), or strict conflicts.
   - **"Why this seat?" & "Why not Table T?" (WHY Engine):** Click any seated guest to see in plain English why they were placed there, why they moved during live changes, or what would happen if you shifted them to another table without changing your saved plan.
2. **Live-Event Reallocation (Dynamic Wedding Day Changes):** When unexpected guests walk in, someone cancels, a VIP seat is locked, or a table goes offline, Shunya updates the plan while **moving as few existing guests as possible** (and rolls back automatically if a rule becomes impossible).
3. **Developer Mode · Lab:** Keeps all 7 original deterministic test scenarios, custom test cases, validation checks, and real measured scalability benchmarks neatly separated from the main organiser workflow.

---

## 3. How to Run Everything Locally (Copy-Paste Commands)

Run these inside the project folder (`/Users/garvita16/Desktop/Shunyan`):

### Start the Live Website (Backend + Jaipur UI together)
```bash
.venv/bin/uvicorn backend.app:app --port 8000
```
Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in your browser!

### Rebuild Frontend If You Edit React Files
```bash
npm --prefix frontend run build
```

### Run All 57 Automated Tests
```bash
.venv/bin/pytest -v
```
*(All 57 tests — Phase 1, Phase 2, 2000-guest scale, Phase 4A, and the Generalised Platform suite — pass!)*

### Run the 20–400 Guest Social Graph Benchmarks
```bash
.venv/bin/python benchmarks/run_phase4a_benchmarks.py
```
*(Saves measured results to `benchmarks/phase4a_results.json`.)*

---

## 4. Simple Map of New & Updated Files in Phase 4A

### Python Backend (`src/shaadi_solver/` & `backend/`)
- `src/shaadi_solver/constraints.py` *(NEW)* — Holds all event types (`wedding`, `conference`, etc.), typed hard/soft constraint switches (`ConstraintConfig`), and event profiles.
- `src/shaadi_solver/strategies.py` *(NEW)* — Provides one clean `run_optimisation()` wrapper (`GreedyStrategy` & `CpsatStrategy`) so both solvers always receive the exact same rules and scoring.
- `src/shaadi_solver/models.py` — Supports `reserved_seats` buffers, mandatory companions (`must_sit_with`), overlapping `social_groups`, comfort requests (`fan`, `shade`), table `facilities`/`zone`, and tiered `vip_priority`.
- `src/shaadi_solver/relationships.py` — Stores friendships, dislikes, and social groups cleanly without duplicate links or double-counting people who are already in the same `family_id`.
- `src/shaadi_solver/explainer.py` — The independent "WHY Engine" and "What-if Guest Moved to Table T" Counterfactual Simulator. Never touches or breaks your saved seating plan.
- `src/shaadi_solver/cpsat_solver.py`, `greedy_solver.py`, `validator.py` — Enforces reserved seat buffers, mandatory `must_sit_with` companions, overlapping groups, facilities, and sparse relationship graph weights identically.
- `src/shaadi_solver/reallocation.py` — Phase 2 live sessions can add/edit/remove relationships on the fly and keep dynamic updates atomic and reversible.
- `backend/app.py` — Serves the platform schema (`/api/platform/schema`), parametric event creator (`/api/events/create`), unified solver (`/api/events/solve`), benchmark telemetry (`/api/benchmarks/report`), plus all Phase 1, Phase 2, and WHY Engine API routes.

### Jaipur-Themed Frontend (`frontend/src/`)
- `App.jsx` — Top switcher between **Event Planning**, **Live-Event Reallocation**, and **Developer Mode · Lab**, plus parametric event setup.
- `components/ConstraintConfigurator.jsx` *(NEW)* — Lets organisers toggle configurable hard rules, adjust preference weights, and pick weighted vs lexicographic mode.
- `components/DeveloperLabPanel.jsx` *(NEW)* — Keeps the 7 deterministic scenarios, custom test cases, validation panel, and measured scalability benchmark tables cleanly separated for engineering testing.
- `components/SocialGraphPanel.jsx` — Interactive circular social network, search/family filter, and relationship editor.
- `components/GuestExplainDrawer.jsx` — Slide-out panel on the right when you click any seated guest (**Why this seat?**, **Why was I moved?**, **Why not another table?**).
- `components/SeatingCanvas.jsx`, `ComparisonTable.jsx`, `InputEditor.jsx`, `Phase2Workspace.jsx` — Updated for reserved seat counts, table zones/facilities, social circles, `must_sit_with` pairs, and Jaipur styling.

### New Docs (`docs/`)
- `docs/SOCIAL_GRAPH_DESIGN.md` — How the sparse relationship graph & CP-SAT math work.
- `docs/EXPLAINABLE_OPTIMISATION.md` — How the WHY Engine gives honest, verified explanations.
- `docs/COUNTERFACTUAL_ENGINE.md` — How "Why not Table T?" tests alternative seats safely.
- `docs/WHAT_IF_SIMULATION.md` — Ready-to-build blueprint for Phase 4B (multi-mode What-If Simulator & Infeasibility Fix Suggestions).
- `docs/EXTENDED_SYSTEM_ARCHITECTURE.md` — Full architecture diagram, benchmark table (20–400 guests), and AWS Lambda Docker notes.

---

## 5. Generalised Platform & Phase 4A API Cheat Sheet

- `GET /api/platform/schema` — Returns supported event types, 17 typed constraint definitions, default weights, and social relationship tiers.
- `POST /api/events/create` — Creates either a mixed multi-constraint event or a blank editable event for any guest/table count.
- `POST /api/events/solve` — Solves any `SeatingProblem` via `GreedyStrategy`, `CpsatStrategy`, or both (`compare`) using the unified constraint engine.
- `GET /api/benchmarks/report` — Returns measured JSON benchmark data from `benchmarks/` for **Developer Mode · Lab**.
- `POST /api/relationships/graph` & `POST /api/relationships/demo-seed` — Inspect or seed sparse social ties on any event.
- `POST /api/explain/guest` & `POST /api/explain/alternative` — Run **"Why this seat?"**, **"Why was I moved?"**, and safe counterfactual **"Why not Table T?"** simulations.

---

## 6. What the Next Teammate Should Build Next (Phase 4B)

1. Checkout `feat/phase4a-social-graph-why-engine` and run `.venv/bin/pytest -v` (57 passing tests).
2. Read `docs/WHAT_IF_SIMULATION.md`.
3. Build **Phase 4B**:
   - **What-If Scenario Simulator UI & endpoint:** Run *Minimum Disruption*, *Social Compatibility*, and *Balanced* modes side-by-side on a temporary copy, compare trade-offs, and let the organiser click **Apply Scenario** when happy.
   - **Verified Infeasibility Recommendations:** When CP-SAT says `INFEASIBLE`, test candidate fixes automatically (like *"Add 1 accessible table"* or *"Unlock Guest #104"*) before recommending them.
