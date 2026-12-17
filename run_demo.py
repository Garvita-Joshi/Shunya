#!/usr/bin/env python3
"""CLI runner to compare Greedy vs CP-SAT solvers on Shaadi Seating JSON datasets."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running directly without installing the package
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from shaadi_solver import (
    SeatingProblem,
    SeatingSolution,
    solve_cpsat,
    solve_greedy,
)


def print_table_layout(problem: SeatingProblem, solution: SeatingSolution) -> None:
    guest_map = problem.guest_map()
    by_table = solution.tables_to_guests()

    for t in problem.tables:
        tags = []
        if not t.available:
            tags.append("UNAVAILABLE")
        if t.near_heater:
            tags.append("Heater")
        if t.accessible:
            tags.append("Accessible")
        tags.append(f"StageDist={t.distance_from_stage}")
        gids = by_table.get(t.id, [])
        print(f"  Table {t.id} [{len(gids)}/{t.capacity}] ({', '.join(tags)}):")
        if not gids:
            print("    (empty)")
        for gid in gids:
            g = guest_map[gid]
            flags = []
            if g.family_id:
                flags.append(g.family_id)
            if g.elderly:
                flags.append("Elderly")
            if g.wheelchair:
                flags.append("Wheelchair")
            if g.vip:
                flags.append("VIP")
            if g.locked:
                flags.append("LOCKED")
            if g.previous_table is not None:
                if g.previous_table != t.id:
                    flags.append(f"MOVED from T{g.previous_table}")
                else:
                    flags.append(f"stayed T{t.id}")
            else:
                flags.append("new")
            flag_str = f" [{', '.join(flags)}]" if flags else ""
            print(f"    - {g.id}: {g.name}{flag_str}")


def print_comparison(problem: SeatingProblem, greedy: SeatingSolution, cpsat: SeatingSolution) -> None:
    title = problem.name or "Shaadi Seating Scenario"
    print("=" * 78)
    print(f"SCENARIO: {title}")
    print(
        f"Guests: {len(problem.guests)} | "
        f"Available Tables: {len(problem.available_tables())}/{len(problem.tables)} | "
        f"Available Seats: {sum(t.capacity for t in problem.available_tables())}"
    )
    print("=" * 78)

    header = f"{'Metric':<30} | {'Greedy':<20} | {'CP-SAT':<20}"
    print(header)
    print("-" * len(header))

    def fmt_val(sol: SeatingSolution, attr: str) -> str:
        if not sol.feasible or sol.breakdown is None:
            return "N/A"
        return str(getattr(sol.breakdown, attr))

    rows = [
        ("Status", greedy.status, cpsat.status),
        ("Feasible", str(greedy.feasible), str(cpsat.feasible)),
        ("Solve Time (ms)", f"{greedy.solve_time_ms:.2f}", f"{cpsat.solve_time_ms:.2f}"),
        ("Total Penalty (lower=better)", fmt_val(greedy, "total_penalty"), fmt_val(cpsat, "total_penalty")),
        ("Family Splits (extra tables)", fmt_val(greedy, "family_splits"), fmt_val(cpsat, "family_splits")),
        ("Elderly Without Heater", fmt_val(greedy, "elderly_without_heater"), fmt_val(cpsat, "elderly_without_heater")),
        ("Guests Moved", fmt_val(greedy, "guests_moved"), fmt_val(cpsat, "guests_moved")),
        ("VIP Stage Distance Sum", fmt_val(greedy, "vip_distance_sum"), fmt_val(cpsat, "vip_distance_sum")),
    ]
    for label, g_val, c_val in rows:
        print(f"{label:<30} | {g_val:<20} | {c_val:<20}")

    for sol in (greedy, cpsat):
        if sol.diagnostics:
            print(f"\n[{sol.solver_name} Diagnostics]")
            for d in sol.diagnostics:
                print(f"  ! {d.code}: {d.message}")
                print(f"    Suggestion: {d.suggestion}")

    if cpsat.feasible:
        print("\n[CP-SAT Seating Arrangement]")
        print_table_layout(problem, cpsat)
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare Greedy and CP-SAT seating solvers.")
    parser.add_argument(
        "datasets",
        nargs="*",
        help="Path(s) to JSON dataset files. Defaults to all Level 1 & Level 2 datasets in data/.",
    )
    args = parser.parse_args()

    if args.datasets:
        paths = [Path(p) for p in args.datasets]
    else:
        data_dir = Path(__file__).resolve().parent / "data"
        paths = sorted(p for p in data_dir.glob("level*.json"))

    for path in paths:
        problem = SeatingProblem.from_json_file(path)
        greedy_sol = solve_greedy(problem)
        cpsat_sol = solve_cpsat(problem)
        print_comparison(problem, greedy_sol, cpsat_sol)


if __name__ == "__main__":
    main()
