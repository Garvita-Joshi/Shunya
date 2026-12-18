# Team Handover Guide — Shaadi Seating Solver (Shunya)

Concise guide to everything built in **Shunya** (Multi-Tenant Indian Wedding Planning & Smart Seating SaaS), how to run it locally, and what is verified.

---

## 1. Branch & Repository Status

- **Primary branch:** `main` (includes Phase 1–4A seating engine, Phase B public homepage, Phase C multi-tenant auth & RBAC, Phase D 5-role dashboards/support/notifications, and Phase E full wedding operations).
- **Protected Solver Core (Untouched by SaaS layer):** `src/shaadi_solver/cpsat_solver.py`, `src/shaadi_solver/greedy_solver.py`, and `src/shaadi_solver/reallocation.py`.

---

## 2. What Has Been Built (Short Summary)

1. **Seating Optimisation Engine (Phases 1–4A):**
   - Unified **Greedy Baseline** and **Google OR-Tools CP-SAT** engine with hard/soft constraints (table capacities, `reserved_seats` buffers, wheelchair bays, elderly/grandparent draught-free seating, `must_sit_with`, social graphs, and conflicts).
   - **Live-Event Reallocation (Phase 2)** with minimal guest movement, locks, and atomic rollback, plus **WHY Engine / Counterfactual Explainer (Phase 4A)** and **Auto-Rickshaw Seating Chatbot**.
   - Supports **50**, **400**, and **2,000+ guest** datasets, custom CSV/JSON dataset upload, and Developer Benchmark Lab.
2. **Jaipur-Themed Public Homepage (Phase B):**
   - Responsive public landing page (`/`) preserving Shunya's cream, burgundy, pink, and gold visual identity, routing into `/auth` without exposing internal workspaces or solver studios before login.
3. **Database, Authentication & RBAC (Phase C):**
   - **SQLAlchemy 2.x + Alembic** (`0001`, `0002`, `0003`) backed by SQLite (`data/shunya_saas.db` in dev, configurable via `DATABASE_URL`).
   - **Argon2id** password hashing, **HS256 JWT** access tokens + rotated **HttpOnly refresh cookies**, account lockouts, rate-limited HMAC-SHA256 **OTP** (`ConsoleOTPProvider` strictly gated to `APP_ENV=development`), password recovery, and strict backend tenant/wedding isolation (`403` cross-org/cross-wedding checks).
   - **5 Roles & Dedicated Login Methods:**
     - **Admin**: Email + Password (no public registration)
     - **Organisation**: Email + Password (public signup starts in `PENDING_APPROVAL` until Admin approves)
     - **Employee**: Globally unique `ORGCODE-0001` ID + Password (org-created)
     - **Bride / Groom**: Separate accounts via single-use invitation + Phone/Email OTP
     - **Relative / Guest**: Multi-wedding membership via individual wedding access code + Phone/Email OTP
4. **Role Dashboards, Support Tickets & Notifications (Phase D):**
   - Dedicated Jaipur-themed workspaces for **Admin**, **Organisation**, **Employee**, **Bride/Groom**, and privacy-safe multi-wedding **Guest** (`/dashboard/*`).
   - **Unified Support Ticket System** (`/api/v1/support/*`) across seating, catering, vendors, schedule, venue, invitation, and general categories with employee assignment and message history.
   - **Persisted Notifications** (`/api/v1/notifications/*`) surfaced in the header bell across roles.
5. **Complete Wedding Operations Management (Phase E):**
   - `/api/v1/ops/*` APIs & shared UI panel (`WeddingOperationsPanel.jsx`): wedding lifecycle state transitions & archival, venue management with capacity warnings, central calendar with overlap conflict detection, family groups, **400+ guest CSV bulk import** (preview + commit) & paginated filtering, per-function guest invitations & independent per-function RSVPs, extended task blocker tracking, vendor contracts, master/category **INR budgets & expenses** (strictly `403`/redacted for Employees & Guests), real DB-backed progress metrics, function-scoped CP-SAT/Greedy seating solves, and authorised CSV report exports.

---

## 3. How to Run Locally

Run from the repository root (`Shunya/`):

```powershell
# 1. Apply migrations & start FastAPI backend (port 8000)
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\uvicorn backend.app:app --reload --port 8000

# 2. Start React + Vite frontend (port 5173, proxies /api -> 8000)
npm --prefix frontend run dev

# 3. Rebuild frontend production bundle
npm --prefix frontend run build

# 4. Run full automated test suite (93 tests)
.\venv\Scripts\pytest -v
```

Open **[http://localhost:5173](http://localhost:5173)** for dev mode (or `http://127.0.0.1:8000` when serving built `frontend/dist/`).

---

## 4. Development Test Accounts (`APP_ENV=development` Only)

When running locally in development, `dev_seed.py` seeds sample accounts (`Use Test ID` button available on `/auth`):
- **Admin:** `admin@shunya.test` / password `12345`
- **Organisation:** `org@shunya.test` (code `RBE`) / password `12345`
- **Employee:** `RBE-0001` / password `12345`
- **Bride / Groom:** Returning `+919800001111` (Bride) / `+919800002222` (Groom), or test invites `RBEBR-TEST-0001` (`+919800004444`) & `RBEGR-TEST-0001` (`+919800005555`) -> live 6-digit OTP prints in the backend (`uvicorn`) terminal under `[SHUNYA DEV OTP]`.
- **Relative / Guest:** Returning `+919800003333` or test invite `RBEGU-TEST-0001` (`+919800003333`) -> live 6-digit OTP prints in the backend (`uvicorn`) terminal under `[SHUNYA DEV OTP]`.
