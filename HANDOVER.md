# Team Handover Guide — Shaadi Seating Solver (Shunya)

Hey teammate! This file explains **what has been built so far**, **how to run it**, and **what to do next** — written in plain, simple English with zero confusing jargon.

---

## 1. Git Branch Rules (Read First!)

- **Current branch:** `feat/phase2-dynamic-reallocation`
- **Do NOT push directly to `main`!**
- All Phase 2 work is safely on this branch. When the team finishes reviewing it, open a Pull Request (PR) on GitHub to merge it into `main`.

---

## 2. What Does This Project Do? (In 30 Seconds)

Imagine an Indian wedding with up to **400 guests** and **44 tables (10 seats each)**:
- Some guests use **wheelchairs** (must sit at accessible tables).
- Some guests are **elderly** (prefer sitting near heaters).
- **Families** want to sit together at the same table.
- Some guests have **conflicts** (cannot sit at the same table).

We built **two algorithms** to solve seating and compare them:
1. **Greedy (Baseline):** Seats one guest at a time quickly. Fast, but often splits families or moves people unnecessarily.
2. **Google OR-Tools CP-SAT (Main Engine):** Solves the whole wedding together like a math puzzle to find the best possible valid seating.

---

## 3. What Was Done in Phase 1 vs. Phase 2

### Phase 1 (Already Working & Untouched)
- Basic static seating (assign everyone from scratch).
- 4 must-follow rules (hard constraints): 1 seat per guest, don't exceed table size, wheelchair users on accessible tables, conflicting guests separated.
- 2 preferences (soft constraints): keep families together, put elderly guests near heaters.
- 7 ready-made test scenarios and a clean **Phase 1** tab in the UI.

### Phase 2 (What Was Just Built on This Branch)
Handles **real-life last-minute wedding chaos** without disturbing everyone who is already seated:
- **3 new must-follow rules (now 7 hard constraints total):**
  1. **Locked guests** must stay at their same table.
  2. **Unavailable tables** (broken table, rain, etc.) cannot hold anyone.
  3. **Cancelled guests** must be removed from the seating plan completely.
- **Minimum guest movement:** When 1, 5, or 20 unexpected guests arrive, we try to seat them **without moving existing guests** (or moving as few people as possible).
  - **Two modes you can pick in the UI:**
    - **Lexicographic (Minimum Disruption First):** Step 1 finds the smallest possible number of people who must move. Step 2 improves family/heater comfort *without moving even 1 extra person*.
    - **Weighted (All-in-One Score):** Combines everything into one score (`family split = 100`, `elderly without heater = 50`, `moving an existing guest = 200`). Might move 1 person if it fixes 3 family splits.
- **Safety features built into the reallocation service:**
  - **Independent checker:** Before saving any new plan, a separate validator checks all 7 hard rules (`PASS` or `FAIL`).
  - **Automatic rollback (Undo on failure):** If a request is impossible (for example, adding 20 guests when only 4 seats are free, or disabling a table where a locked guest sits), the system **does not break the old seating plan**. It keeps the last valid plan safe AND warns you clearly that the new request failed.
  - **No double-adding (Idempotency):** Every event has an `event_id`. If the same button click or API request is sent twice by mistake, the backend ignores the duplicate instead of adding the same guest twice.
- **Scalability tests (10 to 400 guests):** We tested both solvers up to **400 guests across 44 tables**. On 400 guests, adding +1, +5, or +20 unexpected guests took **~0.9 to 1.3 seconds** with CP-SAT and moved **0 existing guests**!
- **New Phase 2 tab in the website:** Click **Phase 2** at the top of the page to see Before vs. After tables, add unexpected guests, lock seats, cancel guests, mark tables unavailable, and compare Greedy vs. CP-SAT live.

---

## 4. How to Run Everything Locally (Copy-Paste Commands)

Make sure you are inside the project folder (`Shunyan`):

### Run the Website (Backend + UI together)
```bash
.venv/bin/uvicorn backend.app:app --port 8000
```
Then open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in your browser!
- Use the **Phase 1** tab for basic static tests.
- Use the **Phase 2** tab for dynamic arrivals, cancellations, locks, and offline tables.

### If You Edit Any React Frontend Code
Rebuild the UI so port `8000` shows your changes (or run the dev server):
```bash
# Option A: Rebuild once for port 8000
npm --prefix frontend run build

# Option B: Live auto-reload on http://127.0.0.1:5173 (keep uvicorn running on 8000 too)
npm --prefix frontend run dev
```

### Run All 33 Automated Tests
```bash
.venv/bin/pytest -v
```
*(All 33 tests should show `PASSED` in ~1.5 seconds.)*

### Run the 10–400 Guest Speed Benchmarks
```bash
.venv/bin/python benchmarks/run_benchmarks.py --runs 3 --time-limit 4.0
```
*(Saves fresh results to `benchmarks/phase2_results.json`.)*

---

## 5. Simple Map of Files Changed or Added in Phase 2

### Python Brain (`src/shaadi_solver/`)
- `models.py` — Data blueprints for `Guest`, `Table`, `SeatingProblem`, and `SeatingSolution`. Added `cancelled`, `is_new`, `guests_retained`, and CP-SAT score/gap info.
- `validator.py` — The "referee" that checks solver answers independently (`PASS`/`FAIL` for all 7 rules) and calculates penalty scores.
- `greedy_solver.py` — Updated Greedy so it tries to keep already-seated guests at their old table before seating new arrivals.
- `cpsat_solver.py` — Updated CP-SAT to support both `weighted` and `lexicographic` (2-step minimum movement) modes, plus accurate optimality gap reporting.
- `reallocation.py` *(NEW)* — The traffic controller for Phase 2 events (add guests, cancel, lock, disable table, add table). Handles duplicate-event protection, validation, saving, and rollback on failure.
- `generator.py` — Creates fake realistic wedding datasets (10 to 400 guests) with fixed random seeds so everyone gets the same test results.

### Web Server (`backend/`)
- `app.py` — FastAPI server. Kept all Phase 1 URLs working and added 4 new Phase 2 URLs (listed below).

### Website UI (`frontend/`)
- `src/App.jsx` — Added the **Phase 1 | Phase 2** switcher at the top. Phase 1 screen is untouched.
- `src/components/Phase2Workspace.jsx` *(NEW)* — The Phase 2 screen with Before/After tables, colour-coded seats (Green = stayed, Blue = new, Amber = moved, Lock = locked, Grey = offline table), and comparison table.
- `src/api.js` — Helper functions that send requests from React to FastAPI.

### Tests, Benchmarks & Docs
- `tests/test_phase2.py` *(NEW)* — 14 automated tests checking arrivals, cancellations, locks, table outages, rollbacks, duplicate events, and minimum movement.
- `benchmarks/run_benchmarks.py` *(NEW)* — Script that times Greedy vs. CP-SAT from 10 up to 400 guests.
- `docs/phase2_architecture.md` *(NEW)* — Detailed architecture diagram, math formulas, system design notes, and measured benchmark tables.
- `README.md` — Updated project overview and commands.

---

## 6. Phase 2 API Endpoints (Simple Cheat Sheet)

All Phase 1 endpoints (`/api/phase1/*`) still work exactly as before.

1. **Get ready-made wedding scenarios (20, 50, 100, 400 guests):**
   - `GET /api/phase2/scenarios`
2. **Start a seating session (creates the first valid seating plan):**
   - `POST /api/phase2/session/init`
   - Body: `{"scenario_id": "p2_small_20", "mode": "lexicographic", "time_limit_seconds": 8.0}`
   - Gives back a `session_id` + the initial seating plan.
3. **Send a live wedding event (arrive, cancel, lock, disable table, add table):**
   - `POST /api/phase2/session/{session_id}/event`
   - Example body (add 5 unexpected guests):
     ```json
     {
       "event_id": "click-001",
       "event_type": "add_guests",
       "payload": { "count": 5 },
       "mode": "lexicographic"
     }
     ```
   - Supported `event_type` values:
     - `"add_guests"` (`{"count": 5}` or `{"guests": [...]}`)
     - `"cancel_guest"` (`{"guest_id": 101}`)
     - `"set_guest_lock"` (`{"guest_id": 101, "locked": true}`)
     - `"set_table_availability"` (`{"table_id": 3, "available": false}`)
     - `"add_table"` (`{"capacity": 10, "near_heater": true, "accessible": true}`)
     - `"update_weights"` (`{"family_split": 100, "elderly_no_heater": 50, "guest_movement": 200}`)
     - `"reoptimise"` (`{}`)
   - Look at `committed` (`true`/`false`) and `rolled_back` (`true`/`false`) in the response to know if the change succeeded!
4. **Reset back to the starting seating plan:**
   - `POST /api/phase2/session/{session_id}/reset`

---

## 7. Good Things to Know (Current Limitations)

- **Sessions reset if you restart the server:** Right now active sessions are kept in Python memory (no database yet). That is completely normal for Phase 2.
- **400 guests from scratch takes a few seconds:** Solving 400 guests from zero with a 4-second cap stops at `FEASIBLE` (still gets penalty `150` vs. Greedy's `8900`!). Once seated, dynamic updates on 400 guests finish in **~1 second** with proven `OPTIMAL`.
- **Greedy is only a baseline:** If Greedy fails or moves extra people, don't assume the wedding is impossible — check CP-SAT.

---

## 8. Checklist for the Next Developer (What To Do Next)

1. Pull this branch (`git checkout feat/phase2-dynamic-reallocation`).
2. Run `.venv/bin/pytest -v` to confirm all 33 tests pass on your machine.
3. Start the server (`.venv/bin/uvicorn backend.app:app --port 8000`) and play with the **Phase 2** tab at `http://127.0.0.1:8000`.
4. Open a Pull Request on GitHub from `feat/phase2-dynamic-reallocation` → `main` once the team reviews it.
5. **For Phase 3 (AWS Deployment):** Package the Python solver + FastAPI into a Docker container for AWS Lambda (needed because `ortools` uses native C++ libraries), connect API Gateway, and optionally save sessions in DynamoDB if needed across multiple Lambda instances.
