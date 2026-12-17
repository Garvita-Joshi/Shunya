export default function ComparisonTable({ greedy, cpsat }) {
  const fmt = (sol, getter) => {
    if (!sol) return '—'
    const val = getter(sol)
    return val === null || val === undefined ? '—' : String(val)
  }

  const rows = [
    {
      label: 'Solver status',
      greedy: fmt(greedy, (s) => s.status),
      cpsat: fmt(cpsat, (s) => s.status),
      emphasize: true,
    },
    {
      label: 'Allocated guests',
      greedy: fmt(greedy, (s) => s.allocated_count),
      cpsat: fmt(cpsat, (s) => s.allocated_count),
    },
    {
      label: 'Unallocated guests',
      greedy: fmt(greedy, (s) => s.unallocated_guest_ids?.length ?? 0),
      cpsat: fmt(cpsat, (s) => s.unallocated_guest_ids?.length ?? 0),
    },
    {
      label: 'Hard constraint violations',
      greedy: fmt(greedy, (s) => s.hard_violation_count),
      cpsat: fmt(cpsat, (s) => s.hard_violation_count),
    },
    {
      label: 'Family splits (extra tables)',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.family_splits : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.family_splits : '—')),
    },
    {
      label: 'Elderly without heater',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.elderly_without_heater : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.elderly_without_heater : '—')),
    },
    {
      label: 'Total soft constraint penalty',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.total_penalty : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.total_penalty : '—')),
      emphasize: true,
    },
    {
      label: 'Execution time (ms)',
      greedy: fmt(greedy, (s) => s.solve_time_ms.toFixed(2)),
      cpsat: fmt(cpsat, (s) => s.solve_time_ms.toFixed(2)),
    },
  ]

  return (
    <section className="rounded-lg border border-zinc-200 bg-white overflow-hidden">
      <div className="border-b border-zinc-200 px-5 py-3.5">
        <h2 className="text-sm font-semibold text-zinc-900">Algorithm Comparison</h2>
        <p className="text-xs text-zinc-500 mt-0.5">
          Both algorithms run on the exact same input dataset and objective function (family split = 100, elderly without heater = 50).
        </p>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-zinc-50 text-zinc-600 border-b border-zinc-200">
            <tr>
              <th className="px-5 py-2.5 font-medium">Metric</th>
              <th className="px-5 py-2.5 font-medium font-mono">Greedy</th>
              <th className="px-5 py-2.5 font-medium font-mono">OR-Tools CP-SAT</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100">
            {rows.map((r) => (
              <tr key={r.label} className={r.emphasize ? 'bg-zinc-50/50' : ''}>
                <td className="px-5 py-2.5 text-zinc-700 font-medium">{r.label}</td>
                <td className="px-5 py-2.5 font-mono text-zinc-800">{r.greedy}</td>
                <td className="px-5 py-2.5 font-mono font-semibold text-zinc-950">{r.cpsat}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
