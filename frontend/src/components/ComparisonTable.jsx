import { Trophy } from 'lucide-react'

function StatusPill({ status }) {
  if (!status || status === '—') return <span className="text-[#a58476]">—</span>
  const styles = {
    OPTIMAL: 'bg-emerald-100 text-emerald-800 border-emerald-300',
    FEASIBLE: 'bg-[#eef0fb] text-[#1f2a68] border-[#c7cdf0]',
    INFEASIBLE: 'bg-red-100 text-red-800 border-red-300',
    FAILED: 'bg-amber-100 text-amber-800 border-amber-300',
  }
  const cls = styles[status] || 'bg-[#f5e7dc] text-[#5e382b] border-[#dfbfa9]'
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
      label: 'Allocation outcome',
      greedy: fmt(greedy, (s) => (s.allocation_status || '—').toUpperCase()),
      cpsat: fmt(cpsat, (s) => (s.allocation_status || '—').toUpperCase()),
    },
    {
      label: 'Allocated guests',
      greedy: fmt(greedy, (s) => s.allocated_count),
      cpsat: fmt(cpsat, (s) => s.allocated_count),
      higherIsBetter: true,
    },
    {
      label: 'Unallocated guests',
      greedy: fmt(greedy, (s) => s.unallocated_guest_ids?.length ?? s.breakdown?.unallocated_count ?? 0),
      cpsat: fmt(cpsat, (s) => s.unallocated_guest_ids?.length ?? s.breakdown?.unallocated_count ?? 0),
      lowerIsBetter: true,
    },
    {
      label: 'Wheelchair users seated',
      greedy: fmt(greedy, (s) =>
        s.resource_summary
          ? `${s.resource_summary.wheelchair_accommodated}/${s.resource_summary.wheelchair_requested}`
          : '—'
      ),
      cpsat: fmt(cpsat, (s) =>
        s.resource_summary
          ? `${s.resource_summary.wheelchair_accommodated}/${s.resource_summary.wheelchair_requested}`
          : '—'
      ),
    },
    {
      label: 'Elderly warm coverage',
      greedy: fmt(greedy, (s) =>
        s.resource_summary
          ? `${s.resource_summary.elderly_warm_satisfied}/${s.resource_summary.elderly_and_warm_requested}`
          : '—'
      ),
      cpsat: fmt(cpsat, (s) =>
        s.resource_summary
          ? `${s.resource_summary.elderly_warm_satisfied}/${s.resource_summary.elderly_and_warm_requested}`
          : '—'
      ),
    },
    {
      label: 'Movable heaters activated',
      greedy: fmt(greedy, (s) =>
        s.resource_summary
          ? `${s.resource_summary.movable_heaters_used}/${s.resource_summary.movable_heaters_available}`
          : (s.breakdown?.movable_heaters_used ?? 0)
      ),
      cpsat: fmt(cpsat, (s) =>
        s.resource_summary
          ? `${s.resource_summary.movable_heaters_used}/${s.resource_summary.movable_heaters_available}`
          : (s.breakdown?.movable_heaters_used ?? 0)
      ),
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
      label: 'Social group splits',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.social_group_splits ?? 0 : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.social_group_splits ?? 0 : '—')),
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
      label: 'Comfort prefs unmet (fan/shade)',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.comfort_unmet ?? 0 : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.comfort_unmet ?? 0 : '—')),
      lowerIsBetter: true,
    },
    {
      label: 'VIP distance penalty',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.vip_penalty ?? 0 : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.vip_penalty ?? 0 : '—')),
      lowerIsBetter: true,
    },
    {
      label: 'Social relationship score',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.relationship_score ?? 0 : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.relationship_score ?? 0 : '—')),
      higherIsBetter: true,
    },
    {
      label: 'Positive social bonds satisfied',
      greedy: fmt(greedy, (s) =>
        s.breakdown
          ? `${s.breakdown.positive_relationships_satisfied ?? 0}/${s.breakdown.positive_relationships_total ?? 0}`
          : '—'
      ),
      cpsat: fmt(cpsat, (s) =>
        s.breakdown
          ? `${s.breakdown.positive_relationships_satisfied ?? 0}/${s.breakdown.positive_relationships_total ?? 0}`
          : '—'
      ),
    },
    ...((greedy?.breakdown?.diplomacy_rules_total > 0 || cpsat?.breakdown?.diplomacy_rules_total > 0)
      ? [
          {
            label: 'Diplomacy rules satisfied',
            greedy: fmt(greedy, (s) =>
              s.breakdown
                ? `${s.breakdown.diplomacy_rules_satisfied ?? 0}/${s.breakdown.diplomacy_rules_total ?? 0}`
                : '—'
            ),
            cpsat: fmt(cpsat, (s) =>
              s.breakdown
                ? `${s.breakdown.diplomacy_rules_satisfied ?? 0}/${s.breakdown.diplomacy_rules_total ?? 0}`
                : '—'
            ),
          },
          {
            label: 'Diplomacy penalty',
            greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.diplomacy_penalty ?? 0 : '—')),
            cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.diplomacy_penalty ?? 0 : '—')),
            lowerIsBetter: true,
          },
        ]
      : []),
    {
      label: 'Total soft constraint penalty',
      greedy: fmt(greedy, (s) => (s.breakdown ? s.breakdown.total_penalty : '—')),
      cpsat: fmt(cpsat, (s) => (s.breakdown ? s.breakdown.total_penalty : '—')),
      emphasize: true,
      lowerIsBetter: true,
    },
    {
      label: 'Execution time (ms)',
      greedy: fmt(greedy, (s) => (s.solve_time_ms != null ? s.solve_time_ms.toFixed(2) : '—')),
      cpsat: fmt(cpsat, (s) => (s.solve_time_ms != null ? s.solve_time_ms.toFixed(2) : '—')),
    },
    {
      label: 'Model size (vars / constraints)',
      greedy: '—',
      cpsat: fmt(cpsat, (s) =>
        s.num_variables ? `${s.num_variables} / ${s.num_constraints}` : '—'
      ),
    },
  ]

  return (
    <section className="jaipur-card rounded-2xl overflow-hidden flex flex-col h-full">
      <div className="jaipur-card-header px-5 py-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-8 rounded-lg overflow-hidden border border-[#e06a92] shadow-xs shrink-0 bg-[#f8b3ca]">
            <img
              src="/jaipur/04-perfect-match.jpg"
              alt="Perfect Match Comparison"
              className="h-full w-full object-cover object-center"
            />
          </div>
          <div>
            <h2 className="font-royal text-lg font-bold text-[#7a1837] leading-tight">
              Algorithm Comparison
            </h2>
            <p className="text-[11px] text-[#7c5647]">
              Identical dataset &amp; objective (family split = 100, elderly without heater = 50)
            </p>
          </div>
        </div>

        {penaltySaved !== null && penaltySaved > 0 && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100/90 border border-amber-300 px-3 py-1 text-[11px] font-semibold text-amber-950">
            <Trophy className="h-3.5 w-3.5 text-amber-700" />
            CP-SAT saves {penaltySaved} pts
            {gPen > 0 ? ` (${Math.round((penaltySaved / gPen) * 100)}%)` : ''}
          </span>
        )}
      </div>

      <div className="overflow-x-auto flex-1">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#fbf1e8]/80 text-[#7c5647] border-b border-[#e5cab7]">
            <tr>
              <th className="px-5 py-2.5 font-semibold">Metric</th>
              <th className="px-5 py-2.5 font-semibold font-mono">Greedy Baseline</th>
              <th className="px-5 py-2.5 font-semibold font-mono text-[#9f1d45]">OR-Tools CP-SAT</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#f1e1d5]">
            {rows.map((r) => {
              const gNum = Number(r.greedy)
              const cNum = Number(r.cpsat)
              const cpsatWins =
                !Number.isNaN(gNum) &&
                !Number.isNaN(cNum) &&
                ((r.lowerIsBetter && cNum < gNum) || (r.higherIsBetter && cNum > gNum))
              return (
                <tr
                  key={r.label}
                  className={`${r.emphasize ? 'bg-[#fdf4ec]/70' : ''} hover:bg-[#fcecf1]/40 transition`}
                >
                  <td className="px-5 py-2.5 text-[#3e2218] font-medium">{r.label}</td>
                  <td className="px-5 py-2.5 font-mono text-[#6e4b3d]">
                    {r.isStatus ? <StatusPill status={r.greedy} /> : r.greedy}
                  </td>
                  <td className="px-5 py-2.5 font-mono font-semibold text-[#3b1521]">
                    {r.isStatus ? (
                      <StatusPill status={r.cpsat} />
                    ) : (
                      <span className={cpsatWins ? 'text-emerald-700 font-bold' : ''}>
                        {r.cpsat}
                        {cpsatWins && (
                          <span className="ml-1.5 inline-block rounded bg-emerald-100 border border-emerald-200 px-1.5 py-0.5 text-[9px] font-bold text-emerald-800 align-middle">
                            PERFECT MATCH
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
