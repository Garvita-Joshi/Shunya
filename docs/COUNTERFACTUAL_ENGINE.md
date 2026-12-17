# Counterfactual Explanation Engine (Phase 4A)

## 1. What Question Does Counterfactual Optimisation Answer?

When an organiser asks:
> *"Why not seat Guest #101 at Table 5 instead?"*

A naive local check only inspects Table 5's current occupants. If Table 5 currently holds `10/10` guests, a naive system falsely reports *"Impossible — Table 5 is full."* In reality, one of Table 5's current unlocked occupants might easily shift to an open seat at Table 6!

Shunya's Counterfactual Engine (`explain_alternative_table` in `src/shaadi_solver/explainer.py`) answers both levels:
1. **Immediate Local Check**: Can Guest #101 move into Table 5 right now with **zero** other guests moving? Does an immutable hard constraint forbid `(101, 5)` under *all* rearrangements?
2. **Global Re-optimisation Counterfactual**: What is the best valid arrangement across the entire wedding if Guest #101 is pinned to Table 5?

---

## 2. Why `forced_assignments` Must Not Mutate `previous_table`

A subtle modelling bug in dynamic seating solvers is implementing *"Force Guest $i$ to Table $T$"* by setting `guest.previous_table = T` and `guest.locked = True`. Overwriting `previous_table` erases Guest $i$'s true historical seat and corrupts the movement objective $M(x) = \sum_{k} \mathbb{I}(\text{table}(k) \neq \text{prev}_k)$!

Instead, `solve_cpsat()` accepts `forced_assignments: dict[int, int] | None`:
- `problem` is cloned via `copy.deepcopy(problem)` so the committed session state is **100% isolated**.
- `guest.previous_table` remains untouched, preserving exact movement accounting.
- `solve_cpsat` adds the unit clause $x_{i, T} = 1$ directly to the CP-SAT model (and seeds the warm-start heuristic with $i \mapsto T$).

---

## 3. Deterministic 7-Way Classification Taxonomy

| Classification | Meaning |
|---|---|
| `ALREADY_ASSIGNED` | Guest $i$ is already seated at Table $T$ in the inspected plan. |
| `INVALID_HARD_CONSTRAINT` | `(i, T)` violates an immutable hard rule (Table $T$ offline, inaccessible for wheelchair user, cold/draughty for grandparent, Guest $i$ locked elsewhere, `space_required > capacity`, or hard conflict with a guest *locked* to Table $T$). |
| `POSSIBLE_WITHOUT_MOVING_OTHERS` | Table $T$ has sufficient spare capacity/bays and no conflicts, so Guest $i$ can move directly with 0 other guests displaced (reports exact $\Delta$ penalty). |
| `EQUALLY_GOOD_ALTERNATIVE` | Feasible with $\Delta\text{objective} = 0$ (either direct or via symmetric swap). |
| `FEASIBLE_WORSE_OBJECTIVE` | Feasible after relocating unlocked occupant(s) or compromising soft preferences, increasing total penalty by $+\Delta$. |
| `FEASIBLE_BETTER_INCUMBENT` | Feasible with lower penalty than the inspected baseline (occurs when inspecting a Greedy or time-limited non-optimal baseline; accompanied by caveat). |
| `INFEASIBLE_EVEN_WITH_REOPTIMISATION` | Table $T$ is locally eligible for Guest $i$, but global capacity/conflict cascades make $x_{i,T}=1$ mathematically `INFEASIBLE` (proven by CP-SAT). |
| `UNRESOLVED_TIMEOUT` | Bounded counterfactual solve (`time_limit_seconds`, default `3.0s`) returned `UNKNOWN`. |

---

## 4. Symmetry Elimination & Optimality Caveats

1. **Zero-Disruption Tie-Breaking**: When a direct 0-swap move into open capacity at Table $T$ achieves the exact same objective value as a CP-SAT counterfactual solution that permuted two unrelated identical tables, `explain_alternative_table` selects the 0-displacement direct assignment so organisers are never shown artificial displaced guests.
2. **Non-Optimal Caveats**: Whenever either `baseline_solver_status != "OPTIMAL"` or `counterfactual_solver_status != "OPTIMAL"`, the response includes a transparent `comparison_caveat` explaining that $\Delta\text{penalty}$ compares best incumbents found within the time budget rather than two proven global optima.
