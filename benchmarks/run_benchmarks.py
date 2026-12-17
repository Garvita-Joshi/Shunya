#!/usr/bin/env python3
"""Reproducible Phase 2 scalability & dynamic reallocation benchmarks (10 to 400 guests)."""

from __future__ import annotations

import argparse
import copy
import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from shaadi_solver import (  # noqa: E402
    ReallocationEvent,
    ReallocationService,
    solve_cpsat,
    solve_greedy,
)
from shaadi_solver.generator import generate_wedding_scenario  # noqa: E402

SCALE_CONFIGS = [
    {"guests": 10, "tables": 2, "capacity": 6, "seed": 101},
    {"guests": 20, "tables": 3, "capacity": 8, "seed": 202},
    {"guests": 50, "tables": 6, "capacity": 10, "seed": 505},
    {"guests": 100, "tables": 11, "capacity": 10, "seed": 1001},
    {"guests": 200, "tables": 22, "capacity": 10, "seed": 2002},
    {"guests": 400, "tables": 44, "capacity": 10, "seed": 4004},
]


def benchmark_initial_scales(runs: int, time_limit: float) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for cfg in SCALE_CONFIGS:
        problem = generate_wedding_scenario(
            num_guests=cfg["guests"],
            num_tables=cfg["tables"],
            table_capacity=cfg["capacity"],
            seed=cfg["seed"],
            name=f"Scale-{cfg['guests']}",
        )

        g_times: list[float] = []
        c_times: list[float] = []
        last_g = None
        last_c = None

        for _ in range(runs):
            last_g = solve_greedy(problem)
            last_c = solve_cpsat(problem, time_limit_seconds=time_limit, mode="weighted")
            g_times.append(last_g.solve_time_ms)
            c_times.append(last_c.solve_time_ms)

        rows.append(
            {
                "guests": cfg["guests"],
                "tables": cfg["tables"],
                "seats": cfg["tables"] * cfg["capacity"],
                "seed": cfg["seed"],
                "runs": runs,
                "greedy": {
                    "status": last_g.status,
                    "median_ms": round(statistics.median(g_times), 3),
                    "mean_ms": round(statistics.mean(g_times), 3),
                    "penalty": last_g.breakdown.total_penalty if last_g.breakdown else None,
                    "family_splits": last_g.breakdown.family_splits if last_g.breakdown else None,
                    "cold_elderly": last_g.breakdown.elderly_without_heater if last_g.breakdown else None,
                },
                "cpsat": {
                    "status": last_c.status,
                    "median_ms": round(statistics.median(c_times), 3),
                    "mean_ms": round(statistics.mean(c_times), 3),
                    "penalty": last_c.breakdown.total_penalty if last_c.breakdown else None,
                    "objective_bound": last_c.objective_bound,
                    "optimality_gap": round(last_c.optimality_gap, 6) if last_c.optimality_gap is not None else None,
                    "family_splits": last_c.breakdown.family_splits if last_c.breakdown else None,
                    "cold_elderly": last_c.breakdown.elderly_without_heater if last_c.breakdown else None,
                },
            }
        )
    return rows


def benchmark_dynamic_events(
    num_guests: int,
    num_tables: int,
    capacity: int,
    seed: int,
    runs: int,
    time_limit: float,
    mode: str,
) -> list[dict[str, Any]]:
    """Benchmark 5 dynamic event types against a committed initial plan."""
    base_problem = generate_wedding_scenario(
        num_guests=num_guests,
        num_tables=num_tables,
        table_capacity=capacity,
        seed=seed,
        name=f"Dynamic-{num_guests}",
    )

    # Establish one deterministic committed baseline plan
    base_svc = ReallocationService()
    base_session, _ = base_svc.create_session(
        base_problem, mode="weighted", time_limit_seconds=time_limit
    )

    # Pick an occupied table that is NOT the only accessible table for table-outage test
    non_acc_tables = [t.id for t in base_session.problem.tables if not t.accessible]
    outage_tid = non_acc_tables[-1] if non_acc_tables else base_session.problem.tables[-1].id
    cancel_gids = [g.id for g in base_session.problem.active_guests()[: min(5, num_guests // 4)]]

    event_specs = [
        ("add_1_unexpected", "add_guests", {"count": 1, "seed": 701}),
        ("add_5_unexpected", "add_guests", {"count": 5, "seed": 705}),
        ("add_20_unexpected", "add_guests", {"count": 20, "seed": 720}),
        ("cancel_guests", "cancel_batch", {"guest_ids": cancel_gids}),
        ("table_unavailable", "set_table_availability", {"table_id": outage_tid, "available": False}),
    ]

    results: list[dict[str, Any]] = []
    for label, etype, payload in event_specs:
        # Skip +20 unexpected if venue capacity physically cannot hold +20 (e.g. 50 guests / 60 seats)
        free_seats = sum(t.capacity for t in base_session.problem.available_tables()) - len(
            base_session.problem.active_guests()
        )
        if etype == "add_guests" and payload["count"] > free_seats:
            results.append(
                {
                    "scale_guests": num_guests,
                    "event": label,
                    "mode": mode,
                    "skipped": True,
                    "reason": f"Requires {payload['count']} free seats, only {free_seats} available.",
                }
            )
            continue

        g_times: list[float] = []
        c_times: list[float] = []
        last_res = None

        for r_idx in range(runs):
            # Clone fresh session from identical initial committed state
            svc = ReallocationService()
            session = copy.deepcopy(base_session)
            svc._sessions[session.session_id] = session

            if etype == "cancel_batch":
                # Mark first N-1 cancelled in candidate then cancel last via event for realistic batch timing
                for cid in payload["guest_ids"][:-1]:
                    for g in session.problem.guests:
                        if g.id == cid:
                            g.cancelled = True
                            g.locked = False
                    session.assignments.pop(cid, None)
                evt = ReallocationEvent(
                    event_id=f"bench-{label}-{r_idx}",
                    event_type="cancel_guest",
                    payload={"guest_id": payload["guest_ids"][-1]},
                )
            else:
                evt = ReallocationEvent(
                    event_id=f"bench-{label}-{r_idx}",
                    event_type=etype,
                    payload=payload,
                )

            last_res = svc.apply_event(
                session.session_id,
                evt,
                mode=mode,
                time_limit_seconds=time_limit,
            )
            g_times.append(last_res.greedy["solve_time_ms"])
            c_times.append(last_res.cpsat["solve_time_ms"])

        g_data = last_res.greedy
        c_data = last_res.cpsat
        results.append(
            {
                "scale_guests": num_guests,
                "event": label,
                "mode": mode,
                "runs": runs,
                "committed": last_res.committed,
                "greedy": {
                    "status": g_data["status"],
                    "median_ms": round(statistics.median(g_times), 3),
                    "moved": g_data["breakdown"]["guests_moved"] if g_data["breakdown"] else None,
                    "retained": g_data["breakdown"]["guests_retained"] if g_data["breakdown"] else None,
                    "penalty": g_data["breakdown"]["total_penalty"] if g_data["breakdown"] else None,
                    "violations": g_data["hard_violation_count"],
                },
                "cpsat": {
                    "status": c_data["status"],
                    "movement_stage_status": c_data["movement_stage_status"],
                    "proven_minimum_movement": c_data["proven_minimum_movement"],
                    "median_ms": round(statistics.median(c_times), 3),
                    "moved": c_data["breakdown"]["guests_moved"] if c_data["breakdown"] else None,
                    "retained": c_data["breakdown"]["guests_retained"] if c_data["breakdown"] else None,
                    "penalty": c_data["breakdown"]["total_penalty"] if c_data["breakdown"] else None,
                    "objective_bound": c_data["objective_bound"],
                    "optimality_gap": c_data["optimality_gap"],
                    "violations": c_data["hard_violation_count"],
                },
            }
        )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Phase 2 scalability benchmarks.")
    parser.add_argument("--runs", type=int, default=3, help="Number of timed runs per test.")
    parser.add_argument("--time-limit", type=float, default=5.0, help="CP-SAT time limit (seconds).")
    parser.add_argument(
        "--output",
        type=str,
        default=str(ROOT_DIR / "benchmarks" / "phase2_results.json"),
        help="Output JSON path.",
    )
    args = parser.parse_args()

    print(f"Running initial allocation benchmarks (runs={args.runs}, time_limit={args.time_limit}s)...")
    initial_rows = benchmark_initial_scales(runs=args.runs, time_limit=args.time_limit)
    for row in initial_rows:
        g, c = row["greedy"], row["cpsat"]
        print(
            f"  N={row['guests']:3d} ({row['tables']:2d}t) | "
            f"Greedy: {g['status']:10s} {g['median_ms']:6.2f}ms pen={str(g['penalty']):>5s} splits={g['family_splits']} | "
            f"CP-SAT: {c['status']:10s} {c['median_ms']:7.2f}ms pen={str(c['penalty']):>5s} gap={c['optimality_gap']}"
        )

    print(f"\nRunning dynamic event benchmarks (50 guests & 400 guests, mode=lexicographic)...")
    dyn_50 = benchmark_dynamic_events(50, 6, 10, 505, runs=args.runs, time_limit=args.time_limit, mode="lexicographic")
    dyn_400_lex = benchmark_dynamic_events(400, 44, 10, 4004, runs=args.runs, time_limit=args.time_limit, mode="lexicographic")
    dyn_400_wt = benchmark_dynamic_events(400, 44, 10, 4004, runs=args.runs, time_limit=args.time_limit, mode="weighted")

    for block in (dyn_50, dyn_400_lex, dyn_400_wt):
        for r in block:
            if r.get("skipped"):
                print(f"  N={r['scale_guests']:3d} {r['event']:18s} ({r['mode']:13s}) | SKIPPED: {r['reason']}")
                continue
            g, c = r["greedy"], r["cpsat"]
            print(
                f"  N={r['scale_guests']:3d} {r['event']:18s} ({r['mode']:13s}) | "
                f"Greedy: {g['status']:10s} {g['median_ms']:6.2f}ms moved={g['moved']} pen={g['penalty']} | "
                f"CP-SAT: {c['status']:8s} (s1={c['movement_stage_status']}) {c['median_ms']:7.2f}ms "
                f"moved={c['moved']} pen={c['penalty']} gap={c['optimality_gap']}"
            )

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "config": {"runs": args.runs, "time_limit_seconds": args.time_limit},
        "initial_allocation": initial_rows,
        "dynamic_events_50_lexicographic": dyn_50,
        "dynamic_events_400_lexicographic": dyn_400_lex,
        "dynamic_events_400_weighted": dyn_400_wt,
    }
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"\nSaved benchmark report to {out_path}")


if __name__ == "__main__":
    main()
