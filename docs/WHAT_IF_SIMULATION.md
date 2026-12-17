# What-If Decision Simulator & Infeasibility Architecture (Phase 4B Specification)

> **Status Note:** Phase 4A completed and verified the sparse **Social Relationship Graph**, **Rule-Based WHY Engine**, and **Isolated Counterfactual Optimisation Engine**. Per Section 15 (*"Complete and verify each stage before proceeding"*), this document specifies how **Phase 4B (What-If Decision Simulator & Infeasibility Recommendations)** plugs directly into the Phase 4A primitives without architectural rework.

---

## 1. State Isolation Foundation Already Built in Phase 4A

Phase 4A introduced two core primitives required by the What-If Simulator:
1. **Copy-on-Write Problem Cloning (`copy.deepcopy(SeatingProblem)`)** with configurable `SolverWeights` (`family_split`, `elderly_no_heater`, `guest_movement`, `warm_preference`, `vip_distance`, `relationship_scale`) and dynamic relationship mutations (`upsert_relationship`, `remove_relationship`, `upsert_relationship_group`).
2. **Stateless Counterfactual Solving (`solve_cpsat(..., forced_assignments=...)`)** returning verified `ScoreBreakdown`, `guests_moved`, `guests_retained`, `relationship_score`, `optimality_gap`, and `validate_hard_constraints`.

---

## 2. Multi-Mode What-If Optimisation Profiles

In Phase 4B, a simulation batch runs three predefined solver modes on an isolated candidate scenario (arrivals, cancellations, offline tables, or relationship edits) without mutating `ReallocationService._sessions`:

| Mode Profile | Execution Strategy | Weight / Stage Configuration |
|---|---|---|
| **Minimum Disruption** | Two-stage `lexicographic` CP-SAT | Stage 1: $\min M(x)$; Stage 2: $\min (100 S_{\text{fam}} + 50 S_{\text{eld}} + 1\cdot S_{\text{rel}})$ subject to $M(x) \le M^*$ |
| **Social Compatibility** | Single-stage `weighted` CP-SAT | `family_split=150`, `relationship_scale=12`, `elderly_no_heater=60`, `guest_movement=50` |
| **Balanced** | Single-stage `weighted` CP-SAT | `family_split=100`, `relationship_scale=5`, `elderly_no_heater=50`, `guest_movement=150` |

### Multi-Objective & Pareto Verification Rules
- **Weighted vs. Lexicographic**: Weighted optimisation explores interior trade-offs on the convex hull of the objective space, whereas lexicographic optimisation enforces strict priority ($M(x)$ cannot worsen by even 1 move regardless of social gain).
- **Truthful Pareto Labelling**: A mode outcome $A$ dominates outcome $B$ on $(M, \text{Penalty}_{\text{pref}}, -\text{RelScore})$ iff $A$ is no worse on all three metrics and strictly better on at least one. Solutions are labelled *non-dominated among evaluated modes* rather than *globally Pareto-optimal* unless all epsilon-constraint / lexicographic stages return `OPTIMAL`.

---

## 3. Intelligent Infeasibility Diagnostics & Verified Corrective Suggestions

Phase 4A already performs deterministic structural diagnostics (`validate_and_diagnose` in `src/shaadi_solver/validator.py`) catching:
- `INSUFFICIENT_CAPACITY` & `INSUFFICIENT_ACCESSIBLE_CAPACITY`
- `INSUFFICIENT_GRANDPARENT_WARM_DRAUGHT_FREE`
- `LOCKED_UNAVAILABLE_TABLE`, `LOCKED_WHEELCHAIR_INACCESSIBLE`, `LOCKED_CONFLICT`, `LOCKED_CAPACITY_EXCEEDED`

Phase 4B extends this with:
1. **OR-Tools Assumption Literals (`model.AddAssumptions(...)` + `solver.SufficientAssumptionsForInfeasibility()`)** on lock constraints, table offline literals, and conflict cliques — noting explicitly that CP-SAT returns a *sufficient* conflicting core (not necessarily minimum-cardinality MUS).
2. **Counterfactually Verified Repairs**: Before suggesting *"Add 1 accessible table (capacity 10)"* or *"Unlock Guest #104"*, the diagnostic engine tests the candidate repair on a deep copy with `solve_cpsat` and only badges it `VERIFIED_FEASIBLE` when the counterfactual solve succeeds.
