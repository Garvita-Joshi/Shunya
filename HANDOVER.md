# Team Handover Guide — Shaadi Seating Solver (Shunya)

Concise guide to everything built in **Shunya** (Multi-Tenant Indian Wedding Planning & Smart Seating SaaS), how to run it locally, and what is verified.

---

## 1. Branch & Repository Status

- **Primary branch:** `main` (Phase 1–4A seating engine, 2,000+ guest scalability, sparse Seating Diplomacy & Protocol Rules, Phase B Jaipur homepage, Phase C multi-tenant auth & RBAC + standalone couples, Phase D role dashboards/support/notifications, Phase E full wedding operations, and Couple/Guest comfort & VIP solver sync).
- **Automated test suite:** **108 pytest tests** across solver constraints, diplomacy rules, Phase 2 live reallocation, 400 & 2,000+ guest scale, Redis/WebSocket concurrency, RBAC security, standalone couples, and full wedding operations.

---

## 2. What Has Been Built

1. **Seating Optimisation Engine (Phases 1–4A + Mega-Scale + Diplomacy Rules):**
   - Unified **Greedy Baseline** (`src/shaadi_solver/greedy_solver.py`) and **Google OR-Tools CP-SAT** (`src/shaadi_solver/cpsat_solver.py`) engine with exact objective alignment verified by `src/shaadi_solver/validator.py`.
   - **Hard & Soft Constraints:** table capacities, `reserved_seats` buffers, wheelchair accessibility & physical wheelchair bays, strict grandparent warm + draught-free seating, `must_sit_with` mandatory groups, overlapping social circles, weighted relationship graphs, conflicts, and VIP stage proximity.
   - **5 Sparse Seating Diplomacy & Protocol Rules** (`DiplomacyRule` in `models.py`, `validator.py`, `cpsat_solver.py`, `greedy_solver.py`, `reallocation.py`, and `DiplomacyRulesPanel.jsx`):
     1. `must_sit_together` (e.g., bride's maternal family or selected businessmen at one table)
     2. `must_stay_separate` (disputing guests or families never share a table)
     3. `prefer_proximity` (two families/groups seated in nearby tables / same venue zone)
     4. `keep_distance` (sensitive groups separated into different venue zones)
     5. `vip_protocol` (front-row stage priority, priority venue zone, or pinned table)
     - Opt-in and sparse (zero mandatory profession tags required for regular guests), each configurable as **Hard (Strict)** or **Soft (Weighted)**, with pre-solve infeasibility diagnostics and live Phase 2 `upsert_diplomacy_rule` / `remove_diplomacy_rule` events.
   - **Mega-Scale Support (50, 400 & 2,000+ Guests):** Warm-start hints, presolve tuning, Large Neighborhood Search (LNS) CP-SAT polish, and venue-zone decomposition, plus paginated table views, compact zoomable SVG floor plans (`SeatingCanvas.jsx`), custom CSV/JSON upload, and ready-to-upload 2,000-guest sample files (`data/wedding_2000_full.json`, `data/wedding_2000_guests.csv`, `data/wedding_2000_tables.csv`).
   - **Live-Event Reallocation (Phase 2), WHY Engine & Auto-Rickshaw Copilot:** Minimal guest movement (weighted & two-stage lexicographic), seat locks, atomic rollback on infeasibility, counterfactual explanations, and live natural-language Auto-Rickshaw Seating Copilot.

2. **Jaipur-Themed Public Homepage (Phase B):**
   - Responsive public landing page (`/`) with unified **Enter Shunya** CTA routing cleanly to `/auth` (supporting both Sign In and Sign Up tabs) without exposing internal workspaces before login.

3. **Database, Authentication, RBAC & Standalone Couples (Phase C):**
   - **SQLAlchemy 2.x + Alembic** (`0001`, `0002`, `0003`) backed by SQLite (`data/shunya_saas.db` in dev, configurable via `DATABASE_URL`) with automatic idempotent startup column migration in `backend/core/bootstrap.py`.
   - **Argon2id** password hashing, **HS256 JWT** access tokens + rotated **HttpOnly refresh cookies**, account lockouts, password recovery, Redis-ready result caching/idempotency/WebSocket live updates (`backend/services/redis_runtime.py`), and strict tenant/wedding isolation (`403` cross-org/cross-wedding checks).
   - **4 Active Roles:**
     - **Organisation:** Email + Password (instant signup & workspace creation)
     - **Employee:** Globally unique `ORGCODE-0001` ID + Password (created & scoped by Organisation)
     - **Bride / Groom:** Supports BOTH **Organisation-Managed** weddings (via single-use invite code) AND **Standalone (Self-Managed) Couples** (`POST /api/v1/auth/couple/register`, personal workspace, partner invitation, full Seating Studio + CP-SAT solver, and full Operations access)
     - **Relative / Guest:** Multi-wedding membership via individual wedding access code + Password

4. **Role Dashboards, Guest Comfort/VIP Sync, Support & Notifications (Phase D):**
   - Dedicated Jaipur-themed workspaces for **Organisation**, **Employee**, **Bride/Groom** (including embedded visual `SeatingCanvas` floor plan), and privacy-safe multi-wedding **Guest** (pre-event & WebSocket live seating view).
   - **Guest Accessibility, Warmth & VIP Controls:**
     - Bride/Groom can set `wheelchair`, `elderly`, `grandparent` (warm + draught-free), `prefers_warm`, and `vip` flags directly when adding guests or via one-click toggle pills on every guest row (`POST` / `PATCH /api/v1/couple/weddings/{id}/guests`), and pick guests from a roster dropdown in Seating Preferences.
     - Guests/Relatives can self-report wheelchair and warm/elderly comfort requests (`POST /api/v1/guest/weddings/{id}/seating-preference`); once applied (`PATCH /api/v1/org/seating-preferences/{id}`), both Couple-set flags and applied Guest requests automatically sync into `wedding.problem_json` and the CP-SAT solver.
   - **Unified Support Tickets** (`/api/v1/support/*`) and **Persisted Notifications** (`/api/v1/notifications/*`) in the header bell across roles.

5. **Complete Wedding Operations Management (Phase E):**
   - `/api/v1/ops/*` APIs & shared UI (`WeddingOperationsPanel.jsx`): wedding lifecycle transitions & archival, venue management with capacity warnings, central calendar with overlap conflict detection, family groups, **400+ guest CSV bulk import** (preview + commit) & paginated filtering, per-function guest invitations & independent per-function RSVPs, task blocker tracking, vendor contracts, master/category **INR budgets & expenses** (strictly `403`/redacted for Employees & Guests), DB-backed progress metrics, function-scoped CP-SAT/Greedy seating solves, and CSV report exports.

---

## 3. How to Run Locally

Run from the repository root (`Shunya/`):

```powershell
# 1. Apply migrations & start FastAPI backend (port 8000)
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\uvicorn.exe backend.app:app --reload --port 8000

# 2. Start React + Vite frontend (port 5173, proxies /api -> 8000)
npm --prefix frontend run dev

# 3. Rebuild frontend production bundle (served by FastAPI on port 8000)
npm --prefix frontend run build

# 4. Run full automated test suite (108 tests)
.venv\Scripts\pytest.exe -v
```

Open **[http://localhost:5173](http://localhost:5173)** for dev mode, or **[http://127.0.0.1:8000](http://127.0.0.1:8000)** when serving the built `frontend/dist/` bundle directly from FastAPI.

---

## 4. Development Test Accounts (`APP_ENV=development` Only)

When running locally in development, `backend/services/dev_seed.py` seeds sample accounts (quick-fill available on `/auth`; all dev passwords are `12345`):

- **Organisation:** `org@shunya.test` (org code `RBE`) / password `12345`
- **Employee:** `RBE-0001` (or `employee@shunya.test`) / password `12345`
- **Bride (Org-Managed):** `bride@shunya.test` or `+919800001111` / password `12345` (invite code `RBEBR-TEST-0001`)
- **Groom (Org-Managed):** `groom@shunya.test` or `+919800002222` / password `12345` (invite code `RBEGR-TEST-0001`)
- **Relative / Guest:** `guest@shunya.test` or `+919800003333` / password `12345` (invite code `RBEGU-TEST-0001`)
- **Standalone Couple:** Register directly on `/auth` → **Bride / Groom → Self-Managed Wedding (No Organiser)** to create an independent self-managed wedding with full Seating Studio & Operations access.
