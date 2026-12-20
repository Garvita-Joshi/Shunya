# Shunya — Shaadi Seating Solver

An intelligent, explainable **resource allocation, constraint optimisation, and dynamic reallocation engine** for Indian weddings (built for Amazon Winter Hacks). Combines **Google OR-Tools CP-SAT**, a **state-aware Greedy** baseline, a **sparse weighted Social Relationship Graph**, a **Rule-Based WHY & Counterfactual Explanation Engine**, an **independent hard-constraint validator**, **FastAPI**, and a **Jaipur Pink City React + Tailwind CSS** studio.

---

## What's Implemented

### Generalised Event Seating Platform & Unified Engine
- **Unified Multi-Constraint Engine (`constraints.py`, `strategies.py`):** Handles arbitrary guest counts, variable table capacities, `reserved_seats` buffers, mandatory companions (`must_sit_with`), overlapping `social_groups`, accessibility bays, facilities (`heater`, `draught_free`, `fan`, `shade`), tiered `vip_priority`, conflicts, and weighted social bonds simultaneously across weddings, receptions, conferences, corporate events, and custom events using `SolverStrategy` (`GreedyStrategy`, `CpsatStrategy`).
- **Event Planning vs. Developer Mode Lab (`App.jsx`, `ConstraintConfigurator.jsx`, `DeveloperLabPanel.jsx`):** The main application starts with a parametric Event Configuration workflow + CSV/JSON upload instead of hardcoded toy scenario dropdowns, while all 7 deterministic regression fixtures and real measured scalability telemetry (`GET /api/benchmarks/report`) remain preserved inside **Developer Mode · Lab**.

### Phase 1 — Basic Constraint Optimisation & Algorithm Validation
- Compulsory hard constraints (unique allocation, physical seat-unit capacity, wheelchair accessibility & bays, grandparent warm & draught-free comfort, symmetric interpersonal conflicts) + soft preferences (family grouping, elderly heater comfort, warm preference).
- 7 deterministic test scenarios + independent per-constraint `PASS`/`FAIL` validator.

### Phase 2 — Dynamic Reallocation, Minimum Movement & Mega-Scale Support
- **Extended models & dynamic constraints:** `previous_table`, `locked`, `cancelled`, `is_new`, table `available`, and configurable weights (`family_split=100`, `elderly_no_heater=50`, `guest_movement=200`).
- **Weighted vs. Lexicographic CP-SAT + LNS:** Single-stage weighted optimisation, two-stage lexicographic minimum-disruption optimisation, and warm-started CP-SAT Large Neighborhood Search (scaling smoothly from 10 to 2,000+ guests).
- **Atomic, idempotent reallocation service (`reallocation.py`):** Copy-on-write candidate mutation, independent 7-constraint commit gate, automatic rollback on infeasibility/timeout, and event-ID idempotency.

### Phase 4A — Social Relationship Graph, WHY Engine & Counterfactual Simulator
- **Sparse Weighted Social Relationship Graph (`relationships.py`):** 9 relationship tiers (`immediate_family +10`, `close_friends +8`, `extended_family +6`, `colleagues +4`, `acquaintances +2`, `neutral 0`, `prefer_to_avoid -5`, `strong_dislike -10`, and hard `strict_conflict`), social circles (`RelationshipGroup`), canonical deduplication, and automatic anti-double-counting with `family_id`. Adds only **1 Boolean variable per active non-zero edge** (+244 variables on a 400-guest wedding vs. 3.5M in a dense model).
- **Explainable Seating Decisions (`explainer.py`):**
  - **"Why this seat?"**: Verified hard-constraint checks, family cohesion, accommodated social bonds, avoided dislikes, and honest epistemic notes (never fabricating internal CP-SAT branch traces).
  - **"Why was I moved?"**: Structural trigger detection at `previous_table` + stay-put counterfactual distinguishing `MATHEMATICALLY_MANDATORY_MOVE` from `OPTIMISATION_TRADEOFF_MOVE`.
  - **"Why not another table?" (Counterfactual Engine)**: Deep-copy isolated CP-SAT re-solve using `forced_assignments` (`x[i, T] == 1` without mutating `previous_table`), reporting exact $\Delta$ penalty, displaced guests, and non-optimal comparison caveats.
- **Interactive UI (`SocialGraphPanel.jsx` & `GuestExplainDrawer.jsx`):** Family-clustered SVG social network with search/filtering, live relationship editor, and click-any-guest WHY & Counterfactual side drawer.

---

## Quick Start

```bash
# 1. Start the FastAPI server (serves API + built React UI on http://127.0.0.1:8000)
.venv/bin/uvicorn backend.app:app --port 8000

# Optional: run React frontend with hot reload during development (proxies /api -> :8000)
npm --prefix frontend run dev

# Rebuild production frontend bundle after UI changes
npm --prefix frontend run build

# 2. Run all automated regression & generalised platform tests (57 tests)
.venv/bin/pytest -v

# 3. Run reproducible scalability benchmarks (20 to 400 guests)
.venv/bin/python benchmarks/run_phase4a_benchmarks.py
```

---

## Documentation

- Phase 1 scope & CP-SAT math: [docs/scope_and_cpsat_design.md](docs/scope_and_cpsat_design.md)
- Phase 2 dynamic reallocation & lexicographic math: [docs/phase2_architecture.md](docs/phase2_architecture.md)
- Phase 4A Social Relationship Graph design & sparse math: [docs/SOCIAL_GRAPH_DESIGN.md](docs/SOCIAL_GRAPH_DESIGN.md)
- Phase 4A Explainable WHY Engine architecture: [docs/EXPLAINABLE_OPTIMISATION.md](docs/EXPLAINABLE_OPTIMISATION.md)
- Phase 4A Counterfactual Optimisation Engine: [docs/COUNTERFACTUAL_ENGINE.md](docs/COUNTERFACTUAL_ENGINE.md)
- Phase 4B What-If Simulator & Infeasibility Core spec: [docs/WHAT_IF_SIMULATION.md](docs/WHAT_IF_SIMULATION.md)
- Extended System Architecture, Benchmarks & AWS notes: [docs/EXTENDED_SYSTEM_ARCHITECTURE.md](docs/EXTENDED_SYSTEM_ARCHITECTURE.md)
- Beginner-friendly team handover guide: [HANDOVER.md](HANDOVER.md)

---

## Distributed Backend Architecture (`feature/distributed-backend`)

Existing single-instance defaults (`SQLite`, `RUNTIME_BACKEND=local`, `QUEUE_BACKEND=local`, `REDIS_STRICT_MODE=false`) remain preserved for zero-dependency local and EC2 runs. Optional distributed components activate via environment flags.

### Existing vs. Upgraded Architecture

```mermaid
flowchart LR
    Client["React SPA / QR Scanner"] --> API["FastAPI API (Dockerfile.api)"]
    API --> PG["SQLite (default) or RDS PostgreSQL"]
    API --> Redis["Redis (Cache, Rate Limit, Idempotency, WS Pub/Sub)"]
    API --> DDB["DynamoDB Single-Table Runtime (optional) + S3 Overflow (>320KB)"]
    API --> SQS["AWS SQS Optimisation Queue"]
    SQS --> Worker["Independent Worker (Dockerfile.worker)"]
    SQS -. "maxReceiveCount=3" .-> DLQ["SQS Dead Letter Queue"]
    Worker --> DDB
    Worker --> PG
```

### Feature Flags & Configuration

Copy `.env.example` to `.env` (contains safe placeholders only):
- `DATABASE_URL`: SQLite default (`sqlite:///./data/shunya_saas.db`) or PostgreSQL (`postgresql+psycopg://...`) with `QueuePool`.
- `RUNTIME_BACKEND`: `local` (default) or `dynamodb` (single-table PK/SK, conditional OCC writes, TTL, zero scans, S3 overflow >320 KB).
- `QUEUE_BACKEND`: `local` (default ThreadPool) or `sqs` (decoupled SQS worker with visibility heartbeat, idempotent consumption, bounded retries, DLQ).
- `REDIS_URL` & `REDIS_STRICT_MODE`: Set `REDIS_STRICT_MODE=true` in multi-instance mode to fail closed (HTTP `503`) rather than falling back to isolated in-memory state.
- `LOG_JSON`: Set `true` for CloudWatch-compatible structured JSON logs with `X-Correlation-ID`.

### Local Distributed Stack (Docker Compose)

```bash
# Start Postgres 16, Redis 7, LocalStack (DynamoDB/SQS/S3), and API
docker compose up --build

# Include the independent SQS worker container
docker compose --profile distributed up --build
```

### SQLite → PostgreSQL Migration & Rollback

```bash
# 1. Dry-run inspection
python scripts/migrate_sqlite_to_postgres.py --sqlite-path data/shunya_saas.db --postgres-url "$DATABASE_URL" --dry-run

# 2. Backup SQLite, run Alembic migrations, copy rows in FK order, reset sequences, and validate row counts
python scripts/migrate_sqlite_to_postgres.py --sqlite-path data/shunya_saas.db --postgres-url "$DATABASE_URL"

# 3. Validate only
python scripts/migrate_sqlite_to_postgres.py --sqlite-path data/shunya_saas.db --postgres-url "$DATABASE_URL" --validate-only

# 4. Rollback using timestamped backup
python scripts/migrate_sqlite_to_postgres.py --rollback backups/<timestamp>.db --sqlite-path data/shunya_saas.db
```

### Health, Observability & QR Check-In APIs

- `GET /api/health/live` — Liveness probe returning `X-Correlation-ID`.
- `GET /api/health/ready` — Readiness probe checking DB, Redis, and optional DynamoDB (`200` or `503`).
- `POST /api/jobs/optimise` & `GET /api/jobs/{job_id}` — Async optimisation jobs via local or SQS backend with `Idempotency-Key` support.
- `POST /api/v1/ops/weddings/{wedding_id}/guests/{solver_guest_id}/qr-token` — Issue signed HMAC-SHA256 QR token (planner RBAC).
- `POST /api/v1/ops/weddings/{wedding_id}/checkin/qr` — Idempotent guest check-in with duplicate scan prevention, `OutboxEvent` persistence, and real-time WebSocket notification.
- `GET /api/v1/ops/weddings/{wedding_id}/checkins` — List wedding check-ins (tenant-isolated).

### Load Testing (Locust)

```bash
SHUNYA_AUTH_TOKEN="<jwt>" .venv/bin/locust -f tests/locustfile.py --host http://127.0.0.1:8000 --headless -u 10 -r 2 -t 30s
```

### Infrastructure as Code & CI/CD

- **CI (`.github/workflows/ci.yml`):** Automated `pytest` + Vite production build.
- **Manual Deploy (`.github/workflows/deploy.yml`):** `workflow_dispatch` placeholder documenting required AWS secrets & rollback procedure.
- **Terraform (`infra/terraform/`):** Blueprint for DynamoDB runtime table (TTL + PITR), S3 overflow bucket, SQS queue + DLQ, optional RDS PostgreSQL, and least-privilege IAM policy. **Not applied automatically.**
