import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  Download,
  HelpCircle,
  Lock,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Unlock,
  Upload,
  UserMinus,
  UserPlus,
  XCircle,
} from 'lucide-react'
import {
  applyPhase2Event,
  connectSeatingWebSocket,
  initPhase2Session,
  resetPhase2Session,
} from '../api'
import { downloadTextFile } from '../utils/datasetUtils'
import GuestExplainDrawer from './GuestExplainDrawer'
import SocialGraphPanel from './SocialGraphPanel'

function StatusBadge({ status }) {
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

function SeatingMiniGrid({
  title,
  subtitle,
  tables,
  guests,
  assignments,
  heaterAssignments = [],
  unallocatedGuestIds = [],
  relocatedSet,
  newSet,
  selectedGuestId,
  onSelectGuest,
  selectedTableId,
  onSelectTable,
  headerRight = null,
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
  const [tablePage, setTablePage] = useState(0)
  const [gridFilter, setGridFilter] = useState('')
  const MINI_PAGE_SIZE = 48

  const isDense = tables.length > 12

  const filteredTables = useMemo(() => {
    const q = gridFilter.trim().toLowerCase()
    if (!q) return tables
    return tables.filter((t) => {
      if (`t${t.id}`.includes(q) || String(t.id) === q) return true
      const seated = byTable.get(t.id) || []
      return seated.some(
        (g) =>
          String(g.id).includes(q) ||
          (g.name || '').toLowerCase().includes(q) ||
          (g.family_id || '').toLowerCase().includes(q)
      )
    })
  }, [tables, gridFilter, byTable])

  const totalPages = Math.max(1, Math.ceil(filteredTables.length / MINI_PAGE_SIZE))
  const safePage = Math.min(tablePage, totalPages - 1)
  const visibleTables = useMemo(
    () =>
      filteredTables.slice(safePage * MINI_PAGE_SIZE, (safePage + 1) * MINI_PAGE_SIZE),
    [filteredTables, safePage]
  )

  const heaterSet = useMemo(() => new Set(heaterAssignments || []), [heaterAssignments])
  const unallocatedList = useMemo(
    () => (unallocatedGuestIds || []).map((gid) => guestMap.get(gid)).filter(Boolean),
    [unallocatedGuestIds, guestMap]
  )

  return (
    <div className="jaipur-card rounded-2xl overflow-hidden flex flex-col">
      <div className="jaipur-card-header px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-royal text-base font-bold text-[#7a1837]">{title}</h3>
          <p className="text-[11px] text-[#7c5647]">{subtitle}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {headerRight}
          <span className="rounded-full bg-white/90 border border-[#e0c0aa] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#5a1730]">
            {Object.keys(assignments || {}).length} seated
          </span>
        </div>
      </div>

      {tables.length > MINI_PAGE_SIZE && (
        <div className="border-b border-slate-100 bg-white px-3.5 py-2 flex flex-wrap items-center justify-between gap-2 text-[11px]">
          <input
            type="text"
            placeholder="Filter table, guest ID, family..."
            value={gridFilter}
            onChange={(e) => {
              setGridFilter(e.target.value)
              setTablePage(0)
            }}
            className="w-44 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] focus:border-indigo-500 focus:bg-white focus:outline-none"
          />
          <div className="flex items-center gap-1.5 text-slate-600">
            <span className="font-mono">
              {filteredTables.length === 0 ? 0 : safePage * MINI_PAGE_SIZE + 1}–
              {Math.min((safePage + 1) * MINI_PAGE_SIZE, filteredTables.length)} / {filteredTables.length}
            </span>
            <button
              type="button"
              disabled={safePage === 0}
              onClick={() => setTablePage((p) => Math.max(0, p - 1))}
              className="rounded border border-slate-300 bg-white px-1.5 py-0.5 font-semibold disabled:opacity-40"
            >
              Prev
            </button>
            <button
              type="button"
              disabled={safePage + 1 >= totalPages}
              onClick={() => setTablePage((p) => p + 1)}
              className="rounded border border-slate-300 bg-white px-1.5 py-0.5 font-semibold disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}

      <div
        className={`p-4 grid gap-3 max-h-[520px] overflow-y-auto ${
          isDense
            ? 'grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5'
            : 'grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4'
        }`}
      >
        {visibleTables.map((t) => {
          const seated = byTable.get(t.id) || []
          const isSelected = selectedTableId === t.id
          return (
            <div
              key={t.id}
              onClick={() => onSelectTable && onSelectTable(t.id)}
              className={`rounded-xl border p-3 transition ${
                onSelectTable ? 'cursor-pointer' : ''
              } ${
                !t.available
                  ? 'border-slate-300 bg-slate-100/90 text-slate-400 border-dashed'
                  : isSelected
                    ? 'border-indigo-500 bg-indigo-50/30 ring-2 ring-indigo-500/15'
                    : 'border-slate-200 bg-slate-50/40 hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between text-[11px] mb-2">
                <span className="font-mono font-bold text-slate-800">
                  T{t.id}{' '}
                  {!t.available && (
                    <span className="text-[10px] font-normal text-slate-500">(Offline)</span>
                  )}
                </span>
                <span className="font-mono text-slate-500">
                  {seated.length}/{t.capacity}
                </span>
              </div>

              <div className="flex flex-wrap gap-1">
                {seated.map((g) => {
                  const isNew = newSet.has(g.id)
                  const isMoved = relocatedSet.has(g.id)
                  const isSel = selectedGuestId === g.id

                  // Consistent colour coding:
                  // Existing retained: emerald, New: blue, Relocated: amber, Locked: lock indicator
                  let pillClass = 'bg-emerald-50 text-emerald-900 border-emerald-300'
                  if (isNew) {
                    pillClass = 'bg-blue-50 text-blue-900 border-blue-300'
                  } else if (isMoved) {
                    pillClass = 'bg-amber-100 text-amber-950 border-amber-400 font-semibold'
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
                      className={`inline-flex items-center gap-0.5 rounded-md border px-1.5 py-0.5 font-mono text-[10px] transition cursor-pointer ${pillClass} ${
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
                  <span className="text-[10px] text-slate-400 italic">
                    {t.available ? 'Empty' : 'Unavailable'}
                  </span>
                )}
              </div>

              <div className="mt-2 flex flex-wrap gap-1.5 text-[10px] text-slate-500">
                {(t.near_heater || heaterSet.has(t.id)) && (
                  <span className="rounded bg-amber-50 border border-amber-200 px-1.5 py-0.2 text-amber-800 font-medium">
                    {t.near_heater ? 'Fixed Heater' : 'Movable Heater'}
                  </span>
                )}
                {t.accessible && (
                  <span className="rounded bg-indigo-50 border border-indigo-200 px-1.5 py-0.2 text-indigo-800 font-medium">
                    Accessible
                  </span>
                )}
                {!t.near_heater && !heaterSet.has(t.id) && !t.accessible && <span>Standard</span>}
              </div>
            </div>
          )
        })}
      </div>

      {unallocatedList.length > 0 && (
        <div className="border-t border-amber-200 bg-amber-50/75 px-4 py-2.5 text-[11px] text-amber-950 flex flex-wrap items-center gap-1.5">
          <span className="font-bold text-amber-900 mr-1">
            Pending / Unallocated ({unallocatedList.length}):
          </span>
          {unallocatedList.slice(0, 24).map((g) => (
            <button
              key={g.id}
              type="button"
              onClick={() => onSelectGuest && onSelectGuest(g.id)}
              className="rounded-md border border-amber-300 bg-white px-2 py-0.5 font-mono text-[10px] text-amber-950 hover:bg-amber-100 cursor-pointer"
            >
              #{g.id} {g.name}
              {g.wheelchair ? ' (W)' : g.elderly ? ' (E)' : ''}
            </button>
          ))}
          {unallocatedList.length > 24 && (
            <span className="font-mono text-[10px] text-amber-800">
              +{unallocatedList.length - 24} more
            </span>
          )}
        </div>
      )}

      <div className="min-h-[36px] border-t border-slate-100 bg-slate-50/70 px-4 py-1.5 text-[11px] text-slate-600 flex items-center justify-between">
        {hovered ? (
          <span>
            <strong className="text-slate-900">
              #{hovered.id} {hovered.name}
            </strong>{' '}
            · T{hovered.tableId}
            {hovered.family_id ? ` · ${hovered.family_id}` : ''}
            {hovered.elderly ? ' · Elderly' : ''}
            {hovered.wheelchair ? ' · Wheelchair' : ''}
            {hovered.locked ? ' · LOCKED' : ''}
          </span>
        ) : (
          <span className="text-slate-400">Hover a guest chip for details; click to select.</span>
        )}
      </div>
    </div>
  )
}

export default function Phase2Workspace({
  customDatasets = [],
  onOpenDatasetModal,
  pendingDataset = null,
  onConsumePendingDataset,
  preEventProblem = null,
  preEventAssignments = null,
  preEventHeaters = null,
  onSessionSync,
  externalBotUpdate = null,
  onConsumeExternalBotUpdate,
}) {
  const [mode, setMode] = useState('lexicographic')
  const [timeLimit, setTimeLimit] = useState(8.0)

  const [sessionId, setSessionId] = useState(null)
  const [sessionVersion, setSessionVersion] = useState(1)
  const [wsStatus, setWsStatus] = useState('disconnected')
  const [lastLiveBroadcast, setLastLiveBroadcast] = useState('')
  const [liveLog, setLiveLog] = useState([])
  const [problem, setProblem] = useState(null)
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
  const [explainedGuestId, setExplainedGuestId] = useState(null)
  const [beforeRelScore, setBeforeRelScore] = useState(null)
  const [selectedTableId, setSelectedTableId] = useState(null)
  const [guestSelectFilter, setGuestSelectFilter] = useState('')
  const [customArrivalCount, setCustomArrivalCount] = useState(50)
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
  const lastSyncedKeyRef = useRef('')

  const pushLiveLog = useCallback((text, version = null, kind = 'info') => {
    const ts = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    setLiveLog((prev) => [{ ts, version, text, kind }, ...prev].slice(0, 6))
  }, [])

  const applyInitResponse = useCallback(
    (data) => {
      setSessionId(data.session_id)
      setSessionVersion(data.version || 1)
      setLastLiveBroadcast('')
      setProblem(data.problem)
      setWeights({
        family_split: data.problem.weights.family_split,
        elderly_no_heater: data.problem.weights.elderly_no_heater,
        guest_movement: data.problem.weights.guest_movement,
      })
      setAfterAssignments(data.assignments)
      setGreedy(data.greedy)
      setCpsat(data.cpsat)
      setRelocatedIds([])
      setRetainedIds(Object.keys(data.assignments).map(Number))
      setAddedIds([])
      setUnresolvedEvents([])
      setLastRolledBack(false)
      const msg = `Synced seating plan for "${data.problem.name || 'Active Event'}" (${data.cpsat.allocated_count} guests seated). Live monitoring active.`
      setLastStatusMessage(msg)
      setLiveLog([
        {
          ts: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
          version: data.version || 1,
          text: msg,
          kind: 'sync',
        },
      ])
      setSelectedGuestId(data.problem.guests[0]?.id ?? null)
      setSelectedTableId(data.problem.tables[0]?.id ?? null)
    },
    []
  )

  const handleInitSession = useCallback(
    async (
      explicitProblem = null,
      weddingId = null,
      initialAssignments = null,
      initialHeaterAssignments = null
    ) => {
      if (!explicitProblem) return
      setLoading(true)
      setError(null)
      try {
        const data = await initPhase2Session({
          problem: explicitProblem,
          initialAssignments,
          initialHeaterAssignments,
          weddingId,
          mode,
          timeLimitSeconds: Number(timeLimit) || 8.0,
        })
        applyInitResponse(data)
      } catch (err) {
        setError(err.message)
      } finally {
        setLoading(false)
      }
    },
    [mode, timeLimit, applyInitResponse]
  )

  // Auto-initialise when user explicitly loads a dataset into Live-Event Reallocation
  useEffect(() => {
    if (!pendingDataset?.problem) return
    lastSyncedKeyRef.current = `${pendingDataset.id || ''}:${pendingDataset.problem.name || ''}:${pendingDataset.problem.guests?.length || 0}`
    handleInitSession(
      pendingDataset.problem,
      pendingDataset.weddingId || null,
      pendingDataset.assignments || null,
      pendingDataset.heaterAssignments || null
    )
    if (onConsumePendingDataset) onConsumePendingDataset()
  }, [pendingDataset, handleInitSession, onConsumePendingDataset])

  // Seamlessly carry over the same seating plan from Pre-Event Allocation with live monitoring
  useEffect(() => {
    if (pendingDataset || externalBotUpdate || !preEventProblem) return
    const assignKeys = preEventAssignments ? Object.entries(preEventAssignments) : []
    const sig = `${preEventProblem.name || ''}|g:${preEventProblem.guests?.length || 0}|t:${preEventProblem.tables?.length || 0}|a:${assignKeys.length}:${assignKeys.slice(0, 6).map(([k, v]) => `${k}=${v}`).join(',')}`
    if (lastSyncedKeyRef.current === sig) return
    lastSyncedKeyRef.current = sig
    handleInitSession(preEventProblem, null, preEventAssignments, preEventHeaters)
  }, [pendingDataset, externalBotUpdate, preEventProblem, preEventAssignments, preEventHeaters, handleInitSession])

  // Report live session state up so AutoChatbot commands run on the exact active session
  useEffect(() => {
    if (onSessionSync) {
      onSessionSync({ sessionId, problem, mode, timeLimit: Number(timeLimit) || 8.0 })
    }
  }, [sessionId, problem, mode, timeLimit, onSessionSync])

  // Live WebSocket subscription so concurrent organiser / entrance updates sync automatically
  useEffect(() => {
    if (!sessionId) {
      setWsStatus('disconnected')
      return undefined
    }
    return connectSeatingWebSocket(`session:${sessionId}`, {
      onStatusChange: setWsStatus,
      onMessage: (evt) => {
        if (evt.type === 'seating.updated' || evt.type === 'seating.reset') {
          if (evt.version) setSessionVersion(evt.version)
          if (evt.problem) setProblem(evt.problem)
          if (evt.assignments) setAfterAssignments(evt.assignments)
          if (evt.cpsat) setCpsat(evt.cpsat)
          if (evt.message) {
            setLastLiveBroadcast(`Live WS v${evt.version || '?'}: ${evt.message}`)
            pushLiveLog(evt.message, evt.version || null, 'ws')
          }
        }
      },
    })
  }, [sessionId, pushLiveLog])

  // Apply updates triggered from the Auto-Rickshaw Chatbot directly into the live view
  useEffect(() => {
    if (!externalBotUpdate) return
    if (preEventProblem) {
      const assignKeys = preEventAssignments ? Object.entries(preEventAssignments) : []
      lastSyncedKeyRef.current = `${preEventProblem.name || ''}|g:${preEventProblem.guests?.length || 0}|t:${preEventProblem.tables?.length || 0}|a:${assignKeys.length}:${assignKeys.slice(0, 6).map(([k, v]) => `${k}=${v}`).join(',')}`
    }
    if (externalBotUpdate.initialised_session) {
      applyInitResponse(externalBotUpdate.initialised_session)
    }
    const res = externalBotUpdate.latest_event_result
    if (res) {
      setSessionId(res.session_id || externalBotUpdate.session_id)
      if (res.version) setSessionVersion(res.version)
      setProblem(res.problem)
      setAfterAssignments(res.after_assignments)
      setBeforeRelScore(res.before_relationship_score ?? null)
      setGreedy(res.greedy)
      setCpsat(res.cpsat)
      setRelocatedIds(res.relocated_guest_ids || [])
      setRetainedIds(res.retained_guest_ids || [])
      if (res.committed && res.added_guest_ids?.length) {
        setAddedIds((prev) => Array.from(new Set([...prev, ...res.added_guest_ids])))
      }
      setUnresolvedEvents(res.unresolved_events || [])
      setLastRolledBack(Boolean(res.rolled_back))
      setLastStatusMessage(res.message || '')
      if (res.message) pushLiveLog(res.message, res.version || null, res.rolled_back ? 'warn' : 'event')
    }
    if (onConsumeExternalBotUpdate) onConsumeExternalBotUpdate()
  }, [externalBotUpdate, applyInitResponse, onConsumeExternalBotUpdate, pushLiveLog])

  const sendEvent = async (eventType, payload = {}) => {
    if (!sessionId) return
    setLoading(true)
    setError(null)
    const eventId = `evt-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
    try {
      const res = await applyPhase2Event(sessionId, {
        eventId,
        eventType,
        payload,
        mode,
        timeLimitSeconds: Number(timeLimit) || 8.0,
        expectedVersion: sessionVersion,
        idempotencyKey: eventId,
      })
      if (res.version) setSessionVersion(res.version)
      setProblem(res.problem)
      setAfterAssignments(res.after_assignments)
      setBeforeRelScore(res.before_relationship_score ?? null)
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
      if (res.message) pushLiveLog(res.message, res.version || null, res.rolled_back ? 'warn' : 'event')
    } catch (err) {
      if (err.status === 409 && err.detailObj?.current_version) {
        setSessionVersion(err.detailObj.current_version)
      }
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
        expectedVersion: sessionVersion,
      })
      if (data.version) setSessionVersion(data.version)
      setProblem(data.problem)
      setAfterAssignments(data.assignments)
      setGreedy(data.greedy)
      setCpsat(data.cpsat)
      setRelocatedIds([])
      setRetainedIds(Object.keys(data.assignments).map(Number))
      setAddedIds([])
      setUnresolvedEvents([])
      setLastRolledBack(false)
      const msg = 'Reset live arrangement to Pre-Event committed seating plan.'
      setLastStatusMessage(msg)
      pushLiveLog(msg, data.version || null, 'sync')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleAddCustomGuestSubmit = async (e) => {
    e.preventDefault()
    if (!problem || !customGuest.name.trim()) return
    const nextId = problem.guests.reduce((max, g) => (g.id > max ? g.id : max), 100) + 1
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

  const handleExportCurrentState = () => {
    if (!problem) return
    downloadTextFile(
      `${(problem.name || 'live_event_plan').toLowerCase().replace(/[^a-z0-9]+/g, '_')}.json`,
      JSON.stringify({ problem, assignments: afterAssignments }, null, 2),
      'application/json'
    )
  }

  const activeGuests = useMemo(
    () => (problem?.guests || []).filter((g) => !g.cancelled),
    [problem]
  )
  const filteredGuestOptions = useMemo(() => {
    const q = guestSelectFilter.trim().toLowerCase()
    const list = q
      ? activeGuests.filter(
          (g) =>
            String(g.id).includes(q) ||
            (g.name || '').toLowerCase().includes(q) ||
            (g.family_id || '').toLowerCase().includes(q)
        )
      : activeGuests
    const sliced = list.slice(0, 150)
    if (selectedGuestId != null && !sliced.some((g) => g.id === selectedGuestId)) {
      const sel = activeGuests.find((g) => g.id === selectedGuestId)
      if (sel) return [sel, ...sliced]
    }
    return sliced
  }, [activeGuests, guestSelectFilter, selectedGuestId])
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
      {/* Phase 2 Ceremonial Jaipur Hero Banner featuring Image 2: Alta Hands */}
      <section className="jaipur-card rounded-2xl overflow-hidden">
        <div className="relative h-36 sm:h-40 w-full overflow-hidden border-b border-[#e2bfa9]">
          <img
            src="/jaipur/02-alta-hands.jpg"
            alt="Rajasthani Alta Bridal Hands Ceremonial Banner"
            className="h-full w-full object-cover object-center"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-[#5b0d1b]/92 via-[#7a1426]/72 to-[#2a0a12]/45" />
          <div className="absolute inset-0 p-5 sm:p-6 flex flex-wrap items-center justify-between gap-4">
            <div className="max-w-2xl">
              <span className="inline-flex items-center rounded-full bg-amber-400/20 border border-amber-300/50 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-amber-100">
                Live-Event Reallocation · Wedding Ceremony Operations
              </span>
              <h2 className="font-royal text-2xl sm:text-3xl font-bold text-[#fff8f0] mt-1">
                Dynamic Reallocation &amp; Minimum Guest Disruption
              </h2>
              <p className="text-xs text-[#f9d8df] mt-1">
                Handle unexpected baraat arrivals, cancellations, locked VIP elders, and unavailable tables with atomic rollback protection.
              </p>
            </div>
            <div className="hidden md:flex items-center gap-2">
              <div className="h-16 w-14 jharokha-frame overflow-hidden border-2 border-[#f59e0b]/80 shadow-md">
                <img
                  src="/jaipur/09-nimbu-mirchi-logo.jpg"
                  alt="Shunya Protection Seal"
                  className="h-full w-full object-cover"
                />
              </div>
            </div>
          </div>
        </div>

        {/* Live Monitoring Controls Bar */}
        <div className="p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="rounded-xl border border-[#dfb89e] bg-[#fffaf4] px-3.5 py-2 flex items-center gap-2.5">
              <span
                className={`h-2.5 w-2.5 rounded-full ${
                  wsStatus === 'connected' ? 'bg-emerald-500 animate-pulse' : 'bg-amber-400'
                }`}
              />
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                  Live Monitored Plan
                </div>
                <div className="text-xs font-bold text-[#3b1521] max-w-[220px] truncate">
                  {problem?.name || preEventProblem?.name || 'No Event Loaded'}
                </div>
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-[#6e4b3d] mb-1">
                Optimisation Mode
              </label>
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value)}
                className="rounded-xl border border-[#dfb89e] bg-white px-3 py-2 text-xs font-medium text-[#3b1521] focus:border-[#9f1d45] focus:outline-none"
              >
                <option value="lexicographic">Lexicographic (Minimum Disruption First)</option>
                <option value="weighted">Weighted Objective (Single Stage)</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-[#6e4b3d] mb-1">
                CP-SAT Limit (s)
              </label>
              <input
                type="number"
                min="1"
                max="30"
                step="1"
                value={timeLimit}
                onChange={(e) => setTimeLimit(e.target.value)}
                className="w-20 rounded-xl border border-[#dfb89e] bg-white px-2.5 py-2 text-xs font-mono"
              />
            </div>

            {onOpenDatasetModal && (
              <button
                type="button"
                onClick={onOpenDatasetModal}
                className="mt-4 inline-flex items-center gap-1.5 rounded-xl border border-[#e5a3ba] bg-[#fdf0f5] px-3.5 py-2 text-xs font-semibold text-[#9f1d45] hover:bg-[#fae0ea] transition cursor-pointer"
              >
                <Upload className="h-3.5 w-3.5" /> Upload Dataset
              </button>
            )}
          </div>

          {sessionId && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleExportCurrentState}
                className="inline-flex items-center gap-1 rounded-xl border border-[#e0c0aa] bg-white px-3 py-2 text-xs font-semibold text-[#5e382b] hover:bg-[#fdf2e9] transition cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" /> Export Plan
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={handleReset}
                className="inline-flex items-center gap-1 rounded-xl border border-[#e0c0aa] bg-white px-3 py-2 text-xs font-semibold text-[#5e382b] hover:bg-[#fdf2e9] transition cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Reset Plan
              </button>
            </div>
          )}
        </div>

        {/* Colour Legend */}
        <div className="pt-3 border-t border-[#efddd0] flex flex-wrap items-center gap-4 text-[11px] text-[#6e4b3d]">
          <span className="font-semibold text-[#4a1a28]">Seat Legend:</span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Retained from Pre-Event
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-blue-500" /> New Arrival
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Relocated
          </span>
          <span className="inline-flex items-center gap-1">
            <Lock className="h-3 w-3 text-[#4a1a28]" /> Locked Seat
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded border border-dashed border-slate-400 bg-slate-200" /> Unavailable Table
          </span>
        </div>
        </div>
      </section>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50/95 px-4 py-3 text-xs text-red-800">
          <strong>Error:</strong> {error}
        </div>
      )}

      {!sessionId && loading && (
        <div className="jaipur-card rounded-2xl p-8 text-center max-w-md mx-auto space-y-2">
          <Activity className="h-6 w-6 text-[#9f1d45] mx-auto animate-pulse" />
          <h3 className="font-royal text-lg font-bold text-[#7a1837]">
            Syncing Pre-Event Seating Plan
          </h3>
          <p className="text-xs text-[#6e4b3d]">
            Attaching live monitoring and WebSocket state to your event arrangement...
          </p>
        </div>
      )}

      {!sessionId && !loading && (
        <div className="jaipur-card rounded-2xl p-6 text-center max-w-md mx-auto space-y-3">
          <div className="mx-auto h-11 w-11 rounded-xl border border-[#d97706] bg-[#fdf0f5] flex items-center justify-center">
            <Database className="h-5 w-5 text-[#9f1d45]" />
          </div>
          <h3 className="font-royal text-xl font-bold text-[#7a1837]">
            No Active Event Plan Yet
          </h3>
          <p className="text-xs text-[#6e4b3d] leading-relaxed">
            Upload a CSV/JSON roster here or configure an event in Event Planning to view it automatically in Live Monitoring.
          </p>
          {onOpenDatasetModal && (
            <div className="pt-1 flex justify-center">
              <button
                type="button"
                onClick={onOpenDatasetModal}
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-4 py-2 text-xs font-bold text-[#fff8f0] shadow-xs hover:opacity-95 transition cursor-pointer"
              >
                <Upload className="h-3.5 w-3.5" /> Upload CSV / JSON Dataset
              </button>
            </div>
          )}
        </div>
      )}

      {sessionId && problem && (
        <>
          {/* Prominent Movement & Retention Summary */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div className="rounded-2xl border border-amber-200 bg-amber-50/70 px-4 py-3.5 shadow-2xs">
              <div className="text-[11px] font-semibold text-amber-900">Guests Moved</div>
              <div className="mt-0.5 text-2xl font-mono font-bold text-amber-800">
                {relocatedIds.length}
              </div>
              {cpsat?.proven_minimum_movement && (
                <div className="mt-0.5 text-[10px] font-mono font-semibold text-amber-700">
                  Proven minimum (OPTIMAL)
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 px-4 py-3.5 shadow-2xs">
              <div className="text-[11px] font-semibold text-emerald-900">Guests Retained</div>
              <div className="mt-0.5 text-2xl font-mono font-bold text-emerald-800">
                {retainedIds.length}
              </div>
            </div>

            <div className="rounded-2xl border border-blue-200 bg-blue-50/70 px-4 py-3.5 shadow-2xs">
              <div className="text-[11px] font-semibold text-blue-900">New Arrivals</div>
              <div className="mt-0.5 text-2xl font-mono font-bold text-blue-800">
                {addedIds.length}
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200/90 bg-white px-4 py-3.5 shadow-2xs">
              <div className="text-[11px] font-semibold text-slate-500">Active / Cancelled</div>
              <div className="mt-0.5 text-2xl font-mono font-bold text-slate-900">
                {activeGuests.length}
                <span className="text-sm font-normal text-slate-400">
                  {' '}
                  / {cancelledGuests.length}
                </span>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200/90 bg-white px-4 py-3.5 shadow-2xs">
              <div className="text-[11px] font-semibold text-slate-500">Free Buffer Seats</div>
              <div className="mt-0.5 text-2xl font-mono font-bold text-slate-900">
                {problem.tables
                  .filter((t) => t.available)
                  .reduce((sum, t) => sum + t.capacity, 0) - activeGuests.length}
              </div>
            </div>
          </div>

          {/* Rollback / Unresolved Event Banner */}
          {(lastRolledBack || unresolvedEvents.length > 0) && (
            <div className="rounded-2xl border border-red-200 bg-red-50/80 p-4 text-xs">
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="h-4 w-4 text-red-600 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <div className="font-bold text-red-900">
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
            <div className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-700 flex flex-wrap items-center justify-between gap-2 shadow-2xs">
              <span className="inline-flex items-center gap-2 font-medium">
                <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                {lastLiveBroadcast || lastStatusMessage}
              </span>
              <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                <span className="rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2.5 py-0.5 font-bold text-[#9f1d45]">
                  v{sessionVersion} (OCC)
                </span>
                <span className="rounded-full bg-indigo-50 border border-indigo-200 px-2.5 py-0.5 font-semibold text-indigo-800">
                  Idempotent
                </span>
                <span
                  className={`rounded-full border px-2.5 py-0.5 font-semibold ${
                    wsStatus === 'connected'
                      ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                      : 'bg-amber-50 border-amber-200 text-amber-800'
                  }`}
                >
                  WS: {wsStatus}
                </span>
                <span className="text-slate-400">Session: {sessionId}</span>
              </div>
            </div>
          )}

          {/* Dynamic Event Controls */}
          <section className="jaipur-card rounded-2xl p-5 space-y-4">
            <h2 className="font-royal text-xl font-bold text-[#7a1837]">
              Live Wedding Event Controls
            </h2>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              {/* Arrivals */}
              <div className="lg:col-span-4 space-y-2.5 border border-slate-200/80 bg-slate-50/40 rounded-xl p-4">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  Unexpected Arrivals
                </div>
                <div className="flex flex-wrap gap-2">
                  {[1, 5, 20].map((n) => (
                    <button
                      key={n}
                      type="button"
                      disabled={loading}
                      onClick={() => sendEvent('add_guests', { count: n })}
                      className="inline-flex items-center gap-1 rounded-lg border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-800 hover:bg-blue-100 disabled:opacity-50 transition cursor-pointer"
                    >
                      <UserPlus className="h-3.5 w-3.5" /> +{n} Guest{n > 1 ? 's' : ''}
                    </button>
                  ))}
                  <button
                    type="button"
                    onClick={() => setShowCustomForm((v) => !v)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition cursor-pointer"
                  >
                    <Plus className="h-3.5 w-3.5" /> Custom Guest
                  </button>
                </div>

                <div className="flex items-center gap-1.5 pt-1">
                  <input
                    type="number"
                    min="1"
                    value={customArrivalCount}
                    onChange={(e) => setCustomArrivalCount(Math.max(1, Number(e.target.value) || 1))}
                    className="w-20 rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-mono"
                    aria-label="Custom arrival count"
                  />
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() =>
                      sendEvent('add_guests', { count: Math.max(1, Number(customArrivalCount) || 1) })
                    }
                    className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-800 hover:bg-indigo-100 disabled:opacity-50 transition cursor-pointer"
                  >
                    <UserPlus className="h-3.5 w-3.5" /> Add +{customArrivalCount} Batch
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
                      className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                    />
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        type="text"
                        placeholder="Family ID (optional)"
                        value={customGuest.family_id}
                        onChange={(e) =>
                          setCustomGuest({ ...customGuest, family_id: e.target.value })
                        }
                        className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono"
                      />
                      <input
                        type="text"
                        placeholder="Conflicts (e.g. 101)"
                        value={customGuest.conflicts}
                        onChange={(e) =>
                          setCustomGuest({ ...customGuest, conflicts: e.target.value })
                        }
                        className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono"
                      />
                    </div>
                    <div className="flex items-center gap-4">
                      <label className="inline-flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={customGuest.elderly}
                          onChange={(e) =>
                            setCustomGuest({ ...customGuest, elderly: e.target.checked })
                          }
                        />
                        Elderly
                      </label>
                      <label className="inline-flex items-center gap-1.5">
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
                      className="w-full rounded-lg bg-indigo-600 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
                    >
                      Add Custom Guest &amp; Reallocate
                    </button>
                  </form>
                )}
              </div>

              {/* Selected Guest Actions (Lock / Cancel) */}
              <div className="lg:col-span-4 space-y-2.5 border border-slate-200/80 bg-slate-50/40 rounded-xl p-4">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  Guest Actions (Lock / Cancel)
                </div>
                {activeGuests.length > 150 && (
                  <input
                    type="text"
                    placeholder={`Search ${activeGuests.length} guests by ID, name, family...`}
                    value={guestSelectFilter}
                    onChange={(e) => setGuestSelectFilter(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs focus:border-indigo-500 focus:outline-none"
                  />
                )}
                <select
                  value={selectedGuestId ?? ''}
                  onChange={(e) => setSelectedGuestId(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-mono"
                >
                  {filteredGuestOptions.map((g) => (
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
                    className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50 transition cursor-pointer"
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
                    className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:opacity-50 transition cursor-pointer"
                  >
                    <UserMinus className="h-3.5 w-3.5" /> Cancel Guest
                  </button>
                </div>
                <button
                  type="button"
                  disabled={!selectedGuest}
                  onClick={() => selectedGuest && setExplainedGuestId(selectedGuest.id)}
                  className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#e5a3ba] bg-[#fdf0f5] px-2.5 py-1.5 text-xs font-semibold text-[#9f1d45] hover:bg-[#fae0ea] disabled:opacity-50 transition cursor-pointer"
                >
                  <HelpCircle className="h-3.5 w-3.5" /> Why this seat? / Simulate Table
                </button>
              </div>

              {/* Table Actions */}
              <div className="lg:col-span-4 space-y-2.5 border border-slate-200/80 bg-slate-50/40 rounded-xl p-4">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  Table Availability &amp; Capacity
                </div>
                <select
                  value={selectedTableId ?? ''}
                  onChange={(e) => setSelectedTableId(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-mono"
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
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50 transition cursor-pointer"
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
                    className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50 transition cursor-pointer"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add Table (10)
                  </button>
                </div>
              </div>
            </div>

            {/* Configurable Weights + Re-optimise */}
            <div className="pt-3 border-t border-slate-100 flex flex-wrap items-end justify-between gap-3">
              <div className="flex flex-wrap items-end gap-3 text-xs">
                <div>
                  <label className="block text-[11px] font-medium text-slate-500 mb-1">
                    Family Split Weight
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={weights.family_split}
                    onChange={(e) =>
                      setWeights({ ...weights, family_split: Number(e.target.value) || 0 })
                    }
                    className="w-24 rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-500 mb-1">
                    Elderly Weight
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={weights.elderly_no_heater}
                    onChange={(e) =>
                      setWeights({ ...weights, elderly_no_heater: Number(e.target.value) || 0 })
                    }
                    className="w-24 rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-500 mb-1">
                    Movement Weight
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={weights.guest_movement}
                    onChange={(e) =>
                      setWeights({ ...weights, guest_movement: Number(e.target.value) || 0 })
                    }
                    className="w-24 rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono"
                  />
                </div>
              </div>

              <button
                type="button"
                disabled={loading}
                onClick={handleReoptimise}
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c96228] px-4 py-2 text-xs font-semibold text-[#fffaf2] shadow-xs hover:brightness-105 disabled:opacity-50 transition cursor-pointer"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
                {loading ? 'Optimising...' : 'Re-optimise'}
              </button>
            </div>
          </section>

          {/* Live Seating Plan (Synced from Pre-Event with Real-Time Monitoring) */}
          <SeatingMiniGrid
            title="Live Seating Plan & Real-Time Monitor"
            subtitle="Synced directly from Event Planning · Green = Retained · Blue = New · Amber = Relocated (click any guest for WHY)"
            tables={problem.tables}
            guests={problem.guests}
            assignments={afterAssignments}
            heaterAssignments={cpsat?.heater_assignments || []}
            unallocatedGuestIds={cpsat?.unallocated_guest_ids || []}
            relocatedSet={relocatedSet}
            newSet={newSet}
            selectedGuestId={selectedGuestId}
            onSelectGuest={(gid) => {
              setSelectedGuestId(gid)
              setExplainedGuestId(gid)
            }}
            selectedTableId={selectedTableId}
            onSelectTable={setSelectedTableId}
            headerRight={
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-mono font-semibold ${
                  wsStatus === 'connected'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : 'bg-amber-50 border-amber-200 text-amber-800'
                }`}
              >
                <Activity className="h-3 w-3" />
                {wsStatus === 'connected' ? 'LIVE WS' : 'WS SYNC'} · v{sessionVersion}
              </span>
            }
          />

          {/* Compact Live Monitoring Feed */}
          {liveLog.length > 0 && (
            <section className="jaipur-card rounded-2xl px-5 py-3.5">
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-[#7a1837] flex items-center gap-1.5">
                  <Activity className="h-3.5 w-3.5 text-emerald-600" />
                  Live Monitoring Activity Feed
                </h3>
                <span className="font-mono text-[10px] text-[#7c5647]">
                  Session {sessionId} · {wsStatus}
                </span>
              </div>
              <div className="divide-y divide-[#efddd0] text-xs">
                {liveLog.map((item, idx) => (
                  <div key={idx} className="py-1.5 flex items-center justify-between gap-3">
                    <span className={item.kind === 'warn' ? 'text-red-700 font-medium' : 'text-[#3b1521]'}>
                      {item.text}
                    </span>
                    <span className="shrink-0 font-mono text-[10px] text-[#8a5a48]">
                      {item.version ? `v${item.version} · ` : ''}
                      {item.ts}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Phase 4A Interactive Social Relationship Graph in Dynamic Session */}
          <SocialGraphPanel
            problem={problem}
            assignments={afterAssignments}
            greedyBreakdown={greedy?.breakdown || null}
            cpsatBreakdown={cpsat?.breakdown || null}
            beforeRelationshipScore={beforeRelScore}
            onUpsertRelationship={(edgePayload) => sendEvent('upsert_relationship', edgePayload)}
            onRemoveRelationship={(ga, gb) =>
              sendEvent('remove_relationship', { guest_a: ga, guest_b: gb })
            }
            onUpsertGroup={(grpPayload) => sendEvent('upsert_relationship_group', grpPayload)}
            onInspectGuest={(gid) => setExplainedGuestId(gid)}
            disabled={loading}
          />

          {/* Greedy vs CP-SAT Live-Event Algorithm Comparison */}
          <section className="jaipur-card rounded-2xl overflow-hidden">
              <div className="jaipur-card-header px-5 py-4 flex items-center gap-3">
                <div className="h-9 w-7 rounded-lg overflow-hidden border border-[#e06a92] shadow-xs shrink-0">
                  <img
                    src="/jaipur/04-perfect-match.jpg"
                    alt="Perfect Match Comparison"
                    className="h-full w-full object-cover object-center"
                  />
                </div>
                <div>
                  <h2 className="font-royal text-lg font-bold text-[#7a1837]">
                    Live-Event Algorithm Comparison (State-Aware Greedy vs. CP-SAT)
                  </h2>
                  <p className="text-[11px] text-[#7c5647]">
                    Identical input, previous seating state, hard constraints, and objective definition.
                  </p>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#fbf1e8]/80 text-[#7c5647] border-b border-[#e5cab7]">
                    <tr>
                      <th className="px-4 py-2.5 font-semibold">Metric</th>
                      <th className="px-4 py-2.5 font-semibold font-mono">Greedy</th>
                      <th className="px-4 py-2.5 font-semibold font-mono text-[#9f1d45]">
                        CP-SAT ({mode})
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {[
                      { label: 'Solver status', g: fmt(greedy, (s) => s.status), c: fmt(cpsat, (s) => s.status), isStatus: true },
                      { label: 'Allocated guests', g: fmt(greedy, (s) => s.allocated_count), c: fmt(cpsat, (s) => s.allocated_count) },
                      { label: 'Unallocated guests', g: fmt(greedy, (s) => s.unallocated_guest_ids?.length), c: fmt(cpsat, (s) => s.unallocated_guest_ids?.length) },
                      { label: 'Hard violations', g: fmt(greedy, (s) => s.hard_violation_count), c: fmt(cpsat, (s) => s.hard_violation_count) },
                      { label: 'Existing guests relocated', g: fmt(greedy, (s) => s.breakdown?.guests_moved), c: fmt(cpsat, (s) => s.breakdown?.guests_moved) },
                      { label: 'Existing guests retained', g: fmt(greedy, (s) => s.breakdown?.guests_retained), c: fmt(cpsat, (s) => s.breakdown?.guests_retained) },
                      { label: 'Family splits', g: fmt(greedy, (s) => s.breakdown?.family_splits), c: fmt(cpsat, (s) => s.breakdown?.family_splits) },
                      { label: 'Elderly without heater', g: fmt(greedy, (s) => s.breakdown?.elderly_without_heater), c: fmt(cpsat, (s) => s.breakdown?.elderly_without_heater) },
                      { label: 'Social relationship score', g: fmt(greedy, (s) => s.breakdown?.relationship_score ?? 0), c: fmt(cpsat, (s) => s.breakdown?.relationship_score ?? 0) },
                      { label: 'Total penalty', g: fmt(greedy, (s) => s.breakdown?.total_penalty), c: fmt(cpsat, (s) => s.breakdown?.total_penalty) },
                      { label: 'Execution time (ms)', g: fmt(greedy, (s) => s.solve_time_ms?.toFixed(2)), c: fmt(cpsat, (s) => s.solve_time_ms?.toFixed(2)) },
                      { label: 'CP-SAT objective bound', g: '—', c: fmt(cpsat, (s) => s.objective_bound) },
                      { label: 'CP-SAT optimality gap', g: '—', c: fmt(cpsat, (s) => (s.optimality_gap != null ? `${(s.optimality_gap * 100).toFixed(2)}%` : '—')) },
                    ].map((row) => (
                      <tr key={row.label} className="hover:bg-indigo-50/20 transition">
                        <td className="px-4 py-2 text-slate-700 font-medium">{row.label}</td>
                        <td className="px-4 py-2 font-mono text-slate-700">
                          {row.isStatus ? <StatusBadge status={row.g} /> : row.g}
                        </td>
                        <td className="px-4 py-2 font-mono font-semibold text-slate-950">
                          {row.isStatus ? <StatusBadge status={row.c} /> : row.c}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
        </>
      )}

      {/* Phase 4A WHY Engine & Counterfactual Side Drawer for Phase 2 */}
      <GuestExplainDrawer
        isOpen={explainedGuestId !== null}
        onClose={() => setExplainedGuestId(null)}
        problem={problem}
        assignments={afterAssignments}
        guestId={explainedGuestId}
        solverName="CP-SAT"
        solverStatus={cpsat?.status || 'OPTIMAL'}
        mode={mode}
        onSelectGuest={(gid) => setExplainedGuestId(gid)}
      />
    </div>
  )
}
