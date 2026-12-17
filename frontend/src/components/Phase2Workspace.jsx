import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Lock, Plus, RefreshCw, RotateCcw, Unlock, UserMinus, UserPlus } from 'lucide-react'
import {
  applyPhase2Event,
  fetchPhase2Scenarios,
  initPhase2Session,
  resetPhase2Session,
} from '../api'

function SeatingMiniGrid({
  title,
  subtitle,
  tables,
  guests,
  assignments,
  relocatedSet,
  newSet,
  selectedGuestId,
  onSelectGuest,
  selectedTableId,
  onSelectTable,
}) {
  const guestMap = useMemo(() => {
    const m = new Map()
    guests.forEach((g) => m.set(g.id, g))
    return m
  }, [guests])

  const byTable = useMemo(() => {
    const map = new Map()
    tables.forEach((t) => map.set(t.id, []))
    Object.entries(assignments || {}).forEach(([gidStr, tid]) => {
      const g = guestMap.get(Number(gidStr))
      if (g && !g.cancelled && map.has(tid)) {
        map.get(tid).push(g)
      }
    })
    map.forEach((arr) => arr.sort((a, b) => a.id - b.id))
    return map
  }, [tables, assignments, guestMap])

  const [hovered, setHovered] = useState(null)

  const isDense = tables.length > 12

  return (
    <div className="rounded-lg border border-zinc-200 bg-white overflow-hidden flex flex-col">
      <div className="border-b border-zinc-200 px-4 py-3 flex items-center justify-between">
        <div>
          <h3 className="text-xs font-semibold text-zinc-900">{title}</h3>
          <p className="text-[11px] text-zinc-500">{subtitle}</p>
        </div>
        <span className="font-mono text-[11px] text-zinc-500">
          {Object.keys(assignments || {}).length} seated
        </span>
      </div>

      <div
        className={`p-3 grid gap-2.5 max-h-[420px] overflow-y-auto ${
          isDense
            ? 'grid-cols-2 sm:grid-cols-3 md:grid-cols-4'
            : 'grid-cols-1 sm:grid-cols-2 md:grid-cols-3'
        }`}
      >
        {tables.map((t) => {
          const seated = byTable.get(t.id) || []
          const isSelected = selectedTableId === t.id
          return (
            <div
              key={t.id}
              onClick={() => onSelectTable && onSelectTable(t.id)}
              className={`rounded-md border p-2.5 transition ${
                onSelectTable ? 'cursor-pointer' : ''
              } ${
                !t.available
                  ? 'border-zinc-300 bg-zinc-100 text-zinc-400 border-dashed'
                  : isSelected
                    ? 'border-indigo-500 bg-indigo-50/20'
                    : 'border-zinc-200 bg-zinc-50/40 hover:border-zinc-300'
              }`}
            >
              <div className="flex items-center justify-between text-[11px] mb-2">
                <span className="font-mono font-semibold text-zinc-800">
                  T{t.id}{' '}
                  {!t.available && (
                    <span className="text-[10px] font-normal text-zinc-500">(Unavailable)</span>
                  )}
                </span>
                <span className="font-mono text-zinc-500">
                  {seated.length}/{t.capacity}
                </span>
              </div>

              <div className="flex flex-wrap gap-1">
                {seated.map((g) => {
                  const isNew = newSet.has(g.id)
                  const isMoved = relocatedSet.has(g.id)
                  const isSel = selectedGuestId === g.id

                  // Required consistent colour coding:
                  // Existing retained: green, New: blue, Relocated: amber, Locked: lock indicator
                  let pillClass = 'bg-emerald-100 text-emerald-900 border-emerald-300'
                  if (isNew) {
                    pillClass = 'bg-blue-100 text-blue-900 border-blue-300'
                  } else if (isMoved) {
                    pillClass = 'bg-amber-100 text-amber-900 border-amber-300'
                  }

                  return (
                    <button
                      key={g.id}
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        if (onSelectGuest) onSelectGuest(g.id)
                      }}
                      onMouseEnter={() => setHovered({ ...g, tableId: t.id })}
                      onMouseLeave={() => setHovered(null)}
                      className={`inline-flex items-center gap-0.5 rounded border px-1.5 py-0.5 font-mono text-[10px] transition ${pillClass} ${
                        isSel ? 'ring-2 ring-indigo-600' : ''
                      }`}
                    >
                      {g.locked && <Lock className="h-2.5 w-2.5 shrink-0" />}
                      <span>{g.id}</span>
                      {g.wheelchair && <span className="font-bold">W</span>}
                    </button>
                  )
                })}
                {seated.length === 0 && (
                  <span className="text-[10px] text-zinc-400">
                    {t.available ? 'Empty' : 'Offline'}
                  </span>
                )}
              </div>

              <div className="mt-1.5 text-[10px] text-zinc-400">
                {[t.near_heater ? 'Heater' : null, t.accessible ? 'Accessible' : null]
                  .filter(Boolean)
                  .join(' · ') || 'Standard'}
              </div>
            </div>
          )
        })}
      </div>

      <div className="min-h-[32px] border-t border-zinc-100 bg-zinc-50 px-4 py-1.5 text-[11px] text-zinc-600 flex items-center justify-between">
        {hovered ? (
          <span>
            <strong className="text-zinc-900">
              #{hovered.id} {hovered.name}
            </strong>{' '}
            · T{hovered.tableId}
            {hovered.family_id ? ` · ${hovered.family_id}` : ''}
            {hovered.elderly ? ' · Elderly' : ''}
            {hovered.wheelchair ? ' · Wheelchair' : ''}
            {hovered.locked ? ' · LOCKED' : ''}
          </span>
        ) : (
          <span className="text-zinc-400">Hover a guest chip for details; click to select.</span>
        )}
      </div>
    </div>
  )
}

export default function Phase2Workspace() {
  const [scenarios, setScenarios] = useState([])
  const [selectedScenarioId, setSelectedScenarioId] = useState('p2_small_20')
  const [mode, setMode] = useState('lexicographic')
  const [timeLimit, setTimeLimit] = useState(8.0)

  const [sessionId, setSessionId] = useState(null)
  const [problem, setProblem] = useState(null)
  const [beforeAssignments, setBeforeAssignments] = useState({})
  const [afterAssignments, setAfterAssignments] = useState({})
  const [greedy, setGreedy] = useState(null)
  const [cpsat, setCpsat] = useState(null)

  const [relocatedIds, setRelocatedIds] = useState([])
  const [retainedIds, setRetainedIds] = useState([])
  const [addedIds, setAddedIds] = useState([])
  const [unresolvedEvents, setUnresolvedEvents] = useState([])
  const [lastStatusMessage, setLastStatusMessage] = useState('')
  const [lastRolledBack, setLastRolledBack] = useState(false)

  const [selectedGuestId, setSelectedGuestId] = useState(null)
  const [selectedTableId, setSelectedTableId] = useState(null)
  const [showCustomForm, setShowCustomForm] = useState(false)
  const [customGuest, setCustomGuest] = useState({
    name: '',
    family_id: '',
    elderly: false,
    wheelchair: false,
    conflicts: '',
  })

  const [weights, setWeights] = useState({
    family_split: 100,
    elderly_no_heater: 50,
    guest_movement: 200,
  })

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const data = await fetchPhase2Scenarios()
        if (cancelled) return
        setScenarios(data.scenarios || [])
        if (data.default_weights) setWeights(data.default_weights)
      } catch (err) {
        if (!cancelled) setError(err.message)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [])

  const handleInitSession = async (scenarioIdToLoad = selectedScenarioId) => {
    setLoading(true)
    setError(null)
    try {
      const data = await initPhase2Session({
        scenarioId: scenarioIdToLoad,
        mode,
        timeLimitSeconds: Number(timeLimit) || 8.0,
      })
      setSessionId(data.session_id)
      setProblem(data.problem)
      setWeights({
        family_split: data.problem.weights.family_split,
        elderly_no_heater: data.problem.weights.elderly_no_heater,
        guest_movement: data.problem.weights.guest_movement,
      })
      setBeforeAssignments(data.assignments)
      setAfterAssignments(data.assignments)
      setGreedy(data.greedy)
      setCpsat(data.cpsat)
      setRelocatedIds([])
      setRetainedIds(Object.keys(data.assignments).map(Number))
      setAddedIds([])
      setUnresolvedEvents([])
      setLastRolledBack(false)
      setLastStatusMessage(
        `Initialised valid seating plan (${data.cpsat.allocated_count} guests, CP-SAT: ${data.cpsat.status}).`
      )
      setSelectedGuestId(data.problem.guests[0]?.id ?? null)
      setSelectedTableId(data.problem.tables[0]?.id ?? null)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const sendEvent = async (eventType, payload = {}) => {
    if (!sessionId) return
    setLoading(true)
    setError(null)
    try {
      const res = await applyPhase2Event(sessionId, {
        eventType,
        payload,
        mode,
        timeLimitSeconds: Number(timeLimit) || 8.0,
      })
      setProblem(res.problem)
      setBeforeAssignments(res.before_assignments)
      setAfterAssignments(res.after_assignments)
      setGreedy(res.greedy)
      setCpsat(res.cpsat)
      setRelocatedIds(res.relocated_guest_ids || [])
      setRetainedIds(res.retained_guest_ids || [])
      if (res.committed && res.added_guest_ids?.length) {
        setAddedIds((prev) => Array.from(new Set([...prev, ...res.added_guest_ids])))
      }
      setUnresolvedEvents(res.unresolved_events || [])
      setLastRolledBack(Boolean(res.rolled_back))
      setLastStatusMessage(res.message)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleReset = async () => {
    if (!sessionId) return
    setLoading(true)
    setError(null)
    try {
      const data = await resetPhase2Session(sessionId, {
        mode,
        timeLimitSeconds: Number(timeLimit) || 8.0,
      })
      setProblem(data.problem)
      setBeforeAssignments(data.assignments)
      setAfterAssignments(data.assignments)
      setGreedy(data.greedy)
      setCpsat(data.cpsat)
      setRelocatedIds([])
      setRetainedIds(Object.keys(data.assignments).map(Number))
      setAddedIds([])
      setUnresolvedEvents([])
      setLastRolledBack(false)
      setLastStatusMessage('Scenario reset to initial committed seating arrangement.')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleAddCustomGuestSubmit = async (e) => {
    e.preventDefault()
    if (!problem || !customGuest.name.trim()) return
    const nextId = Math.max(100, ...problem.guests.map((g) => g.id)) + 1
    const conflicts = customGuest.conflicts
      .split(',')
      .map((s) => parseInt(s.trim(), 10))
      .filter((n) => !Number.isNaN(n))
    await sendEvent('add_guests', {
      guests: [
        {
          id: nextId,
          name: customGuest.name.trim(),
          family_id: customGuest.family_id.trim() || null,
          elderly: customGuest.elderly,
          wheelchair: customGuest.wheelchair,
          conflicts,
        },
      ],
    })
    setCustomGuest({ name: '', family_id: '', elderly: false, wheelchair: false, conflicts: '' })
    setShowCustomForm(false)
  }

  const handleReoptimise = async () => {
    await sendEvent('update_weights', weights)
  }

  const activeGuests = useMemo(
    () => (problem?.guests || []).filter((g) => !g.cancelled),
    [problem]
  )
  const cancelledGuests = useMemo(
    () => (problem?.guests || []).filter((g) => g.cancelled),
    [problem]
  )
  const selectedGuest = activeGuests.find((g) => g.id === selectedGuestId) || null
  const selectedTable = (problem?.tables || []).find((t) => t.id === selectedTableId) || null

  const relocatedSet = useMemo(() => new Set(relocatedIds), [relocatedIds])
  const newSet = useMemo(() => new Set(addedIds), [addedIds])

  const fmt = (sol, fn) => {
    if (!sol) return '—'
    const v = fn(sol)
    return v === null || v === undefined ? '—' : String(v)
  }

  return (
    <div className="space-y-6">
      {/* Session Setup & Mode Bar */}
      <section className="rounded-lg border border-zinc-200 bg-white p-5 space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label className="block text-[11px] font-medium text-zinc-600 mb-1">
                Initial Wedding Scenario
              </label>
              <select
                value={selectedScenarioId}
                onChange={(e) => setSelectedScenarioId(e.target.value)}
                className="rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs text-zinc-800 focus:border-indigo-500 focus:outline-none"
              >
                {scenarios.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-zinc-600 mb-1">
                Optimisation Mode
              </label>
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value)}
                className="rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs text-zinc-800 focus:border-indigo-500 focus:outline-none"
              >
                <option value="lexicographic">Lexicographic (Minimum Disruption First)</option>
                <option value="weighted">Weighted Objective (Single Stage)</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-zinc-600 mb-1">
                CP-SAT Limit (s)
              </label>
              <input
                type="number"
                min="1"
                max="30"
                step="1"
                value={timeLimit}
                onChange={(e) => setTimeLimit(e.target.value)}
                className="w-20 rounded-md border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-mono"
              />
            </div>

            <button
              type="button"
              disabled={loading}
              onClick={() => handleInitSession(selectedScenarioId)}
              className="rounded-md bg-indigo-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50 transition"
            >
              {loading && !sessionId ? 'Loading...' : 'Load Initial Arrangement'}
            </button>
          </div>

          {sessionId && (
            <button
              type="button"
              disabled={loading}
              onClick={handleReset}
              className="inline-flex items-center gap-1 rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Reset Scenario
            </button>
          )}
        </div>

        {/* Colour Legend */}
        <div className="pt-3 border-t border-zinc-100 flex flex-wrap items-center gap-4 text-[11px] text-zinc-600">
          <span className="font-medium text-zinc-800">Legend:</span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded bg-emerald-500" /> Existing Retained
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded bg-blue-500" /> New Arrival
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded bg-amber-500" /> Relocated
          </span>
          <span className="inline-flex items-center gap-1">
            <Lock className="h-3 w-3 text-zinc-800" /> Locked Seat
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded border border-dashed border-zinc-400 bg-zinc-200" /> Unavailable Table
          </span>
        </div>
      </section>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          <strong>Error:</strong> {error}
        </div>
      )}

      {!sessionId && (
        <div className="rounded-lg border border-zinc-200 bg-white p-10 text-center text-xs text-zinc-500">
          Select an initial wedding scenario above (20, 50, 100, or 400 guests) and click{' '}
          <strong className="text-zinc-900">Load Initial Arrangement</strong> to start testing dynamic reallocation.
        </div>
      )}

      {sessionId && problem && (
        <>
          {/* Prominent Movement & Retention Summary */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div className="rounded-lg border border-amber-200 bg-amber-50/60 px-4 py-3">
              <div className="text-[11px] font-medium text-amber-900">Guests Moved</div>
              <div className="mt-0.5 text-2xl font-mono font-bold text-amber-800">
                {relocatedIds.length}
              </div>
              {cpsat?.proven_minimum_movement && (
                <div className="mt-0.5 text-[10px] font-mono text-amber-700">
                  Proven minimum (OPTIMAL)
                </div>
              )}
            </div>

            <div className="rounded-lg border border-emerald-200 bg-emerald-50/60 px-4 py-3">
              <div className="text-[11px] font-medium text-emerald-900">Guests Retained</div>
              <div className="mt-0.5 text-2xl font-mono font-bold text-emerald-800">
                {retainedIds.length}
              </div>
            </div>

            <div className="rounded-lg border border-blue-200 bg-blue-50/60 px-4 py-3">
              <div className="text-[11px] font-medium text-blue-900">New Arrivals</div>
              <div className="mt-0.5 text-2xl font-mono font-bold text-blue-800">
                {addedIds.length}
              </div>
            </div>

            <div className="rounded-lg border border-zinc-200 bg-white px-4 py-3">
              <div className="text-[11px] font-medium text-zinc-500">Active / Cancelled</div>
              <div className="mt-0.5 text-2xl font-mono font-bold text-zinc-900">
                {activeGuests.length}
                <span className="text-sm font-normal text-zinc-400">
                  {' '}
                  / {cancelledGuests.length}
                </span>
              </div>
            </div>

            <div className="rounded-lg border border-zinc-200 bg-white px-4 py-3">
              <div className="text-[11px] font-medium text-zinc-500">Free Buffer Seats</div>
              <div className="mt-0.5 text-2xl font-mono font-bold text-zinc-900">
                {problem.tables
                  .filter((t) => t.available)
                  .reduce((sum, t) => sum + t.capacity, 0) - activeGuests.length}
              </div>
            </div>
          </div>

          {/* Rollback / Unresolved Event Banner */}
          {(lastRolledBack || unresolvedEvents.length > 0) && (
            <div className="rounded-lg border border-red-200 bg-red-50/80 p-4 text-xs">
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="h-4 w-4 text-red-600 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <div className="font-semibold text-red-900">
                    Reallocation Failed — Previous Valid Plan Preserved (Unresolved Event)
                  </div>
                  <p className="text-red-800">{lastStatusMessage}</p>
                  <p className="text-red-700">
                    Warning: The displayed committed arrangement is from before the failed change and does{' '}
                    <strong>not</strong> satisfy the newly requested venue condition. Add capacity, unlock conflicting seats, or reopen tables before retrying.
                  </p>
                  {unresolvedEvents.length > 0 && (
                    <ul className="mt-1.5 list-disc pl-4 font-mono text-[11px] text-red-800">
                      {unresolvedEvents.slice(-3).map((u, i) => (
                        <li key={i}>
                          [{u.event_type}] {u.reason} — {u.suggestion}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          )}

          {!lastRolledBack && lastStatusMessage && (
            <div className="rounded-lg border border-zinc-200 bg-white px-4 py-2.5 text-xs text-zinc-700 flex items-center justify-between">
              <span>{lastStatusMessage}</span>
              <span className="font-mono text-[11px] text-zinc-400">Session: {sessionId}</span>
            </div>
          )}

          {/* Dynamic Event Controls */}
          <section className="rounded-lg border border-zinc-200 bg-white p-5 space-y-4">
            <h2 className="text-sm font-semibold text-zinc-900">Dynamic Event Controls</h2>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              {/* Arrivals */}
              <div className="lg:col-span-4 space-y-2 border border-zinc-200 rounded-md p-3.5">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                  Unexpected Arrivals
                </div>
                <div className="flex flex-wrap gap-2">
                  {[1, 5, 20].map((n) => (
                    <button
                      key={n}
                      type="button"
                      disabled={loading}
                      onClick={() => sendEvent('add_guests', { count: n })}
                      className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-800 hover:bg-blue-100 disabled:opacity-50"
                    >
                      <UserPlus className="h-3.5 w-3.5" /> +{n} Guest{n > 1 ? 's' : ''}
                    </button>
                  ))}
                  <button
                    type="button"
                    onClick={() => setShowCustomForm((v) => !v)}
                    className="inline-flex items-center gap-1 rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
                  >
                    <Plus className="h-3.5 w-3.5" /> Custom Guest
                  </button>
                </div>

                {showCustomForm && (
                  <form onSubmit={handleAddCustomGuestSubmit} className="pt-2 space-y-2 text-xs">
                    <input
                      type="text"
                      required
                      placeholder="Guest name"
                      value={customGuest.name}
                      onChange={(e) => setCustomGuest({ ...customGuest, name: e.target.value })}
                      className="w-full rounded border border-zinc-300 px-2.5 py-1"
                    />
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        type="text"
                        placeholder="Family ID (optional)"
                        value={customGuest.family_id}
                        onChange={(e) =>
                          setCustomGuest({ ...customGuest, family_id: e.target.value })
                        }
                        className="rounded border border-zinc-300 px-2 py-1 font-mono"
                      />
                      <input
                        type="text"
                        placeholder="Conflicts (e.g. 101)"
                        value={customGuest.conflicts}
                        onChange={(e) =>
                          setCustomGuest({ ...customGuest, conflicts: e.target.value })
                        }
                        className="rounded border border-zinc-300 px-2 py-1 font-mono"
                      />
                    </div>
                    <div className="flex items-center gap-4">
                      <label className="inline-flex items-center gap-1">
                        <input
                          type="checkbox"
                          checked={customGuest.elderly}
                          onChange={(e) =>
                            setCustomGuest({ ...customGuest, elderly: e.target.checked })
                          }
                        />
                        Elderly
                      </label>
                      <label className="inline-flex items-center gap-1">
                        <input
                          type="checkbox"
                          checked={customGuest.wheelchair}
                          onChange={(e) =>
                            setCustomGuest({ ...customGuest, wheelchair: e.target.checked })
                          }
                        />
                        Wheelchair
                      </label>
                    </div>
                    <button
                      type="submit"
                      disabled={loading}
                      className="w-full rounded bg-indigo-600 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
                    >
                      Add Custom Guest &amp; Reallocate
                    </button>
                  </form>
                )}
              </div>

              {/* Selected Guest Actions (Lock / Cancel) */}
              <div className="lg:col-span-4 space-y-2 border border-zinc-200 rounded-md p-3.5">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                  Guest Actions (Lock / Cancel)
                </div>
                <select
                  value={selectedGuestId ?? ''}
                  onChange={(e) => setSelectedGuestId(Number(e.target.value))}
                  className="w-full rounded-md border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-mono"
                >
                  {activeGuests.map((g) => (
                    <option key={g.id} value={g.id}>
                      #{g.id} {g.name} (T{afterAssignments[String(g.id)] ?? '?'})
                      {g.locked ? ' [LOCKED]' : ''}
                    </option>
                  ))}
                </select>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={loading || !selectedGuest}
                    onClick={() =>
                      selectedGuest &&
                      sendEvent('set_guest_lock', {
                        guest_id: selectedGuest.id,
                        locked: !selectedGuest.locked,
                      })
                    }
                    className="flex-1 inline-flex items-center justify-center gap-1 rounded-md border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-50 disabled:opacity-50"
                  >
                    {selectedGuest?.locked ? (
                      <>
                        <Unlock className="h-3.5 w-3.5" /> Unlock
                      </>
                    ) : (
                      <>
                        <Lock className="h-3.5 w-3.5" /> Lock Seat
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    disabled={loading || !selectedGuest}
                    onClick={() =>
                      selectedGuest &&
                      sendEvent('cancel_guest', { guest_id: selectedGuest.id })
                    }
                    className="flex-1 inline-flex items-center justify-center gap-1 rounded-md border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100 disabled:opacity-50"
                  >
                    <UserMinus className="h-3.5 w-3.5" /> Cancel Guest
                  </button>
                </div>
              </div>

              {/* Table Actions & Re-optimise */}
              <div className="lg:col-span-4 space-y-2 border border-zinc-200 rounded-md p-3.5">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                  Table Availability &amp; Re-optimise
                </div>
                <select
                  value={selectedTableId ?? ''}
                  onChange={(e) => setSelectedTableId(Number(e.target.value))}
                  className="w-full rounded-md border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-mono"
                >
                  {problem.tables.map((t) => (
                    <option key={t.id} value={t.id}>
                      Table {t.id} (cap {t.capacity}) — {t.available ? 'Available' : 'UNAVAILABLE'}
                    </option>
                  ))}
                </select>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={loading || !selectedTable}
                    onClick={() =>
                      selectedTable &&
                      sendEvent('set_table_availability', {
                        table_id: selectedTable.id,
                        available: !selectedTable.available,
                      })
                    }
                    className="flex-1 rounded-md border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-50 disabled:opacity-50"
                  >
                    {selectedTable?.available ? 'Set Unavailable' : 'Reopen Table'}
                  </button>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() =>
                      sendEvent('add_table', {
                        capacity: 10,
                        near_heater: true,
                        accessible: true,
                      })
                    }
                    className="flex-1 inline-flex items-center justify-center gap-1 rounded-md border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-50 disabled:opacity-50"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add Table (10)
                  </button>
                </div>
              </div>
            </div>

            {/* Configurable Weights + Re-optimise */}
            <div className="pt-3 border-t border-zinc-100 flex flex-wrap items-end justify-between gap-3">
              <div className="flex flex-wrap items-end gap-3 text-xs">
                <div>
                  <label className="block text-[11px] text-zinc-500 mb-1">Family Split Weight</label>
                  <input
                    type="number"
                    min="0"
                    value={weights.family_split}
                    onChange={(e) =>
                      setWeights({ ...weights, family_split: Number(e.target.value) || 0 })
                    }
                    className="w-24 rounded border border-zinc-300 px-2 py-1 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-zinc-500 mb-1">Elderly Weight</label>
                  <input
                    type="number"
                    min="0"
                    value={weights.elderly_no_heater}
                    onChange={(e) =>
                      setWeights({ ...weights, elderly_no_heater: Number(e.target.value) || 0 })
                    }
                    className="w-24 rounded border border-zinc-300 px-2 py-1 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-zinc-500 mb-1">Movement Weight</label>
                  <input
                    type="number"
                    min="0"
                    value={weights.guest_movement}
                    onChange={(e) =>
                      setWeights({ ...weights, guest_movement: Number(e.target.value) || 0 })
                    }
                    className="w-24 rounded border border-zinc-300 px-2 py-1 font-mono"
                  />
                </div>
              </div>

              <button
                type="button"
                disabled={loading}
                onClick={handleReoptimise}
                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
                {loading ? 'Optimising...' : 'Re-optimise'}
              </button>
            </div>
          </section>

          {/* Before & After Seating Arrangements */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            <SeatingMiniGrid
              title="Before Event (Previous Valid Plan)"
              subtitle="Committed arrangement prior to the latest event"
              tables={problem.tables}
              guests={problem.guests}
              assignments={beforeAssignments}
              relocatedSet={new Set()}
              newSet={new Set()}
              selectedGuestId={selectedGuestId}
              onSelectGuest={setSelectedGuestId}
              selectedTableId={selectedTableId}
              onSelectTable={setSelectedTableId}
            />
            <SeatingMiniGrid
              title="After Event (Current Committed Plan)"
              subtitle="Green = Retained · Blue = New · Amber = Relocated"
              tables={problem.tables}
              guests={problem.guests}
              assignments={afterAssignments}
              relocatedSet={relocatedSet}
              newSet={newSet}
              selectedGuestId={selectedGuestId}
              onSelectGuest={setSelectedGuestId}
              selectedTableId={selectedTableId}
              onSelectTable={setSelectedTableId}
            />
          </div>

          {/* 7-Constraint Independent Validation + Greedy vs CP-SAT Comparison */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <section className="lg:col-span-5 rounded-lg border border-zinc-200 bg-white overflow-hidden">
              <div className="border-b border-zinc-200 px-5 py-3.5">
                <h2 className="text-sm font-semibold text-zinc-900">
                  Independent Phase 2 Validation (7 Hard Constraints)
                </h2>
                <p className="text-xs text-zinc-500 mt-0.5">
                  Commit gate verifying CP-SAT output before updating committed session state.
                </p>
              </div>
              <div className="divide-y divide-zinc-100">
                {(cpsat?.validation?.checks || []).map((c) => (
                  <div key={c.id} className="px-5 py-2.5 flex items-start justify-between gap-2">
                    <div>
                      <div className="text-xs font-medium text-zinc-900">{c.label}</div>
                      <div className="text-[11px] text-zinc-500">{c.detail}</div>
                    </div>
                    <span
                      className={`rounded px-2 py-0.5 font-mono text-[11px] font-semibold ${
                        c.passed
                          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : 'bg-red-50 text-red-700 border border-red-200'
                      }`}
                    >
                      {c.passed ? 'PASS' : 'FAIL'}
                    </span>
                  </div>
                ))}
              </div>
            </section>

            <section className="lg:col-span-7 rounded-lg border border-zinc-200 bg-white overflow-hidden">
              <div className="border-b border-zinc-200 px-5 py-3.5">
                <h2 className="text-sm font-semibold text-zinc-900">
                  Phase 2 Algorithm Comparison (State-Aware Greedy vs. CP-SAT)
                </h2>
                <p className="text-xs text-zinc-500 mt-0.5">
                  Identical input, previous seating state, hard constraints, and objective definition.
                </p>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-zinc-50 text-zinc-600 border-b border-zinc-200">
                    <tr>
                      <th className="px-4 py-2 font-medium">Metric</th>
                      <th className="px-4 py-2 font-medium font-mono">Greedy</th>
                      <th className="px-4 py-2 font-medium font-mono">CP-SAT ({mode})</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-100">
                    {[
                      ['Solver status', fmt(greedy, (s) => s.status), fmt(cpsat, (s) => s.status)],
                      ['Allocated guests', fmt(greedy, (s) => s.allocated_count), fmt(cpsat, (s) => s.allocated_count)],
                      ['Unallocated guests', fmt(greedy, (s) => s.unallocated_guest_ids?.length), fmt(cpsat, (s) => s.unallocated_guest_ids?.length)],
                      ['Hard violations', fmt(greedy, (s) => s.hard_violation_count), fmt(cpsat, (s) => s.hard_violation_count)],
                      ['Existing guests relocated', fmt(greedy, (s) => s.breakdown?.guests_moved), fmt(cpsat, (s) => s.breakdown?.guests_moved)],
                      ['Existing guests retained', fmt(greedy, (s) => s.breakdown?.guests_retained), fmt(cpsat, (s) => s.breakdown?.guests_retained)],
                      ['Family splits', fmt(greedy, (s) => s.breakdown?.family_splits), fmt(cpsat, (s) => s.breakdown?.family_splits)],
                      ['Elderly without heater', fmt(greedy, (s) => s.breakdown?.elderly_without_heater), fmt(cpsat, (s) => s.breakdown?.elderly_without_heater)],
                      ['Total penalty', fmt(greedy, (s) => s.breakdown?.total_penalty), fmt(cpsat, (s) => s.breakdown?.total_penalty)],
                      ['Execution time (ms)', fmt(greedy, (s) => s.solve_time_ms?.toFixed(2)), fmt(cpsat, (s) => s.solve_time_ms?.toFixed(2))],
                      ['CP-SAT objective bound', '—', fmt(cpsat, (s) => s.objective_bound)],
                      ['CP-SAT optimality gap', '—', fmt(cpsat, (s) => (s.optimality_gap != null ? `${(s.optimality_gap * 100).toFixed(2)}%` : '—'))],
                    ].map(([label, gVal, cVal]) => (
                      <tr key={label}>
                        <td className="px-4 py-2 text-zinc-700 font-medium">{label}</td>
                        <td className="px-4 py-2 font-mono text-zinc-800">{gVal}</td>
                        <td className="px-4 py-2 font-mono font-semibold text-zinc-950">{cVal}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  )
}
