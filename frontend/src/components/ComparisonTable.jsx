import { BarChart3, Trophy } from 'lucide-react'

function StatusPill({ status }) {
  if (!status || status === '—') return <span className="text-slate-400">—</span>
  const styles = {
    OPTIMAL: 'bg-emerald-100 text-emerald-800 border-emerald-200',
    FEASIBLE: 'bg-indigo-100 text-indigo-800 border-indigo-200',
    INFEASIBLE: 'bg-red-100 text-red-800 border-red-200',
    FAILED: 'bg-amber-100 text-amber-800 border-amber-200',
  }
  const cls = styles[status] || 'bg-slate-100 text-slate-700 border-slate-200'
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-mono font-bold ${cls}`}>
      {status}
    </span>
  )
}

export default function ComparisonTable({ greedy, cpsat }) {
  const fmt = (sol, getter) => {
    if (!sol) return '—'
    const val = getter(sol)
    return val === null || val === undefined ? '—' : String(val)
  }

  const gPen = greedy?.breakdown?.total_penalty
  const cPen = cpsat?.breakdown?.total_penalty
  const penaltySaved =
    greedy?.feasible && cpsat?.feasible && typeof gPen === 'number' && typeof cPen === 'number'
      ? gPen - cPen
      : null

  const rows = [
    {
      label: 'Solver status',
      greedy: fmt(greedy, (s) => s.status),
      cpsat: fmt(cpsat, (s) => s.status),
      isStatus: true,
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
      lowerIsBetter: true,
    },
    {
      label: 'Hard constraint violations',
      greedy: fmt(greedy, (s) => s.hard_violation_count),
      cpsat: fmt(cpsat, (s) => s.hard_violation_count),
      lowerIsBetter: true,
    },
    {
      label: 'Family splits (extra tables)',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.family_splits : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.family_splits : '—')),
      lowerIsBetter: true,
    },
    {
      label: 'Elderly without heater',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.elderly_without_heater : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.elderly_without_heater : '—')),
      lowerIsBetter: true,
    },
    {
      label: 'Warm preferences unmet',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.warm_pref_unmet ?? 0 : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.warm_pref_unmet ?? 0 : '—')),
      lowerIsBetter: true,
    },
    {
      label: 'Total soft constraint penalty',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.total_penalty : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.total_penalty : '—')),
      emphasize: true,
      lowerIsBetter: true,
    },
    {
      label: 'Execution time (ms)',
      greedy: fmt(greedy, (s) => s.solve_time_ms.toFixed(2)),
      cpsat: fmt(cpsat, (s) => s.solve_time_ms.toFixed(2)),
    },
  ]

  return (
    <section className="rounded-2xl border border-slate-200/90 bg-white shadow-xs overflow-hidden flex flex-col h-full">
      <div className="border-b border-slate-200/80 px-5 py-4 flex flex-wrap items-center justify-between gap-3 bg-slate-50/50">
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 rounded-lg bg-indigo-50 border border-indigo-200/80 text-indigo-700 flex items-center justify-center shrink-0">
            <BarChart3 className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900">Algorithm Comparison</h2>
            <p className="text-[11px] text-slate-500">
              Identical dataset &amp; objective (family split = 100, elderly without heater = 50)
            </p>
          </div>
        </div>

        {penaltySaved !== null && penaltySaved > 0 && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 border border-amber-200 px-3 py-1 text-[11px] font-semibold text-amber-900">
            <Trophy className="h-3.5 w-3.5 text-amber-600" />
            CP-SAT reduces penalty by {penaltySaved} pts
            {gPen > 0 ? ` (${Math.round((penaltySaved / gPen) * 100)}%)` : ''}
          </span>
        )}
      </div>

      <div className="overflow-x-auto flex-1">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50/80 text-slate-500 border-b border-slate-200">
            <tr>
              <th className="px-5 py-2.5 font-semibold">Metric</th>
              <th className="px-5 py-2.5 font-semibold font-mono">Greedy Baseline</th>
              <th className="px-5 py-2.5 font-semibold font-mono text-indigo-700">OR-Tools CP-SAT</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => {
              const gNum = Number(r.greedy)
              const cNum = Number(r.cpsat)
              const cpsatWins =
                r.lowerIsBetter &&
                !Number.isNaN(gNum) &&
                !Number.isNaN(cNum) &&
                cNum < gNum
              return (
                <tr
                  key={r.label}
                  className={`${r.emphasize ? 'bg-slate-50/60' : ''} hover:bg-indigo-50/20 transition`}
                >
                  <td className="px-5 py-2.5 text-slate-700 font-medium">{r.label}</td>
                  <td className="px-5 py-2.5 font-mono text-slate-700">
                    {r.isStatus ? <StatusPill status={r.greedy} /> : r.greedy}
                  </td>
                  <td className="px-5 py-2.5 font-mono font-semibold text-slate-950">
                    {r.isStatus ? (
                      <StatusPill status={r.cpsat} />
                    ) : (
                      <span className={cpsatWins ? 'text-emerald-700 font-bold' : ''}>
                        {r.cpsat}
                        {cpsatWins && (
                          <span className="ml-1.5 inline-block rounded bg-emerald-100 px-1.5 py-0.5 text-[9px] font-bold text-emerald-800 align-middle">
                            BETTER
                          </span>
                        )}
                      </span>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
