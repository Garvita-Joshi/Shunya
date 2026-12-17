# Team Handover Guide — Shaadi Seating Solver (Shunya)

Hey teammate! This file explains **everything built so far**, **how to run and test it**, and **what comes next** — written in super simple, plain English so anyone can jump right in.

---

## 1. Git Branch Rules (Read First!)

- **Current branch:** `feat/phase4a-social-graph-why-engine`
- **`main` branch is untouched!** Do **NOT** push directly to `main`.
- When you are ready to merge, push this feature branch and open a Pull Request (PR) on GitHub into `main`.

---

## 2. What Does Shunya Do Now? (In Simple Words)

Think of Shunya in three layers:
1. **Phase 1 (First Seating Plan):** Put every guest at a valid table from scratch while keeping families together, seating elderly guests near heaters, putting wheelchair users at accessible tables, and separating conflicting guests.
2. **Phase 2 (Last-Minute Changes):** When unexpected guests arrive, someone cancels, a VIP seat is locked, or a table breaks during the wedding, fix the seating plan while **moving as few existing guests as possible** (with automatic undo/rollback if an impossible change is requested).
3. **Phase 4A (Social Graph + "WHY" Explanations — NEW!):**
   - **Social Relationship Graph:** Not just nuclear families anymore! Organisers can add friendships (`Close Friends +8`, `Colleagues +4`, `Extended Family +6`), dislikes (`Prefer to Avoid -5`, `Strong Dislike -10`), social circles (like *College Friends*), and hard conflicts (`Strict Conflict`). Both Greedy and CP-SAT use these weights!
   - **"Why this seat?" (WHY Engine):** Click **any seated guest** on the floor plan or table cards! A side panel opens explaining in plain English why that table works for them (hard rules passed, family & friends seated with them, dislikes avoided).
   - **"Why was I moved?":** If a guest had to move during Phase 2, Shunya runs a background math test to prove whether moving them was **100% unavoidable** (for example, their old table went offline) or an **optimisation trade-off** (moving 1 person saved a big family split).
   - **"Why not another table?" (Counterfactual Simulator):** Inside the guest panel, pick any other table (like `Table 3`) and click **Simulate Table**. Shunya tests putting that guest at Table 3 on a separate copy *without messing up your real seating plan* and tells you whether it's blocked by a hard rule, possible immediately, or how many other guests would have to shift!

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

### Run All 51 Automated Tests
```bash
.venv/bin/pytest -v
```
*(All 51 tests — Phase 1, Phase 2, 2000-guest scale, and Phase 4A — pass in ~10 seconds!)*

### Run the 20–400 Guest Social Graph Benchmarks
```bash
.venv/bin/python benchmarks/run_phase4a_benchmarks.py
```
*(Saves measured results to `benchmarks/phase4a_results.json`.)*

---

## 4. Simple Map of New & Updated Files in Phase 4A

### Python Backend (`src/shaadi_solver/` & `backend/`)
- `src/shaadi_solver/relationships.py` *(NEW)* — Stores friendships, dislikes, and social groups cleanly without duplicate links or double-counting people who are already in the same `family_id`.
- `src/shaadi_solver/explainer.py` *(NEW)* — The independent "WHY Engine" and "What-if Guest Moved to Table T" Counterfactual Simulator. Never touches or breaks your saved seating plan.
- `src/shaadi_solver/cpsat_solver.py` — Added smart relationship variables (only 1 extra math variable per friendship/dislike, so 400 guests stays super lightweight!) and `forced_assignments` for counterfactual simulations.
- `src/shaadi_solver/greedy_solver.py` & `validator.py` — Updated Greedy and the independent score calculator to use the exact same relationship rules as CP-SAT.
- `src/shaadi_solver/reallocation.py` — Phase 2 live sessions can now add/edit/remove relationships on the fly and track before/after relationship scores.
- `backend/app.py` — Added 5 new API routes (`/api/relationships/types`, `/api/relationships/graph`, `/api/relationships/demo-seed`, `/api/explain/guest`, `/api/explain/alternative`).

### Jaipur-Themed Frontend (`frontend/src/`)
- `components/SocialGraphPanel.jsx` *(NEW)* — Interactive circular social network (green = positive bonds, red = dislikes, dashed crimson = strict conflicts), search/family filter for big 400-guest weddings, form to add relationships/groups, and a **"Load Sample Social Ties"** button for quick demos.
- `components/GuestExplainDrawer.jsx` *(NEW)* — Slide-out panel on the right when you click any seated guest, with tabs for **Why this seat?**, **Why was I moved?**, and **Why not another table?**.
- `App.jsx`, `SeatingCanvas.jsx`, `ComparisonTable.jsx`, `Phase2Workspace.jsx` — Connected guest clicks, relationship scores, and the Jaipur Pink City theme (Image 9 Nimbu-Mirchi logo + Image 7 fixed background preserved).

### New Docs (`docs/`)
- `docs/SOCIAL_GRAPH_DESIGN.md` — How the sparse relationship graph & CP-SAT math work.
- `docs/EXPLAINABLE_OPTIMISATION.md` — How the WHY Engine gives honest, verified explanations.
- `docs/COUNTERFACTUAL_ENGINE.md` — How "Why not Table T?" tests alternative seats safely.
- `docs/WHAT_IF_SIMULATION.md` — Ready-to-build blueprint for Phase 4B (multi-mode What-If Simulator & Infeasibility Fix Suggestions).
- `docs/EXTENDED_SYSTEM_ARCHITECTURE.md` — Full architecture diagram, benchmark table (20–400 guests), and AWS Lambda Docker notes.

---

## 5. New Phase 4A API Cheat Sheet

1. `GET /api/relationships/types` — Lists all 9 relationship types and their default weights (`+10` down to `-10` + `strict_conflict`).
2. `POST /api/relationships/graph` — Send `{ "problem": ..., "assignments": ... }` to get graph nodes, edges, density stats, and live compatibility scores.
3. `POST /api/relationships/demo-seed` — Explicitly generates sample cross-family friendships & dislikes on a dataset for quick testing.
4. `POST /api/explain/guest` — Send `{ "problem": ..., "assignments": ..., "guest_id": 101 }` to get `"Why this seat?"` (plus `"Why was I moved?"` if relocated).
5. `POST /api/explain/alternative` — Send `{ "problem": ..., "assignments": ..., "guest_id": 101, "target_table_id": 3 }` to simulate forcing Guest 101 to Table 3 without changing saved state.

---

## 6. What the Next Teammate Should Build Next (Phase 4B)

1. Checkout `feat/phase4a-social-graph-why-engine` and run `.venv/bin/pytest -v` (51 passing tests).
2. Read `docs/WHAT_IF_SIMULATION.md`.
3. Build **Phase 4B**:
   - **What-If Scenario Simulator UI & endpoint:** Run *Minimum Disruption*, *Social Compatibility*, and *Balanced* modes side-by-side on a temporary copy, compare trade-offs, and let the organiser click **Apply Scenario** when happy.
   - **Verified Infeasibility Recommendations:** When CP-SAT says `INFEASIBLE`, test candidate fixes automatically (like *"Add 1 accessible table"* or *"Unlock Guest #104"*) before recommending them.
