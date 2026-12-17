# Shaadi Seating Solver — Scope, Constraints & CP-SAT Model

## 1. Finalised Phase 1 Scope (Day 1 Milestone)

Focus strictly on the **constraint optimisation core** before building AWS Lambda deployment and the React SVG floor plan:

- **In scope (Phase 1):**
  - JSON schemas for guests, tables, solver weights, and seating solutions.
  - Pre-solve input validation & actionable infeasibility diagnostics.
  - Baseline **Greedy Solver** (fast heuristic for benchmarking).
  - Main **Google OR-Tools CP-SAT Solver** (exact constraint programming + optimisation).
  - Unified solution verifier & scoring evaluator so Greedy and CP-SAT are measured identically.
  - Level 1 (10 guests) and Level 2 (15–20 guests) datasets, automated test suite, and side-by-side CLI comparison.
- **Out of scope (kept out deliberately):**
  - Wedding management bloat (catering, invites, payments, hotel bookings).
  - Cloud deployment & React UI (scheduled after solver verification and Level 3–4 scaling).

---

## 2. Finalised Constraints

### Hard Constraints (Compulsory — Zero Tolerance)

| # | Constraint | Meaning | Phase 1 Status |
|---|---|---|---|
| H1 | **Unique allocation** | Every guest gets assigned to exactly one table. | Core |
| H2 | **Table capacity** | Number of guests at table $j$ never exceeds $C_j$. | Core |
| H3 | **Accessibility** | Wheelchair users can only sit at tables with `accessible: true`. | Core |
| H4 | **Guest conflicts** | Two conflicting guests can never share the same table. | Core |
| H5 | **Table availability** | Unavailable tables (`available: false`) hold 0 guests. | Included (needed for dynamic tests) |
| H6 | **Locked seating** | A guest with `locked: true` must stay at `previous_table`. | Included (needed for dynamic tests) |

### Soft Constraints (Optimised via Weighted Penalty Objective)

Lower total penalty = better seating arrangement (`0` is ideal).

| # | Constraint | Meaning | Default Weight | Phase 1 Status |
|---|---|---|---|---|
| S1 | **Family grouping** | Minimise extra tables a family is split across. | `100` per extra table | Core |
| S2 | **Elderly comfort** | Penalise elderly guests seated away from heaters (`near_heater: false`). | `50` per guest | Core |
| S3 | **Minimum movement** | Penalise moving a guest from `previous_table` during reallocation. | `80` per moved guest | Core |
| S4 | **VIP proximity** | Penalise VIP guests seated far from the wedding stage (`distance_from_stage`). | `5` × distance (configurable, `0` to disable) | Optional hook |

---

## 3. Understanding Google OR-Tools CP-SAT

**CP-SAT** (Constraint Programming — Boolean Satisfiability) is a hybrid solver combining:
1. **SAT / Lazy Clause Generation:** Learns conflict clauses when a partial assignment violates hard constraints, pruning huge portions of the search tree immediately.
2. **Linear Programming (LP) Relaxation & Cutting Planes:** Tightens lower bounds on the objective function to prove optimality fast.
3. **Portfolio Search:** Runs multiple complementary search strategies in parallel across CPU workers.

Because seating assignment has discrete binary choices (`0/1`), combinatorial hard constraints (conflicts, capacity, accessibility), and linear soft penalties, it maps naturally to CP-SAT.

---

## 4. Mathematical Formulation

Let $G$ be the set of guests, $T$ be the set of tables, and $\mathcal{F}$ be the set of families with $|F| \ge 2$.

### Decision Variables
- **Seat assignment:**
  $$x_{i,j} \in \{0, 1\} \quad \forall i \in G,\; j \in T$$
  where $x_{i,j} = 1$ iff guest $i$ sits at table $j$.
- **Family-at-table indicator (for linear family grouping):**
  $$y_{F,j} \in \{0, 1\} \quad \forall F \in \mathcal{F},\; j \in T$$
  where $y_{F,j} = 1$ if at least one member of family $F$ sits at table $j$.

### Hard Constraints
1. **Unique allocation:**
   $$\sum_{j \in T} x_{i,j} = 1 \quad \forall i \in G$$
2. **Table capacity:**
   $$\sum_{i \in G} x_{i,j} \le C_j \quad \forall j \in T$$
3. **Table availability:**
   $$x_{i,j} = 0 \quad \forall i \in G,\; \forall j \in T \text{ with } \text{available}_j = \text{false}$$
4. **Wheelchair accessibility:**
   $$x_{i,j} = 0 \quad \forall i \in G \text{ with } \text{wheelchair}_i = \text{true},\; \forall j \in T \text{ with } \text{accessible}_j = \text{false}$$
5. **Guest conflicts:** For each unordered conflicting pair $\{a, b\}$,
   $$x_{a,j} + x_{b,j} \le 1 \quad \forall j \in T$$
6. **Locked seating:** For each guest $i$ with `locked == true` and `previous_table` $= t^*$,
   $$x_{i, t^*} = 1$$
7. **Family indicator linkage:**
   $$x_{i,j} \le y_{F,j} \quad \forall F \in \mathcal{F},\; \forall i \in F,\; \forall j \in T$$
   (Since we minimise $\sum_j y_{F,j}$, the solver naturally sets $y_{F,j} = 0$ whenever no member of $F$ sits at table $j$.)

### Objective Function (Minimise Total Penalty)
$$\min \; w_{\text{family}} \sum_{F \in \mathcal{F}} \left(\sum_{j \in T} y_{F,j} - 1\right) + w_{\text{elderly}} \sum_{i \in G_{\text{elderly}}} \sum_{\substack{j \in T \\ \neg\text{heater}_j}} x_{i,j} + w_{\text{move}} \sum_{\substack{i \in G \\ \text{prev}_i \neq \text{null}}} (1 - x_{i,\text{prev}_i}) + w_{\text{vip}} \sum_{i \in G_{\text{vip}}} \sum_{j \in T} d_j \cdot x_{i,j}$$

**Why `y[F, j]` instead of pairwise `x[a, j] * x[b, j]`?**
- Pairwise modelling requires $O(|F|^2 \cdot |T|)$ auxiliary variables.
- Table-indicator modelling requires only $O(|\mathcal{F}| \cdot |T|)$ variables and directly measures how many extra tables a family is split across (`0` = intact family at 1 table). This scales cleanly to 400+ guests and 44 tables in Level 4!

---

## 5. JSON Input Format

```json
{
  "name": "Level 2 — Multiple Constraints (20 guests)",
  "weights": {
    "family_split": 100,
    "elderly_no_heater": 50,
    "guest_movement": 80,
    "vip_distance": 0
  },
  "guests": [
    {
      "id": 101,
      "name": "Dadi Ji",
      "family_id": "F01",
      "elderly": true,
      "wheelchair": false,
      "vip": false,
      "conflicts": [105, 110],
      "previous_table": null,
      "locked": false
    }
  ],
  "tables": [
    {
      "id": 1,
      "capacity": 10,
      "near_heater": true,
      "accessible": false,
      "distance_from_stage": 5,
      "available": true
    }
  ]
}
```
