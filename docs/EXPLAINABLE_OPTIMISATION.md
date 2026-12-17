# Explainable Seating Decisions — The WHY Engine (Phase 4A)

## 1. Architectural Separation of Concerns

Shunya enforces a strict boundary between **optimisation** and **explanation**:
- **Solvers (`cpsat_solver.py`, `greedy_solver.py`)**: Focus purely on mathematical search and heuristic allocation.
- **Validator (`validator.py`)**: Independently audits hard constraints (`H1`–`H7`, `H_GP`) and computes exact `ScoreBreakdown` metrics.
- **Explanation Service (`explainer.py`)**: Stateless analytical layer consuming `(problem, assignments, relationship_graph, counterfactual_runs)` to produce deterministic, verifiable JSON explanations via FastAPI (`/api/explain/guest`, `/api/explain/alternative`).

```
SeatingProblem + Assignments
          │
          ▼
┌────────────────────────────────────────────────────────┐
│            explainer.py (Stateless WHY Service)         │
├───────────────────────────┬────────────────────────────┤
│ Rule-Based Fact Verifier  │ Counterfactual Runner      │
│ • Hard constraints H1..H7 │ • Deep-copy SeatingProblem │
│ • Family cohesion status  │ • Pin forced_assignments   │
│ • Sparse social graph     │ • Compare Δ penalty, moves │
│ • Comfort & lock status   │ • Report optimality caveat │
└───────────────────────────┴────────────────────────────┘
```

---

## 2. Epistemic Honesty Principle

CDCL/LCG solvers like Google OR-Tools CP-SAT explore thousands of unit propagations, conflict clauses, and LP relaxations in parallel workers. Claiming *"CP-SAT picked Table 7 because of branch X"* would be a fabrication.

Instead, Shunya separates explanations into two rigorous categories:
1. **Observed Arrangement Support (`explain_guest_seat`)**: Verified hard constraints and soft rewards that hold in the returned seating plan (e.g., *"Table 1 is wheelchair-accessible"*, *"Seated with 2 members of Family F01"*, *"Accommodates Close Friends bond (+8) with Rohan"*, *"Retained previous assignment, avoiding +200 movement penalty"*). Every response carries an explicit `epistemic_note`.
2. **Causal / Counterfactual Proof (`explain_alternative_table` & `explain_relocated_guest`)**: Mathematical comparison against an isolated re-solve where a specific assignment is forced (`x[guest_id, target_table_id] == 1`). A move is labelled `MATHEMATICALLY_MANDATORY_MOVE` **if and only if** CP-SAT proves the stay-put counterfactual `INFEASIBLE`.

---

## 3. Explanation Capabilities

### 3.1 "Why this seat?" (`POST /api/explain/guest`)
Returns:
- `assigned_table`: occupancy, physical seat-units used/free, heater, accessibility, wheelchair bays.
- `hard_constraints_satisfied`: per-constraint `PASS`/`FAIL` check specific to the inspected guest (`H1`, `H2`, `H3`, `H_GRANDPARENT_COMFORT`, `H4`, `H5`, `H6`).
- `family_grouping`: relatives seated at the same table vs. split across other tables.
- `relationships`: `positive_accommodated`, `positive_missed`, `negative_avoided`, `negative_compromised`, `strict_conflicts_separated`.
- `objective_contribution`: exact comfort, movement, and pairwise social score contributions.
- `supported_reasons`: plain-English sentences written for non-technical wedding organisers.

### 3.2 "Why was this guest moved?" (`explain_relocated_guest`)
Triggered automatically whenever `guest.previous_table != assigned_table_id`:
1. Inspects structural venue changes at `previous_table` (table marked offline, conflicting guest locked/placed there, newly arrived guests or wheelchair users occupying scarce accessible capacity).
2. Executes an isolated stay-put counterfactual (`forced_assignments={guest_id: previous_table}`) and classifies the move into:
   - `MATHEMATICALLY_MANDATORY_MOVE` — keeping the guest at `previous_table` is proven `INFEASIBLE`.
   - `OPTIMISATION_TRADEOFF_MOVE` — keeping the guest at `previous_table` is feasible, but incurs a quantified objective penalty (e.g. extra movements, family splits, or cold elderly seating).
   - `ALTERNATIVE_OPTIMUM_MOVE` — tied global objective; staying put requires shifting an equivalent guest.
   - `UNRESOLVED_WITHIN_TIME_LIMIT` — counterfactual hit time limit (`UNKNOWN`).
