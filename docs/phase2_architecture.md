# Phase 2 Architecture, Mathematical Formulation & System Design

## 1. High-Level Architecture

```text
+-----------------------------------------------------------------------+
|              React + Tailwind Minimal Dashboard (SPA)                 |
|  [Phase 1 Tab: Static CSP Tests]   [Phase 2 Tab: Dynamic Reallocation]|
+-----------------------------+-----------------------------------------+
                              | HTTP JSON (/api/phase1/* , /api/phase2/*)
                              v
+-----------------------------------------------------------------------+
|                       FastAPI Layer (backend/app.py)                  |
|  Request validation (Pydantic) · Routing · Session lifecycle API      |
+-----------------------------+-----------------------------------------+
                              |
                              v
+-----------------------------------------------------------------------+
|           Dynamic Reallocation Service (reallocation.py)              |
|  1. Idempotency check (applied_events ledger)                         |
|  2. Copy-on-write candidate mutation + previous_table snapshot        |
|  3. Duplicate guest ID guard                                          |
|  4. Dual execution: State-Aware Greedy + CP-SAT                       |
|  5. Independent 7-constraint commit gate -> Atomic commit OR Rollback |
+------------------+----------------------------------+-----------------+
                   |                                  |
                   v                                  v
+------------------------------------+  +-------------------------------+
| State-Aware Greedy Baseline        |  | Google OR-Tools CP-SAT Solver |
| (greedy_solver.py)                 |  | (cpsat_solver.py)             |
| - Locked -> Wheelchair -> Retained |  | - Mode A: Weighted objective  |
| - Fast heuristic (~0.1–10 ms)      |  | - Mode B: Two-stage Lexico    |
+------------------+-----------------+  +---------------+---------------+
                   |                                    |
                   +-----------------+------------------+
                                     v
+-----------------------------------------------------------------------+
|           Independent Validator & Scorer (validator.py)               |
|  Verifies all 7 hard constraints independently + exact soft penalties |
+-----------------------------------------------------------------------+
```

---

## 2. Mathematical Formulation (Phase 2)

Let $G_{\text{active}} = \{i \in G : \text{cancelled}_i = \text{false}\}$, $G_{\text{cancelled}} = G \setminus G_{\text{active}}$, $T_{\text{avail}} = \{j \in T : \text{available}_j = \text{true}\}$, and $\mathcal{F} = \{F : |F \cap G_{\text{active}}| \ge 2\}$.

### Decision Variables
- **Seat assignment:** For each $i \in G_{\text{active}}$ and each eligible table $j \in E(i) = \{j \in T_{\text{avail}} : \neg\text{wheelchair}_i \lor \text{accessible}_j\}$:
  $$x_{i,j} \in \{0, 1\}$$
  Cancelled guests, unavailable tables, and inaccessible tables for wheelchair users receive **no variables**, structurally enforcing H3, H5, and H7.
- **Family-at-table indicator & non-negative split variable:** For each family $F \in \mathcal{F}$:
  $$y_{F,j} \in \{0, 1\}, \qquad s_F \in \{0, 1, \dots, |T_{\text{avail}}| - 1\}$$
  $$x_{i,j} \le y_{F,j} \;\;\forall i \in F,\;\forall j \in E(i), \qquad s_F \ge \sum_{j} y_{F,j} - 1$$
  *(Using an explicit non-negative `IntVar` $s_F \ge 0$ guarantees CP-SAT's domain lower bound is always $\ge 0$ instead of negative trivial bounds on 400-guest problems.)*

### Hard Constraints (7 Compulsory Rules)
1. **Unique allocation (H1):** $\sum_{j \in E(i)} x_{i,j} = 1 \;\;\forall i \in G_{\text{active}}$
2. **Table capacity (H2):** $\sum_{i : j \in E(i)} x_{i,j} \le C_j \;\;\forall j \in T_{\text{avail}}$
3. **Wheelchair accessibility (H3):** $j \notin E(i)$ when $\text{wheelchair}_i \land \neg\text{accessible}_j$
4. **Guest conflicts (H4):** $x_{a,j} + x_{b,j} \le 1 \;\;\forall \{a,b\} \in \text{Conflicts}(G_{\text{active}}),\; \forall j$
5. **Table availability (H5):** $j \notin E(i)$ whenever $\neg\text{available}_j$
6. **Locked seating (H6):** $x_{i,\text{prev}_i} = 1 \;\;\forall i \in G_{\text{active}} \text{ with } \text{locked}_i = \text{true}$
7. **Cancelled exclusion (H7):** $i \notin \text{dom}(\text{assignments}) \;\;\forall i \in G_{\text{cancelled}}$

### Soft Objectives & Movement Definition
Let $P = \{i \in G_{\text{active}} : \text{prev}_i \neq \text{null}\}$ be previously seated active guests. New arrivals ($\text{prev}_i = \text{null}$) and cancelled guests are **never** counted as relocated. Movement is computed strictly on **table IDs** ($\text{table}_i \neq \text{prev}_i$), never visual seat coordinates:

$$M(x) = \sum_{i \in P} \begin{cases} 1 - x_{i,\text{prev}_i} & \text{if } \text{prev}_i \in E(i) \\ 1 & \text{otherwise (e.g., previous table unavailable)} \end{cases}$$

$$Q(x) = w_{\text{family}} \sum_{F \in \mathcal{F}} s_F + w_{\text{elderly}} \sum_{i \in G_{\text{elderly}}} \sum_{\substack{j \in E(i) \\ \neg\text{heater}_j}} x_{i,j}$$

Default Phase 2 configurable weights: $w_{\text{family}} = 100$, $w_{\text{elderly}} = 50$, $w_{\text{move}} = 200$.

---

## 3. Weighted vs. Lexicographic Optimisation

| Dimension | Weighted Optimisation (`mode="weighted"`) | Lexicographic Optimisation (`mode="lexicographic"`) |
|---|---|---|
| **Formulation** | Single solve: $\min\; Q(x) + w_{\text{move}} \cdot M(x)$ | **Stage 1:** $m^* = \min M(x)$<br>**Stage 2:** $\min Q(x)$ subject to $M(x) \le m^*$ (warm-started with Stage 1 hints) |
| **Behaviour** | Willing to move an existing guest if doing so saves more than $w_{\text{move}}$ in family/elderly penalties. | **Strictly refuses** to move an extra existing guest even if moving them would fix multiple family splits. |
| **Proven Min Movement** | Only proven if `OPTIMAL` and $M(x) = 0$. | Sets `proven_minimum_movement = True` **strictly and only** when Stage 1 returns `OPTIMAL`. If Stage 1 returns `FEASIBLE` or `UNKNOWN`, it is never claimed as proven minimum. |
| **Real Observed Example** (400g + 5 unexpected) | Moved `1` guest to achieve total penalty `550` (`OPTIMAL`). | Moved `0` guests (`s1=OPTIMAL`, proven minimum) with total penalty `600` (`OPTIMAL`). |

---

## 4. Measured Scalability Benchmark Results

Generated via [benchmarks/run_benchmarks.py](file:///Users/garvita16/Desktop/Shunyan/benchmarks/run_benchmarks.py) (fixed seeds, **3 runs per configuration**, CP-SAT time limit = **4.0s**, saved in [phase2_results.json](file:///Users/garvita16/Desktop/Shunyan/benchmarks/phase2_results.json)).

### A. Initial Allocation Scaling (10 to 400 Guests)

| Guests | Tables (Seats) | Greedy Status | Greedy Median | Greedy Penalty (Splits) | CP-SAT Status | CP-SAT Median | CP-SAT Penalty | CP-SAT Bound | Optimality Gap |
|---:|---|---|---:|---|---:|---:|---:|---:|---:|
| 10 | 2 (12) | `FEASIBLE` | 0.07 ms | 0 (0) | `OPTIMAL` | 3.16 ms | 0 | 0.0 | 0.00% |
| 20 | 3 (24) | `FEASIBLE` | 0.10 ms | 200 (2) | `OPTIMAL` | 4.84 ms | 200 | 200.0 | 0.00% |
| 50 | 6 (60) | `FEASIBLE` | 0.29 ms | 900 (9) | `OPTIMAL` | 20.05 ms | 50 | 50.0 | 0.00% |
| 100 | 11 (110) | `FEASIBLE` | 0.70 ms | 2600 (26) | `OPTIMAL` | 364.97 ms | 100 | 100.0 | 0.00% |
| 200 | 22 (220) | `FEASIBLE` | 2.13 ms | 4300 (43) | `OPTIMAL` | 794.80 ms | 0 | 0.0 | 0.00% |
| **400** | **44 (440)** | `FEASIBLE` | 6.96 ms | **8900 (89)** | `FEASIBLE` | 4153.89 ms | **150** | 0.0 | 100.00% |

### B. Dynamic Reallocation Events (50 Guests & 400 Guests, 44×10 Tables)

| Scale | Event | Mode | Greedy Median | Greedy Moved / Pen | CP-SAT Status (S1) | CP-SAT Median | CP-SAT Moved / Pen | Gap |
|---:|---|---|---:|---|---|---:|---|---:|
| 50 | +1 unexpected | Lexicographic | 0.32 ms | 0 / 50 | `OPTIMAL` (`OPTIMAL`) | 17.64 ms | **0** / 50 | 0.00% |
| 50 | +5 unexpected | Lexicographic | 0.33 ms | 0 / 250 | `OPTIMAL` (`OPTIMAL`) | 19.44 ms | **0** / 100 | 0.00% |
| 50 | Cancel 5 guests | Lexicographic | 0.29 ms | 0 / 0 | `OPTIMAL` (`OPTIMAL`) | 15.79 ms | **0** / 0 | 0.00% |
| 50 | Table unavailable | Lexicographic | 0.28 ms | 5 / 1250 | `OPTIMAL` (`OPTIMAL`) | 15.54 ms | **5** / 1250 | 0.00% |
| **400** | **+1 unexpected** | **Lexicographic** | 10.44 ms | 2 / 900 | `OPTIMAL` (`OPTIMAL`) | **919.77 ms** | **0** / 500 | 0.00% |
| **400** | **+5 unexpected** | **Lexicographic** | 10.40 ms | 3 / 1500 | `OPTIMAL` (`OPTIMAL`) | **978.14 ms** | **0** / 600 | 0.00% |
| **400** | **+20 unexpected** | **Lexicographic** | 10.88 ms | 0 / 650 | `OPTIMAL` (`OPTIMAL`) | **1279.62 ms** | **0** / 550 | 0.00% |
| **400** | **Cancel 5 guests** | **Lexicographic** | 10.17 ms | 0 / 400 | `OPTIMAL` (`OPTIMAL`) | **897.56 ms** | **0** / 400 | 0.00% |
| **400** | **Table unavailable** | **Lexicographic** | 10.23 ms | 10 / 2400 | `OPTIMAL` (`OPTIMAL`) | **937.16 ms** | **10** / 2400 | 0.00% |
| **400** | **+5 unexpected** | **Weighted** | 10.11 ms | 3 / 1150 | `OPTIMAL` (—) | 1105.87 ms | **1** / 550 | 0.00% |

*Observation:* Dynamic reallocation on 400 guests is ~3–4× faster than solving from scratch because `previous_table` anchors break table symmetry dramatically — all 5 dynamic event types on 400 guests reached proven `OPTIMAL` in ~0.9–1.3 seconds! However, on harder or tightly-packed conflict graphs, convergence time is never guaranteed; CP-SAT enforces `time_limit_seconds` and reports `FEASIBLE` or `UNKNOWN` honestly.

---

## 5. System Design Concepts Applied (Without Overengineering)

1. **State Management:** A single source of truth (`SeatingSession`) holds the last committed valid `(problem, assignments)` pair. UI components never mutate solver truth locally; they dispatch events to the service and render returned committed state.
2. **Separation of Concerns:** Pure domain models (`models.py`), solvers (`greedy_solver.py`, `cpsat_solver.py`), independent validator (`validator.py`), stateful transaction coordinator (`reallocation.py`), and HTTP transport (`backend/app.py`) are cleanly decoupled so solvers never import FastAPI and can run identically in CLI, pytest, FastAPI, or Lambda.
3. **API Contracts:** Versioned, backward-compatible endpoints (`/api/phase1/*` untouched; `/api/phase2/*` introduces session + event contracts) with explicit fields (`committed`, `rolled_back`, `preserved_plan_valid_for_requested_change`, `proves_infeasibility`, `proven_minimum_movement`).
4. **Event-Driven Design:** Every venue change is an explicit `ReallocationEvent(event_id, event_type, payload)` rather than ad-hoc state patching, giving a clean audit trail (`event_history`), deterministic testing, and uniform validation.
5. **Idempotency:** Each committed event's `event_id` is stored in `session.applied_events`. Retrying the same network request replays the cached outcome (`idempotent_replay=True`) without duplicating guests or re-mutating state.
6. **Atomic Updates & Rollback:** `apply_event()` works on a deep copy (`candidate`). The committed session is swapped **only** if independent 7-constraint validation passes. On infeasibility/timeout, the previous valid plan is preserved untouched while `unresolved_events` and `preserved_plan_valid_for_requested_change=False` prevent representing an outdated plan as valid for the changed venue.
7. **Algorithm Complexity:**
   - **State-Aware Greedy:** $O(G \log G + G \cdot T \cdot d_{\max})$ time, $O(G + T + E)$ space (runs in ~0.1–10 ms up to 400 guests).
   - **CP-SAT:** $O(G \cdot T + |\mathcal{F}| \cdot T)$ binary/integer variables; worst-case exponential (NP-hard bin-packing + graph colouring), practically fast via conflict-driven clause learning, LP bounds, and symmetry-breaking anchors from `previous_table`.
8. **Latency vs. Solution Quality Trade-off:** Greedy delivers sub-11 ms responses at the cost of heavy family fragmentation (`89` splits on 400 guests) and extra guest movement. CP-SAT trades ~0.9–4s of CPU time for proven minimum movement (`0` moves on +1/+5/+20 arrivals at 400 guests) and ~98% lower soft penalty.

---

## 6. Known Limitations

- **In-memory session store:** Sessions live in process memory (`ReallocationService._sessions`) and reset on server restart (intentional to avoid premature database setup in Phase 2).
- **400-guest cold-start optimality proof:** Solving 400 guests from scratch (no `previous_table` anchors) hit the 4.0s limit with `FEASIBLE` (`penalty=150`, bound `0.0`); increasing the time limit or adding table symmetry-breaking constraints would further tighten initial proofs.
- **Greedy heuristic limitations:** State-aware Greedy never backtracks, can move existing guests unnecessarily (e.g., moving 2–3 guests on +1/+5 arrivals at 400 guests where CP-SAT moves 0), and can fail (`INCOMPLETE`) on tight conflict graphs even when valid solutions exist.
