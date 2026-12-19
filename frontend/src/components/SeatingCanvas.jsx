import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, CircleDot, Flame, LayoutGrid, Accessibility, ZoomIn, ZoomOut } from 'lucide-react'

const FAMILY_PALETTE = [
  '#4f46e5', // indigo
  '#0d9488', // teal
  '#0284c7', // sky
  '#7c3aed', // violet
  '#d97706', // amber
  '#059669', // emerald
  '#db2777', // rose
  '#ea580c', // orange
  '#2563eb', // blue
  '#475569', // slate
]

function getFamilyColor(familyId, familyIndexMap) {
  if (!familyId || !(familyIndexMap instanceof Map)) return '#64748b'
  const idx = familyIndexMap.get(familyId) ?? 0
  return FAMILY_PALETTE[idx % FAMILY_PALETTE.length]
}

const CARDS_PER_PAGE = 48

export default function SeatingCanvas({
  problem,
  greedy,
  cpsat,
  activeView,
  onSelectView,
  onInspectGuest,
}) {
  const [hoveredGuest, setHoveredGuest] = useState(null)
  const [highlightedFamily, setHighlightedFamily] = useState(null)
  const [cardPage, setCardPage] = useState(0)
  const [tableFilter, setTableFilter] = useState('')
  const [svgZoom, setSvgZoom] = useState(1)

  const tables = problem?.tables || []
  const guests = problem?.guests || []

  // Auto-select Table Cards view for larger weddings (> 8 tables) so everything stays compact & scannable
  const [layoutMode, setLayoutMode] = useState(tables.length > 8 ? 'cards' : 'svg')
  useEffect(() => {
    setLayoutMode(tables.length > 8 ? 'cards' : 'svg')
    setHighlightedFamily(null)
    setHoveredGuest(null)
    setCardPage(0)
    setTableFilter('')
    setSvgZoom(1)
  }, [problem?.name, tables.length])

  const solution = activeView === 'cpsat' ? cpsat : greedy

  const guestMap = useMemo(() => {
    const m = new Map()
    guests.forEach((g) => m.set(g.id, g))
    return m
  }, [guests])

  const familyOrder = useMemo(() => {
    const seen = new Set()
    const order = []
    guests.forEach((g) => {
      if (g.family_id && !seen.has(g.family_id)) {
        seen.add(g.family_id)
        order.push(g.family_id)
      }
    })
    return order
  }, [guests])

  const familyIndexMap = useMemo(() => {
    const map = new Map()
    familyOrder.forEach((fid, idx) => map.set(fid, idx))
    return map
  }, [familyOrder])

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

  const filteredTables = useMemo(() => {
    const q = tableFilter.trim().toLowerCase()
    if (!q) return tables
    return tables.filter((t) => {
      if (`t${t.id}`.includes(q) || `table ${t.id}`.includes(q) || String(t.id) === q) {
        return true
      }
      const seated = guestsByTable.get(t.id) || []
      return seated.some(
        (g) =>
          String(g.id).includes(q) ||
          (g.name || '').toLowerCase().includes(q) ||
          (g.family_id || '').toLowerCase().includes(q)
      )
    })
  }, [tables, tableFilter, guestsByTable])

  const totalCardPages = Math.max(1, Math.ceil(filteredTables.length / CARDS_PER_PAGE))
  const safeCardPage = Math.min(cardPage, totalCardPages - 1)
  const visibleCardTables = useMemo(
    () =>
      filteredTables.slice(
        safeCardPage * CARDS_PER_PAGE,
        (safeCardPage + 1) * CARDS_PER_PAGE
      ),
    [filteredTables, safeCardPage]
  )

  const unallocatedGuests = useMemo(() => {
    if (!solution) return []
    const ids =
      solution.unallocated_guest_ids ||
      (solution.unallocated_guests || []).map((item) => item?.guest_id).filter((id) => id != null)
    return ids.map((id) => guestMap.get(Number(id))).filter(Boolean)
  }, [solution, guestMap])

  const heaterSet = useMemo(
    () => new Set((solution?.heater_assignments || []).map((tid) => Number(tid))),
    [solution?.heater_assignments]
  )

  const unallocDetailsMap = useMemo(() => {
    const m = new Map()
    ;(solution?.unallocated_guests || []).forEach((item) => {
      if (item?.guest_id != null) m.set(Number(item.guest_id), item)
    })
    return m
  }, [solution?.unallocated_guests])

  const resSummary = solution?.resource_summary || null
  const isPartialOutcome =
    solution?.allocation_status === 'partial' ||
    (solution?.feasible && unallocatedGuests.length > 0)

  const isCpsatProvenInfeasible =
    activeView === 'cpsat' && solution?.status === 'INFEASIBLE'
  const isCpsatTimeoutOrUnknown =
    activeView === 'cpsat' &&
    solution &&
    !['OPTIMAL', 'FEASIBLE', 'INFEASIBLE'].includes(solution.status)
  const isGreedyFailed =
    activeView === 'greedy' && solution && !solution.feasible

  // Compact, proportional SVG Layout (never stretches tables into giant circles on wide screens)
  const cols = tables.length <= 4 ? Math.max(1, tables.length) : 4
  const rows = Math.max(1, Math.ceil(tables.length / cols))
  const cellW = 192
  const cellH = 186
  const padX = 16
  const padY = 14
  const svgW = cols * cellW + padX * 2
  const svgH = rows * cellH + padY * 2
  const tableR = 38
  const seatOrbitR = 62
  const seatR = 11.5
  const allocatedCount = solution?.allocated_count ?? Object.keys(solution?.assignments || {}).length

  const activeFamilyFocus = hoveredGuest?.family_id || highlightedFamily
  const hoveredConflictSet = new Set(hoveredGuest?.conflicts || [])

  return (
    <section className="jaipur-card rounded-2xl overflow-hidden">
      {/* Header + Controls */}
      <div className="jaipur-card-header px-5 py-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl overflow-hidden border border-[#e59cb6] shadow-xs shrink-0 bg-[#f9d7e4]">
            <img
              src="/jaipur/08-pink-arches.jpg"
              alt="Jaipur Pink Palace Courtyard"
              className="h-full w-full object-cover object-center"
            />
          </div>
          <div>
            <h2 className="font-royal text-xl font-bold text-[#7a1837] leading-tight">
              Royal Darbar Seating Floor Plan
            </h2>
            <p className="text-[11px] text-[#7c5647] mt-0.5">
              Colour-coded by family group. Hover any seat to highlight relatives; <strong>click any guest</strong> for &ldquo;Why this seat?&rdquo; &amp; counterfactuals.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {solution && !isCpsatProvenInfeasible && !isCpsatTimeoutOrUnknown && (
            <>
              <div className="inline-flex rounded-lg border border-[#e2c2ad] bg-white/90 p-0.5 text-xs">
                <button
                  type="button"
                  disabled={tables.length > 60}
                  title={tables.length > 60 ? 'Floor Plan SVG is available for up to 60 tables; use Table Cards for mega weddings' : ''}
                  onClick={() => setLayoutMode('svg')}
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition disabled:opacity-40 cursor-pointer ${
                    layoutMode === 'svg'
                      ? 'bg-[#7a1837] text-[#fff8f0]'
                      : 'text-[#6e4b3d] hover:text-[#7a1837]'
                  }`}
                >
                  <CircleDot className="h-3.5 w-3.5" /> Floor Plan
                </button>
                <button
                  type="button"
                  onClick={() => setLayoutMode('cards')}
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition cursor-pointer ${
                    layoutMode === 'cards'
                      ? 'bg-[#7a1837] text-[#fff8f0]'
                      : 'text-[#6e4b3d] hover:text-[#7a1837]'
                  }`}
                >
                  <LayoutGrid className="h-3.5 w-3.5" /> Table Cards
                </button>
              </div>

              {layoutMode === 'svg' && (
                <div className="inline-flex items-center rounded-lg border border-[#e2c2ad] bg-white/90 p-0.5 text-[11px] font-mono text-[#6e4b3d]">
                  <button
                    type="button"
                    aria-label="Zoom out floor plan"
                    disabled={svgZoom <= 0.75}
                    onClick={() => setSvgZoom((z) => Math.max(0.75, Number((z - 0.15).toFixed(2))))}
                    className="rounded px-1.5 py-1 hover:bg-[#fdf0f5] disabled:opacity-35 cursor-pointer"
                  >
                    <ZoomOut className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setSvgZoom(1)}
                    title="Reset zoom to 100%"
                    className="px-1.5 py-0.5 font-semibold hover:text-[#7a1837] cursor-pointer"
                  >
                    {Math.round(svgZoom * 100)}%
                  </button>
                  <button
                    type="button"
                    aria-label="Zoom in floor plan"
                    disabled={svgZoom >= 1.45}
                    onClick={() => setSvgZoom((z) => Math.min(1.45, Number((z + 0.15).toFixed(2))))}
                    className="rounded px-1.5 py-1 hover:bg-[#fdf0f5] disabled:opacity-35 cursor-pointer"
                  >
                    <ZoomIn className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}
            </>
          )}

          {greedy !== null ? (
            <div className="inline-flex rounded-lg border border-[#e2c2ad] bg-[#f7e7da]/85 p-0.5 text-xs">
              <button
                type="button"
                disabled={!cpsat}
                onClick={() => onSelectView('cpsat')}
                className={`rounded-md px-3 py-1 font-semibold transition cursor-pointer ${
                  activeView === 'cpsat'
                    ? 'bg-white text-[#9f1d45] shadow-xs'
                    : 'text-[#6e4b3d] hover:text-[#7a1837] disabled:opacity-40'
                }`}
              >
                CP-SAT {cpsat ? `(${cpsat.status})` : ''}
              </button>
              <button
                type="button"
                disabled={!greedy}
                onClick={() => onSelectView('greedy')}
                className={`rounded-md px-3 py-1 font-semibold transition cursor-pointer ${
                  activeView === 'greedy'
                    ? 'bg-white text-[#1f2a68] shadow-xs'
                    : 'text-[#6e4b3d] hover:text-[#7a1837] disabled:opacity-40'
                }`}
              >
                Greedy {greedy ? `(${greedy.status})` : ''}
              </button>
            </div>
          ) : (
            cpsat && (
              <span className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-mono text-[11px] font-bold text-emerald-800">
                CP-SAT · {cpsat.status}
              </span>
            )
          )}
        </div>
      </div>

      {/* Empty state before running — framed with Image 8 Pink Palace Arches */}
      {!solution && (
        <div
          className="relative px-6 py-16 text-center overflow-hidden"
          style={{
            backgroundImage:
              'linear-gradient(rgba(255, 248, 244, 0.80), rgba(255, 244, 239, 0.86)), url("/jaipur/08-pink-arches.jpg")',
            backgroundSize: 'cover',
            backgroundPosition: 'center',
          }}
        >
          <div className="mx-auto mb-3 h-20 w-16 jharokha-frame overflow-hidden border-2 border-[#d97706] shadow-md">
            <img
              src="/jaipur/08-pink-arches.jpg"
              alt="Jaipur Palace Courtyard"
              className="h-full w-full object-cover object-center"
            />
          </div>
          <p className="font-royal text-xl font-bold text-[#7a1837]">
            The Pink City Courtyard Awaits Your Guests
          </p>
          <p className="mt-1 text-xs text-[#6b4235] max-w-md mx-auto">
            Click <strong className="text-[#9f1d45]">Compare Both Solvers</strong> and generate and inspect the interactive table layout.
          </p>
        </div>
      )}

      {/* CP-SAT Proven Infeasible */}
      {isCpsatProvenInfeasible && (
        <div className="p-5">
          <div className="rounded-xl border border-red-200 bg-red-50/70 p-4 flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-red-600 shrink-0 mt-0.5" />
            <div>
              <div className="text-xs font-bold uppercase tracking-wide text-red-700">
                CP-SAT Status: INFEASIBLE (Mathematically Proven)
              </div>
              <p className="mt-1 text-sm text-slate-800">
                No valid seating arrangement exists that satisfies all hard constraints simultaneously. No arrangement is generated.
              </p>
              {solution.diagnostics?.length > 0 && (
                <ul className="mt-2.5 space-y-1 text-xs text-slate-700 list-disc pl-4">
                  {solution.diagnostics.map((d, i) => (
                    <li key={i}>
                      <span className="font-mono font-semibold text-red-700">[{d.code}]</span>{' '}
                      {d.message} <span className="text-slate-600">{d.suggestion}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}

      {/* CP-SAT Timeout / Unknown Status */}
      {isCpsatTimeoutOrUnknown && (
        <div className="p-5">
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4">
            <div className="text-xs font-bold uppercase tracking-wide text-amber-800">
              CP-SAT Status: {solution.status} (Not Proven Infeasible)
            </div>
            <p className="mt-1 text-sm text-slate-800">
              The solver stopped without finding a solution or proving infeasibility (e.g., time limit reached).
            </p>
            {solution.diagnostics?.map((d, i) => (
              <p key={i} className="mt-1 text-xs text-slate-600">
                {d.message} {d.suggestion}
              </p>
            ))}
          </div>
        </div>
      )}

      {/* Greedy Failed Notice */}
      {isGreedyFailed && (
        <div className="px-5 pt-4">
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-slate-800">
            <span className="font-bold text-amber-900">
              Greedy Status: {solution.status} — Not proof of infeasibility.
            </span>{' '}
            {solution.diagnostics?.[0]?.message ||
              'Greedy could not place all guests under its sequential ordering.'}{' '}
            Switch to or run CP-SAT to verify whether a valid seating plan exists.
          </div>
        </div>
      )}

      {/* Active Resource Utilization & Recommendations Banner */}
      {solution && !isCpsatProvenInfeasible && !isCpsatTimeoutOrUnknown && resSummary && (
        <div
          className={`border-b px-5 py-3 text-xs ${
            isPartialOutcome || resSummary.comfort_preferences_unmet > 0
              ? 'border-amber-200 bg-amber-50/70'
              : 'border-emerald-200/70 bg-emerald-50/40'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-3 font-medium text-slate-800">
              {resSummary.chairs_short > 0 && (
                <span className="rounded-lg border border-amber-300 bg-amber-100/90 px-2.5 py-1 text-[11px] font-bold text-amber-950">
                  {resSummary.tables_short} table(s) &amp; {resSummary.chairs_short} chair(s) insufficient
                </span>
              )}
              <span>
                Seated:{' '}
                <strong className="font-mono text-[#7a1837]">
                  {resSummary.allocated_guests}/{resSummary.total_active_guests}
                </strong>
                {resSummary.unallocated_guests_count > 0 && (
                  <span className="ml-1 rounded bg-amber-200/80 px-1.5 py-0.5 text-[10px] font-bold text-amber-950">
                    {resSummary.unallocated_guests_count} pending
                  </span>
                )}
              </span>
              <span>
                Wheelchair:{' '}
                <strong className="font-mono">
                  {resSummary.wheelchair_accommodated}/{resSummary.wheelchair_requested}
                </strong>
                <span className="text-[11px] text-slate-500">
                  {' '}(Bays: {resSummary.wheelchair_bays_used}/{resSummary.wheelchair_bays_available})
                </span>
              </span>
              <span>
                Warmth Covered:{' '}
                <strong className="font-mono">
                  {resSummary.elderly_warm_satisfied}/{resSummary.elderly_and_warm_requested}
                </strong>
                {resSummary.comfort_preferences_unmet > 0 && (
                  <span className="text-[11px] text-amber-800">
                    {' '}({resSummary.comfort_preferences_unmet} unmet comfort pref)
                  </span>
                )}
              </span>
              <span>
                Heaters:{' '}
                <strong className="font-mono">{resSummary.fixed_heated_tables}</strong> fixed
                {(resSummary.movable_heaters_available > 0 || resSummary.movable_heaters_used > 0) && (
                  <span className="ml-1 text-[11px] text-orange-800">
                    &middot; <strong className="font-mono">{resSummary.movable_heaters_used}/{resSummary.movable_heaters_available}</strong> movable
                  </span>
                )}
              </span>
            </div>
            {solution.allocation_mode && (
              <span className="rounded-full border border-slate-300 bg-white px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-slate-700">
                {solution.allocation_mode === 'best_possible' ? 'Best-Possible Mode' : 'Strict Mode'}
                {isPartialOutcome ? ' · Partial' : ''}
              </span>
            )}
          </div>
          {Array.isArray(resSummary.recommendations) && resSummary.recommendations.length > 0 && (
            <ul className="mt-2 space-y-0.5 border-t border-amber-200/70 pt-2 text-[11px] text-amber-950 list-disc pl-4">
              {resSummary.recommendations.map((rec, idx) => (
                <li key={idx}>
                  {typeof rec === 'string' ? (
                    rec
                  ) : (
                    <>
                      <strong>{rec.title}</strong>
                      {rec.detail ? ` — ${rec.detail}` : ''}
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Active Visualisation */}
      {solution && !isCpsatProvenInfeasible && !isCpsatTimeoutOrUnknown && (
        <>
          {/* Legend + Interactive Family Filter */}
          <div className="px-5 py-2.5 border-b border-slate-100 bg-slate-50/60 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
            <div className="flex flex-wrap items-center gap-3">
              <span className="inline-flex items-center gap-1">
                <span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-slate-900 bg-white" />
                Double ring = Wheelchair
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="font-mono font-bold text-slate-800">E</span> = Elderly
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="font-mono font-bold text-slate-800">W</span> = Wheelchair
              </span>
              {familyOrder.length > 0 && familyOrder.length <= 10 && (
                <div className="flex flex-wrap items-center gap-1.5 pl-2 border-l border-slate-200">
                  {familyOrder.map((fid) => {
                    const color = getFamilyColor(fid, familyIndexMap)
                    const active = highlightedFamily === fid
                    return (
                      <button
                        key={fid}
                        type="button"
                        onClick={() => setHighlightedFamily(active ? null : fid)}
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold border transition ${
                          active
                            ? 'bg-slate-900 text-white border-slate-900'
                            : 'bg-white text-slate-700 border-slate-200 hover:border-slate-400'
                        }`}
                      >
                        <span
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: color }}
                        />
                        {fid}
                      </button>
                    )
                  })}
                </div>
              )}
            </div>
            <div className="font-mono text-slate-500">
              Allocated: <strong className="text-slate-900">{allocatedCount}</strong>/{guests.length}
            </div>
          </div>

          {/* VIEW A: COMPACT TOP-DOWN FLOOR PLAN SVG */}
          {layoutMode === 'svg' ? (
            <div
              className="overflow-auto px-4 py-3 max-h-[420px]"
              style={{
                backgroundImage:
                  'linear-gradient(rgba(255, 250, 247, 0.89), rgba(255, 245, 242, 0.92)), url("/jaipur/08-pink-arches.jpg")',
                backgroundSize: 'cover',
                backgroundPosition: 'center',
              }}
            >
              <svg
                viewBox={`0 0 ${svgW} ${svgH}`}
                width={Math.round(svgW * svgZoom)}
                height={Math.round(svgH * svgZoom)}
                className="mx-auto block h-auto"
                style={{ maxWidth: svgZoom <= 1 ? '100%' : 'none' }}
              >
                {tables.map((table, idx) => {
                  const col = idx % cols
                  const row = Math.floor(idx / cols)
                  const cx = padX + col * cellW + cellW / 2
                  const cy = padY + row * cellH + cellH / 2
                  const seated = guestsByTable.get(table.id) || []
                  const usedSpace = seated.reduce((sum, g) => sum + Math.max(1, Number(g.space_required || 1)), 0)
                  const reserved = Math.max(0, Number(table.reserved_seats || 0))
                  const allocatableCap = Math.max(0, table.capacity - reserved)
                  const slots = Math.max(table.capacity, seated.length)
                  const overCap = usedSpace > allocatableCap

                  return (
                    <g key={table.id} transform={`translate(${cx}, ${cy})`}>
                      {/* Subtle Table Halo */}
                      <circle
                        r={tableR + 4}
                        fill="none"
                        stroke={table.near_heater ? 'rgba(245, 158, 11, 0.25)' : 'transparent'}
                        strokeWidth="6"
                      />
                      {/* Table Surface */}
                      <circle
                        r={tableR}
                        fill={overCap ? '#fef2f2' : '#f8fafc'}
                        stroke={
                          overCap
                            ? '#dc2626'
                            : table.accessible
                              ? '#4f46e5'
                              : '#cbd5e1'
                        }
                        strokeWidth={table.accessible ? '2.2' : '1.5'}
                        strokeDasharray={table.accessible ? '5 2.5' : undefined}
                      />

                      {/* Table ID & Occupancy */}
                      <text
                        y="-9"
                        textAnchor="middle"
                        fontSize="11"
                        fontWeight="700"
                        fill="#0f172a"
                      >
                        Table {table.id}
                      </text>
                      <text
                        y="5"
                        textAnchor="middle"
                        fontSize="10"
                        fontFamily="JetBrains Mono, ui-monospace, monospace"
                        fill={overCap ? '#dc2626' : '#475569'}
                      >
                        {reserved > 0 ? `${usedSpace}/${allocatableCap} (+${reserved}R)` : `${usedSpace}/${table.capacity}`}
                      </text>
                      <text
                        y="18"
                        textAnchor="middle"
                        fontSize="8"
                        fontWeight="500"
                        fill="#64748b"
                      >
                        {[
                          table.near_heater ? 'Heater' : null,
                          table.accessible ? 'Access' : null,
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
                          guest && activeFamilyFocus && guest.family_id === activeFamilyFocus
                        const isDimmed =
                          guest && activeFamilyFocus && guest.family_id !== activeFamilyFocus
                        const isConflict =
                          guest &&
                          hoveredGuest &&
                          (hoveredConflictSet.has(guest.id) ||
                            (guest.conflicts || []).includes(hoveredGuest.id))

                        const fill = guest
                          ? getFamilyColor(guest.family_id, familyIndexMap)
                          : '#f1f5f9'

                        const badge = guest
                          ? `${guest.wheelchair ? 'W' : ''}${guest.elderly ? 'E' : ''}` ||
                            (guest.family_id
                              ? guest.family_id.replace('F0', 'F')
                              : String(guest.id % 100))
                          : ''

                        return (
                          <g
                            key={seatIdx}
                            transform={`translate(${sx}, ${sy})`}
                            className={guest ? 'cursor-pointer' : ''}
                            style={{ opacity: isDimmed && !isConflict ? 0.35 : 1 }}
                            onMouseEnter={() =>
                              guest && setHoveredGuest({ ...guest, tableId: table.id })
                            }
                            onMouseLeave={() => setHoveredGuest(null)}
                            onClick={() =>
                              guest && onInspectGuest && onInspectGuest(guest.id)
                            }
                          >
                            {isSameFamily && (
                              <circle
                                r={seatR + 4.5}
                                fill="none"
                                stroke="#4f46e5"
                                strokeWidth="2.2"
                              />
                            )}
                            {isConflict && (
                              <circle
                                r={seatR + 4.5}
                                fill="rgba(220, 38, 38, 0.16)"
                                stroke="#dc2626"
                                strokeWidth="2.2"
                              />
                            )}
                            {guest?.wheelchair && (
                              <circle
                                r={seatR + 2}
                                fill="none"
                                stroke="#0f172a"
                                strokeWidth="1.6"
                              />
                            )}
                            <circle
                              r={seatR}
                              fill={fill}
                              stroke={guest ? '#ffffff' : '#cbd5e1'}
                              strokeWidth="1.5"
                              strokeDasharray={!guest ? '2 2' : undefined}
                            />
                            {guest && (
                              <text
                                y="3.5"
                                textAnchor="middle"
                                fontSize="8.5"
                                fontWeight="700"
                                fontFamily="JetBrains Mono, ui-monospace, monospace"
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
          ) : (
            /* VIEW B: TABLE CARDS GRID (paginated for 2,000+ guest mega weddings!) */
            <div className="bg-slate-50/40">
              {tables.length > CARDS_PER_PAGE && (
                <div className="border-b border-slate-200/80 bg-white px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2">
                    <input
                      type="text"
                      placeholder="Filter table #, guest, or family..."
                      value={tableFilter}
                      onChange={(e) => {
                        setTableFilter(e.target.value)
                        setCardPage(0)
                      }}
                      className="w-56 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs focus:border-indigo-500 focus:bg-white focus:outline-none"
                    />
                    <span className="font-mono text-[11px] text-slate-500">
                      Showing {filteredTables.length === 0 ? 0 : safeCardPage * CARDS_PER_PAGE + 1}–
                      {Math.min((safeCardPage + 1) * CARDS_PER_PAGE, filteredTables.length)} of{' '}
                      {filteredTables.length} tables
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5 text-[11px]">
                    <button
                      type="button"
                      disabled={safeCardPage === 0}
                      onClick={() => setCardPage((p) => Math.max(0, p - 1))}
                      className="rounded border border-slate-300 bg-white px-2 py-0.5 font-semibold disabled:opacity-40"
                    >
                      Prev
                    </button>
                    <span className="font-mono px-1 text-slate-600">
                      Page {safeCardPage + 1} / {totalCardPages}
                    </span>
                    <button
                      type="button"
                      disabled={safeCardPage + 1 >= totalCardPages}
                      onClick={() => setCardPage((p) => p + 1)}
                      className="rounded border border-slate-300 bg-white px-2 py-0.5 font-semibold disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
              <div className="p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3 max-h-[520px] overflow-y-auto">
                {visibleCardTables.map((table) => {
                const seated = guestsByTable.get(table.id) || []
                const usedSpace = seated.reduce((sum, g) => sum + Math.max(1, Number(g.space_required || 1)), 0)
                const reserved = Math.max(0, Number(table.reserved_seats || 0))
                const allocatableCap = Math.max(0, table.capacity - reserved)
                const overCap = usedSpace > allocatableCap
                const pct =
                  allocatableCap > 0 ? Math.min(100, Math.round((usedSpace / allocatableCap) * 100)) : 0
                const tableTitle = table.name && table.name !== `Table ${table.id}` ? `${table.id} · ${table.name}` : `Table ${table.id}`
                return (
                  <div
                    key={table.id}
                    className={`rounded-xl border p-3.5 bg-white shadow-2xs transition ${
                      overCap
                        ? 'border-red-300 bg-red-50/30'
                        : table.accessible
                          ? 'border-indigo-200'
                          : 'border-slate-200'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-xs font-bold text-slate-900">
                          {tableTitle}
                        </span>
                        {table.zone && table.zone !== 'Main Hall' && (
                          <span className="inline-flex items-center rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                            {table.zone}
                          </span>
                        )}
                        {table.near_heater && (
                          <span
                            title="Fixed Near-Heater Table"
                            className="inline-flex items-center rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-900"
                          >
                            <Flame className="h-2.5 w-2.5 mr-0.5" /> Fixed Heater
                          </span>
                        )}
                        {!table.near_heater && heaterSet.has(table.id) && (
                          <span
                            title="Portable / Movable Heater Assigned by Solver"
                            className="inline-flex items-center rounded bg-orange-100 border border-orange-300 px-1.5 py-0.5 text-[10px] font-semibold text-orange-900"
                          >
                            <Flame className="h-2.5 w-2.5 mr-0.5" /> Portable Heater
                          </span>
                        )}
                        {table.accessible && (
                          <span
                            title="Wheelchair Accessible"
                            className="inline-flex items-center rounded bg-indigo-100 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-800"
                          >
                            <Accessibility className="h-2.5 w-2.5 mr-0.5" /> Access
                          </span>
                        )}
                        {Array.isArray(table.facilities) &&
                          table.facilities
                            .filter((f) => f && f !== 'heater' && f !== 'accessible' && f !== 'draught_free')
                            .slice(0, 2)
                            .map((fac) => (
                              <span
                                key={fac}
                                className="inline-flex items-center rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700"
                              >
                                {fac}
                              </span>
                            ))}
                      </div>
                      <span
                        className={`font-mono text-[11px] font-semibold shrink-0 ${
                          overCap ? 'text-red-600' : 'text-slate-500'
                        }`}
                        title={`${seated.length} guests using ${usedSpace}/${allocatableCap} allocatable seats (${reserved} reserved)`}
                      >
                        {reserved > 0 ? `${usedSpace}/${allocatableCap} (+${reserved}R)` : `${usedSpace}/${table.capacity}`}
                      </span>
                    </div>

                    <div className="h-1 w-full rounded-full bg-slate-100 overflow-hidden mb-2.5">
                      <div
                        className={`h-full rounded-full ${overCap ? 'bg-red-500' : 'bg-indigo-500'}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      {seated.map((g) => {
                        const color = getFamilyColor(g.family_id, familyIndexMap)
                        const isDimmed =
                          activeFamilyFocus && g.family_id !== activeFamilyFocus
                        const isConflict =
                          hoveredGuest &&
                          (hoveredConflictSet.has(g.id) ||
                            (g.conflicts || []).includes(hoveredGuest.id))
                        return (
                          <button
                            key={g.id}
                            type="button"
                            onMouseEnter={() => setHoveredGuest({ ...g, tableId: table.id })}
                            onMouseLeave={() => setHoveredGuest(null)}
                            onClick={() => onInspectGuest && onInspectGuest(g.id)}
                            style={{
                              borderColor: isConflict ? '#dc2626' : color,
                              opacity: isDimmed && !isConflict ? 0.35 : 1,
                            }}
                            className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium bg-white text-slate-800 hover:shadow-xs transition cursor-pointer ${
                              isConflict ? 'ring-2 ring-red-400 bg-red-50' : ''
                            }`}
                          >
                            <span
                              className="h-2 w-2 rounded-full shrink-0"
                              style={{ backgroundColor: color }}
                            />
                            <span className="truncate max-w-[110px]">{g.name}</span>
                            {g.wheelchair && (
                              <span className="rounded bg-slate-900 px-1 text-[9px] font-bold text-white">
                                W
                              </span>
                            )}
                            {g.elderly && (
                              <span className="rounded bg-amber-100 px-1 text-[9px] font-bold text-amber-800">
                                E
                              </span>
                            )}
                          </button>
                        )
                      })}
                      {seated.length === 0 && (
                        <span className="text-[11px] text-slate-400 italic">No guests assigned</span>
                      )}
                    </div>
                  </div>
                )
              })}
              </div>
            </div>
          )}

          {/* Hover Detail Bar */}
          <div className="min-h-[42px] border-t border-slate-100 bg-slate-50/80 px-5 py-2 text-xs flex flex-wrap items-center justify-between gap-2">
            {hoveredGuest ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-slate-500">#{hoveredGuest.id}</span>
                  <span className="font-bold text-slate-900">{hoveredGuest.name}</span>
                  <span className="rounded-md bg-slate-200/80 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-800">
                    Table {hoveredGuest.tableId}
                  </span>
                  {hoveredGuest.family_id && (
                    <span className="rounded-md bg-indigo-50 border border-indigo-200 px-2 py-0.5 font-mono text-[11px] font-semibold text-indigo-700">
                      Family {hoveredGuest.family_id}
                    </span>
                  )}
                  {hoveredGuest.grandparent && (
                    <span className="rounded-md bg-rose-50 border border-rose-200 px-2 py-0.5 text-[11px] font-semibold text-rose-800">
                      Grandparent (guaranteed warm &amp; draught-free)
                    </span>
                  )}
                  {hoveredGuest.elderly && !hoveredGuest.grandparent && (
                    <span className="rounded-md bg-amber-50 border border-amber-200 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                      Elderly (prefers heater)
                    </span>
                  )}
                  {hoveredGuest.wheelchair && (
                    <span className="rounded-md bg-slate-900 px-2 py-0.5 text-[11px] font-medium text-white">
                      Wheelchair ({hoveredGuest.space_required || 1} seat-units, accessible required)
                    </span>
                  )}
                  {hoveredGuest.prefers_warm && (
                    <span className="rounded-md bg-orange-50 border border-orange-200 px-2 py-0.5 text-[11px] font-medium text-orange-800">
                      Prefers warm table
                    </span>
                  )}
                </div>
                {hoveredGuest.conflicts?.length > 0 && (
                  <span className="font-mono text-[11px] font-semibold text-red-600">
                    Conflicts: {hoveredGuest.conflicts.map((c) => `#${c}`).join(', ')}
                  </span>
                )}
              </>
            ) : (
              <span className="text-slate-500">
                Hover over any seat to view guest details, or <strong>click any seated guest</strong> to open the WHY Engine &amp; Counterfactual Simulator.
              </span>
            )}
          </div>
        </>
      )}

      {/* Unallocated Guests Panel */}
      {solution && unallocatedGuests.length > 0 && (
        <div className="border-t border-slate-200 bg-amber-50/40 px-5 py-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <span className="text-xs font-bold text-amber-950">
              Pending / Unallocated Guests ({unallocatedGuests.length}) — click any guest for WHY explanation
            </span>
          </div>
          <div className="space-y-1.5">
            {unallocatedGuests.map((g) => {
              const info = unallocDetailsMap.get(g.id)
              return (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => onInspectGuest && onInspectGuest(g.id)}
                  className="w-full text-left flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-white px-3 py-1.5 text-xs text-slate-800 hover:border-[#9f1d45] transition cursor-pointer"
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-slate-500">#{g.id}</span>
                    <span className="font-semibold text-slate-900">{g.name}</span>
                    {g.family_id && (
                      <span className="font-mono text-[10px] text-slate-500">({g.family_id})</span>
                    )}
                    {g.wheelchair && (
                      <span className="rounded bg-slate-900 px-1 text-[10px] text-white">W</span>
                    )}
                    {g.elderly && (
                      <span className="rounded bg-amber-100 px-1 text-[10px] text-amber-800">E</span>
                    )}
                  </div>
                  <span className="text-[11px] text-amber-900">
                    {info?.reason || 'No compatible seat under mandatory constraints'}
                    {info?.recommendation ? ` · Fix: ${info.recommendation}` : ''}
                  </span>
                </button>
              )
            })}
          </div>
        </div>
      )}
    </section>
  )
}
