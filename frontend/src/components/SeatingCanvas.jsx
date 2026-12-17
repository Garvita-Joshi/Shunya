import { useMemo, useState } from 'react'

// Subtle, muted family colour palette suitable for a minimal developer tool
const FAMILY_PALETTE = [
  '#4f46e5', // indigo
  '#0d9488', // teal
  '#0284c7', // sky
  '#7c3aed', // violet
  '#d97706', // amber
  '#059669', // emerald
  '#db2777', // rose
  '#475569', // slate
]

function getFamilyColor(familyId, familyOrder) {
  if (!familyId) return '#71717a' // neutral zinc for solo guests
  const idx = familyOrder.indexOf(familyId)
  return FAMILY_PALETTE[(idx >= 0 ? idx : 0) % FAMILY_PALETTE.length]
}

export default function SeatingCanvas({
  problem,
  greedy,
  cpsat,
  activeView,
  onSelectView,
}) {
  const [hoveredGuest, setHoveredGuest] = useState(null)

  const solution = activeView === 'cpsat' ? cpsat : greedy
  const tables = problem?.tables || []
  const guests = problem?.guests || []

  const guestMap = useMemo(() => {
    const m = new Map()
    guests.forEach((g) => m.set(g.id, g))
    return m
  }, [guests])

  const familyOrder = useMemo(() => {
    const seen = []
    guests.forEach((g) => {
      if (g.family_id && !seen.includes(g.family_id)) seen.push(g.family_id)
    })
    return seen
  }, [guests])

  const guestsByTable = useMemo(() => {
    const map = new Map()
    tables.forEach((t) => map.set(t.id, []))
    if (solution?.assignments) {
      Object.entries(solution.assignments).forEach(([gidStr, tid]) => {
        const g = guestMap.get(Number(gidStr))
        if (g && map.has(tid)) map.get(tid).push(g)
      })
    }
    map.forEach((list) => {
      list.sort((a, b) => {
        const fa = a.family_id || 'ZZZ'
        const fb = b.family_id || 'ZZZ'
        if (fa !== fb) return fa.localeCompare(fb)
        return a.id - b.id
      })
    })
    return map
  }, [tables, solution, guestMap])

  const unallocatedGuests = useMemo(() => {
    if (!solution) return []
    const ids = solution.unallocated_guest_ids || []
    return ids.map((id) => guestMap.get(id)).filter(Boolean)
  }, [solution, guestMap])

  const isCpsatProvenInfeasible =
    activeView === 'cpsat' && solution?.status === 'INFEASIBLE'
  const isCpsatTimeoutOrUnknown =
    activeView === 'cpsat' &&
    solution &&
    !['OPTIMAL', 'FEASIBLE', 'INFEASIBLE'].includes(solution.status)
  const isGreedyFailed =
    activeView === 'greedy' && solution && !solution.feasible

  // SVG Layout
  const cols = Math.min(Math.max(1, tables.length), 3)
  const rows = Math.max(1, Math.ceil(tables.length / cols))
  const cellW = 240
  const cellH = 225
  const padX = 24
  const padY = 20
  const svgW = Math.max(540, cols * cellW + padX * 2)
  const svgH = rows * cellH + padY * 2
  const tableR = 46
  const seatOrbitR = 74
  const seatR = 13

  const hoveredFamily = hoveredGuest?.family_id || null
  const hoveredConflictSet = new Set(hoveredGuest?.conflicts || [])

  return (
    <section className="rounded-lg border border-zinc-200 bg-white overflow-hidden">
      {/* Header + Solver Switcher */}
      <div className="border-b border-zinc-200 px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900">Seating Visualisation</h2>
          <p className="text-xs text-zinc-500 mt-0.5">
            Top-down table layout coloured by family. Hover any seat for guest details.
          </p>
        </div>

        <div className="inline-flex rounded-md border border-zinc-200 bg-zinc-50 p-0.5 text-xs">
          <button
            type="button"
            disabled={!cpsat}
            onClick={() => onSelectView('cpsat')}
            className={`rounded px-3 py-1 font-medium transition ${
              activeView === 'cpsat'
                ? 'bg-white text-zinc-900 shadow-xs border border-zinc-200'
                : 'text-zinc-500 hover:text-zinc-800 disabled:opacity-40'
            }`}
          >
            CP-SAT {cpsat ? `(${cpsat.status})` : ''}
          </button>
          <button
            type="button"
            disabled={!greedy}
            onClick={() => onSelectView('greedy')}
            className={`rounded px-3 py-1 font-medium transition ${
              activeView === 'greedy'
                ? 'bg-white text-zinc-900 shadow-xs border border-zinc-200'
                : 'text-zinc-500 hover:text-zinc-800 disabled:opacity-40'
            }`}
          >
            Greedy {greedy ? `(${greedy.status})` : ''}
          </button>
        </div>
      </div>

      {/* Empty state before running */}
      {!solution && (
        <div className="px-6 py-16 text-center text-xs text-zinc-500">
          Run <strong className="text-zinc-800">Greedy</strong>,{' '}
          <strong className="text-zinc-800">CP-SAT</strong>, or{' '}
          <strong className="text-zinc-800">Compare Both</strong> above to compute and inspect seating assignments.
        </div>
      )}

      {/* CP-SAT Proven Infeasible — do NOT render fake arrangement */}
      {isCpsatProvenInfeasible && (
        <div className="p-5">
          <div className="rounded-md border border-red-200 bg-red-50/70 p-4">
            <div className="text-xs font-semibold uppercase tracking-wide text-red-700">
              CP-SAT Status: INFEASIBLE (Proven)
            </div>
            <p className="mt-1 text-sm text-zinc-800">
              No valid seating arrangement exists that satisfies all hard constraints simultaneously. No arrangement is generated.
            </p>
            {solution.diagnostics?.length > 0 && (
              <ul className="mt-2.5 space-y-1 text-xs text-zinc-700 list-disc pl-4">
                {solution.diagnostics.map((d, i) => (
                  <li key={i}>
                    <span className="font-mono font-medium text-red-700">[{d.code}]</span>{' '}
                    {d.message} <span className="text-zinc-600">{d.suggestion}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {/* CP-SAT Timeout / Unknown Status */}
      {isCpsatTimeoutOrUnknown && (
        <div className="p-5">
          <div className="rounded-md border border-amber-200 bg-amber-50/70 p-4">
            <div className="text-xs font-semibold uppercase tracking-wide text-amber-800">
              CP-SAT Status: {solution.status} (Not Proven Infeasible)
            </div>
            <p className="mt-1 text-sm text-zinc-800">
              The solver stopped without finding a solution or proving infeasibility (e.g., time limit reached).
            </p>
            {solution.diagnostics?.map((d, i) => (
              <p key={i} className="mt-1 text-xs text-zinc-600">
                {d.message} {d.suggestion}
              </p>
            ))}
          </div>
        </div>
      )}

      {/* Greedy Failed Notice — explicitly distinguishes heuristic failure from infeasibility proof */}
      {isGreedyFailed && (
        <div className="px-5 pt-4">
          <div className="rounded-md border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-zinc-800">
            <span className="font-semibold text-amber-900">
              Greedy Status: {solution.status} — Not proof of infeasibility.
            </span>{' '}
            {solution.diagnostics?.[0]?.message ||
              'Greedy could not place all guests under its sequential ordering.'}{' '}
            Run CP-SAT to determine whether a valid solution exists.
          </div>
        </div>
      )}

      {/* Top-down SVG Seating Arrangement (hidden if CP-SAT proved infeasible or timed out without assignments) */}
      {solution && !isCpsatProvenInfeasible && !isCpsatTimeoutOrUnknown && (
        <>
          <div className="px-5 py-2.5 border-b border-zinc-100 bg-zinc-50/60 flex flex-wrap items-center justify-between gap-2 text-[11px] text-zinc-600">
            <div className="flex flex-wrap items-center gap-3">
              <span>Circle colour = Family group</span>
              <span className="inline-flex items-center gap-1">
                <span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-zinc-900 bg-white" />
                Double ring = Wheelchair
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="font-mono font-semibold text-zinc-800">E</span> = Elderly
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="font-mono font-semibold text-zinc-800">W</span> = Wheelchair
              </span>
            </div>
            <div className="font-mono text-zinc-500">
              Allocated: {solution.allocated_count}/{guests.length}
            </div>
          </div>

          <div className="overflow-x-auto p-4 bg-white">
            <svg
              viewBox={`0 0 ${svgW} ${svgH}`}
              className="mx-auto w-full h-auto"
              style={{ maxHeight: '460px' }}
            >
              {tables.map((table, idx) => {
                const col = idx % cols
                const row = Math.floor(idx / cols)
                const cx = padX + col * cellW + cellW / 2
                const cy = padY + row * cellH + cellH / 2
                const seated = guestsByTable.get(table.id) || []
                const slots = Math.max(table.capacity, seated.length)
                const overCap = seated.length > table.capacity

                return (
                  <g key={table.id} transform={`translate(${cx}, ${cy})`}>
                    {/* Table Surface */}
                    <circle
                      r={tableR}
                      fill={overCap ? '#fef2f2' : '#fafafa'}
                      stroke={
                        overCap
                          ? '#dc2626'
                          : table.accessible
                            ? '#4f46e5'
                            : '#d4d4d8'
                      }
                      strokeWidth={table.accessible ? '2' : '1.5'}
                      strokeDasharray={table.accessible ? '4 2' : undefined}
                    />

                    {/* Table ID & Occupancy */}
                    <text
                      y="-10"
                      textAnchor="middle"
                      fontSize="13"
                      fontWeight="600"
                      fill="#18181b"
                    >
                      Table {table.id}
                    </text>
                    <text
                      y="6"
                      textAnchor="middle"
                      fontSize="11"
                      fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                      fill={overCap ? '#dc2626' : '#52525b'}
                    >
                      {seated.length}/{table.capacity}
                    </text>
                    <text
                      y="21"
                      textAnchor="middle"
                      fontSize="9"
                      fill="#71717a"
                    >
                      {[
                        table.near_heater ? 'Heater' : null,
                        table.accessible ? 'Accessible' : null,
                      ]
                        .filter(Boolean)
                        .join(' · ') || 'Standard'}
                    </text>

                    {/* Seats around circumference */}
                    {Array.from({ length: slots }).map((_, seatIdx) => {
                      const angle =
                        (2 * Math.PI * seatIdx) / Math.max(1, slots) - Math.PI / 2
                      const sx = Math.cos(angle) * seatOrbitR
                      const sy = Math.sin(angle) * seatOrbitR
                      const guest = seated[seatIdx] || null

                      const isSameFamily =
                        guest && hoveredFamily && guest.family_id === hoveredFamily
                      const isConflict =
                        guest &&
                        hoveredGuest &&
                        (hoveredConflictSet.has(guest.id) ||
                          (guest.conflicts || []).includes(hoveredGuest.id))

                      const fill = guest
                        ? getFamilyColor(guest.family_id, familyOrder)
                        : '#f4f4f5'

                      const badge = guest
                        ? `${guest.wheelchair ? 'W' : ''}${guest.elderly ? 'E' : ''}` ||
                          (guest.family_id ? guest.family_id.replace('F0', 'F') : String(guest.id % 100))
                        : ''

                      return (
                        <g
                          key={seatIdx}
                          transform={`translate(${sx}, ${sy})`}
                          className={guest ? 'cursor-pointer' : ''}
                          onMouseEnter={() =>
                            guest && setHoveredGuest({ ...guest, tableId: table.id })
                          }
                          onMouseLeave={() => setHoveredGuest(null)}
                        >
                          {isSameFamily && (
                            <circle
                              r={seatR + 4}
                              fill="none"
                              stroke="#4f46e5"
                              strokeWidth="2"
                            />
                          )}
                          {isConflict && (
                            <circle
                              r={seatR + 4}
                              fill="rgba(220, 38, 38, 0.14)"
                              stroke="#dc2626"
                              strokeWidth="2"
                            />
                          )}
                          {guest?.wheelchair && (
                            <circle
                              r={seatR + 2}
                              fill="none"
                              stroke="#18181b"
                              strokeWidth="1.5"
                            />
                          )}
                          <circle
                            r={seatR}
                            fill={fill}
                            stroke={guest ? '#ffffff' : '#d4d4d8'}
                            strokeWidth="1.5"
                            strokeDasharray={!guest ? '2 2' : undefined}
                          />
                          {guest && (
                            <text
                              y="3.5"
                              textAnchor="middle"
                              fontSize="8.5"
                              fontWeight="600"
                              fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                              fill="#ffffff"
                              pointerEvents="none"
                            >
                              {badge}
                            </text>
                          )}
                        </g>
                      )
                    })}
                  </g>
                )
              })}
            </svg>
          </div>

          {/* Hover Detail Bar */}
          <div className="min-h-[38px] border-t border-zinc-100 bg-zinc-50/70 px-5 py-2 text-xs flex flex-wrap items-center justify-between gap-2">
            {hoveredGuest ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-zinc-500">#{hoveredGuest.id}</span>
                  <span className="font-semibold text-zinc-900">{hoveredGuest.name}</span>
                  <span className="rounded bg-zinc-200/80 px-1.5 py-0.5 font-mono text-[11px] text-zinc-700">
                    Table {hoveredGuest.tableId}
                  </span>
                  {hoveredGuest.family_id && (
                    <span className="rounded bg-indigo-50 border border-indigo-200 px-1.5 py-0.5 font-mono text-[11px] text-indigo-700">
                      Family {hoveredGuest.family_id}
                    </span>
                  )}
                  {hoveredGuest.elderly && (
                    <span className="rounded bg-zinc-100 border border-zinc-200 px-1.5 py-0.5 text-[11px] text-zinc-700">
                      Elderly (prefers heater)
                    </span>
                  )}
                  {hoveredGuest.wheelchair && (
                    <span className="rounded bg-zinc-900 px-1.5 py-0.5 text-[11px] text-white">
                      Wheelchair (requires accessible)
                    </span>
                  )}
                </div>
                {hoveredGuest.conflicts?.length > 0 && (
                  <span className="font-mono text-[11px] text-red-600">
                    Conflicts: {hoveredGuest.conflicts.map((c) => `#${c}`).join(', ')}
                  </span>
                )}
              </>
            ) : (
              <span className="text-zinc-500">
                Hover over a guest circle to view name, family highlight, and conflict pairs.
              </span>
            )}
          </div>
        </>
      )}

      {/* Unallocated Guests Panel (shown whenever any guest is unallocated) */}
      {solution && unallocatedGuests.length > 0 && (
        <div className="border-t border-zinc-200 bg-zinc-50 px-5 py-3.5">
          <div className="text-xs font-semibold text-zinc-900 mb-2">
            Unallocated Guests ({unallocatedGuests.length})
          </div>
          <div className="flex flex-wrap gap-1.5">
            {unallocatedGuests.map((g) => (
              <span
                key={g.id}
                className="inline-flex items-center gap-1.5 rounded-md border border-red-200 bg-white px-2.5 py-1 text-xs text-zinc-800"
              >
                <span className="font-mono text-zinc-500">#{g.id}</span>
                <span className="font-medium">{g.name}</span>
                {g.family_id && (
                  <span className="font-mono text-[10px] text-zinc-500">({g.family_id})</span>
                )}
                {g.wheelchair && (
                  <span className="rounded bg-zinc-900 px-1 text-[10px] text-white">W</span>
                )}
                {g.elderly && (
                  <span className="rounded bg-zinc-200 px-1 text-[10px] text-zinc-700">E</span>
                )}
              </span>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}
