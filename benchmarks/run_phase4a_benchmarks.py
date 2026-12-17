"""Phase 4A Scalability Benchmark: Relationship-Aware Greedy vs CP-SAT (20 to 400 Guests).

Measures real execution time, CP-SAT variable/constraint counts, sparse graph edge density,
relationship compatibility score, family splits, guest movement, and optimality gap.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from shaadi_solver import (  # noqa: E402
    ReallocationEvent,
    ReallocationService,
    explain_alternative_table,
    solve_cpsat,
    solve_greedy,
)
from shaadi_solver.generator import generate_wedding_scenario  # noqa: E402


SCALES = [
    (20, 3, 8, 202),
    (50, 6, 10, 505),
    (100, 11, 10, 1001),
    (200, 22, 10, 2002),
    (400, 44, 10, 4004),
]


def run_benchmarks() -> dict:
    results = []
    for num_guests, num_tables, cap, seed in SCALES:
        # Baseline (no explicit social graph edges)
        base_problem = generate_wedding_scenario(
            num_guests=num_guests,
            num_tables=num_tables,
            table_capacity=cap,
            seed=seed,
            include_relationships=False,
        )
        base_cpsat = solve_cpsat(base_problem, time_limit_seconds=6.0)

        # Relationship-aware problem (same guests/tables + sparse social graph)
        rel_problem = generate_wedding_scenario(
            num_guests=num_guests,
            num_tables=num_tables,
            table_capacity=cap,
            seed=seed,
            include_relationships=True,
        )
        resolved_edges, _, _ = rel_problem.resolved_relationship_graph()

        greedy_sol = solve_greedy(rel_problem)
        cpsat_sol = solve_cpsat(rel_problem, time_limit_seconds=6.0)

        # Measure one counterfactual explanation latency at this scale
        first_gid = rel_problem.guests[0].id
        cur_tid = cpsat_sol.assignments[first_gid]
        alt_tid = next(t.id for t in rel_problem.tables if t.id != cur_tid)
        cf_res = explain_alternative_table(
            copy.deepcopy(rel_problem),
            cpsat_sol.assignments,
            guest_id=first_gid,
            target_table_id=alt_tid,
            time_limit_seconds=3.0,
            baseline_solver_status=cpsat_sol.status,
        )

        entry = {
            "guests": num_guests,
            "tables": num_tables,
            "table_capacity": cap,
            "sparse_relationship_edges": len(resolved_edges),
            "max_dense_pairs": num_guests * (num_guests - 1) // 2,
            "base_no_graph_cpsat": {
                "status": base_cpsat.status,
                "solve_time_ms": round(base_cpsat.solve_time_ms, 2),
                "num_variables": base_cpsat.num_variables,
                "num_constraints": base_cpsat.num_constraints,
                "total_penalty": base_cpsat.breakdown.total_penalty,
            },
            "relationship_greedy": {
                "status": greedy_sol.status,
                "feasible": greedy_sol.feasible,
                "solve_time_ms": round(greedy_sol.solve_time_ms, 2),
                "total_penalty": greedy_sol.breakdown.total_penalty,
                "relationship_score": greedy_sol.breakdown.relationship_score,
                "positive_satisfied": f"{greedy_sol.breakdown.positive_relationships_satisfied}/{greedy_sol.breakdown.positive_relationships_total}",
                "negative_avoided": f"{greedy_sol.breakdown.negative_relationships_avoided}/{greedy_sol.breakdown.negative_relationships_total}",
                "family_splits": greedy_sol.breakdown.family_splits,
            },
            "relationship_cpsat": {
                "status": cpsat_sol.status,
                "feasible": cpsat_sol.feasible,
                "solve_time_ms": round(cpsat_sol.solve_time_ms, 2),
                "num_variables": cpsat_sol.num_variables,
                "num_constraints": cpsat_sol.num_constraints,
                "total_penalty": cpsat_sol.breakdown.total_penalty,
                "relationship_score": cpsat_sol.breakdown.relationship_score,
                "positive_satisfied": f"{cpsat_sol.breakdown.positive_relationships_satisfied}/{cpsat_sol.breakdown.positive_relationships_total}",
                "negative_avoided": f"{cpsat_sol.breakdown.negative_relationships_avoided}/{cpsat_sol.breakdown.negative_relationships_total}",
                "family_splits": cpsat_sol.breakdown.family_splits,
                "optimality_gap": round(cpsat_sol.optimality_gap or 0.0, 4),
            },
            "counterfactual_query": {
                "classification": cf_res["classification"],
                "solve_time_ms": cf_res.get("solve_time_ms", 0.0),
            },
        }
        results.append(entry)

    # Dynamic Reallocation at 400 guests (+5 unexpected arrivals with social graph active)
    p400 = generate_wedding_scenario(
        num_guests=400,
        num_tables=44,
        table_capacity=10,
        seed=4004,
        include_relationships=True,
    )
    svc = ReallocationService()
    sess, _ = svc.create_session(p400, mode="lexicographic", time_limit_seconds=6.0)
    ev_res = svc.apply_event(
        sess.session_id,
        ReallocationEvent(event_type="add_guests", payload={"count": 5, "seed": 99}),
        mode="lexicographic",
        time_limit_seconds=6.0,
    )
    dynamic_400 = {
        "initial_guests": 400,
        "added_guests": 5,
        "committed": ev_res.committed,
        "cpsat_status": ev_res.cpsat["status"],
        "cpsat_time_ms": round(ev_res.cpsat["solve_time_ms"], 2),
        "guests_relocated": len(ev_res.relocated_guest_ids),
        "guests_retained": len(ev_res.retained_guest_ids),
        "before_relationship_score": ev_res.before_relationship_score,
        "after_relationship_score": ev_res.after_relationship_score,
        "greedy_relocated": ev_res.greedy["breakdown"]["guests_moved"],
        "greedy_penalty": ev_res.greedy["breakdown"]["total_penalty"],
        "cpsat_penalty": ev_res.cpsat["breakdown"]["total_penalty"],
    }

    report = {
        "static_scales": results,
        "dynamic_reallocation_400_plus_5": dynamic_400,
    }
    out_path = ROOT_DIR / "benchmarks" / "phase4a_results.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = run_benchmarks()
    print(json.dumps(rep, indent=2))
