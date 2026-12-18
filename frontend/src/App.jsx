import { useEffect, useMemo, useState } from 'react'
import {
  ArrowRight,
  BarChart3,
  Beaker,
  CalendarPlus,
  CheckCircle2,
  Cpu,
  Database,
  Play,
  Plus,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Trash2,
  Upload,
  Users,
  Zap,
} from 'lucide-react'
import {
  createEventConfiguration,
  fetchPhase1Scenarios,
  fetchPlatformSchema,
  solveGeneralisedEvent,
} from './api'
import AutoChatbot from './components/AutoChatbot'
import ComparisonTable from './components/ComparisonTable'
import ConstraintConfigurator from './components/ConstraintConfigurator'
import DatasetModal from './components/DatasetModal'
import DeveloperLabPanel from './components/DeveloperLabPanel'
import GuestExplainDrawer from './components/GuestExplainDrawer'
import InputEditor from './components/InputEditor'
import Phase2Workspace from './components/Phase2Workspace'
import SeatingCanvas from './components/SeatingCanvas'
import {
  loadSavedCustomDatasets,
  saveCustomDatasets,
  summarizeDataset,
} from './utils/datasetUtils'

function cloneProblem(p) {
  return JSON.parse(JSON.stringify(p))
}

export default function App() {
  const [phaseTab, setPhaseTab] = useState('event') // 'event' | 'live' | 'lab'
  const [scenarios, setScenarios] = useState([])
  const [platformSchema, setPlatformSchema] = useState(null)
  const [customDatasets, setCustomDatasets] = useState(() => loadSavedCustomDatasets())
  const [selectedDatasetId, setSelectedDatasetId] = useState('__active_event__')
  const [problem, setProblem] = useState(null)
  const [initialEventSnapshot, setInitialEventSnapshot] = useState(null)
  const [customLabProblem, setCustomLabProblem] = useState(null)

  const [eventForm, setEventForm] = useState({
    event_name: 'Royal Pink City Wedding Banquet',
    event_type: 'wedding',
    guest_count: 36,
    table_count: 5,
    default_table_capacity: 10,
    reserved_seats_default: 1,
    seed: 2026,
  })

  const [greedyResult, setGreedyResult] = useState(null)
  const [cpsatResult, setCpsatResult] = useState(null)
  const [activeView, setActiveView] = useState('cpsat')

  const [runningAction, setRunningAction] = useState(null) // 'create' | 'compare' | null
  const [error, setError] = useState(null)
  const [toast, setToast] = useState(null)
  const [isDatasetModalOpen, setIsDatasetModalOpen] = useState(false)
  const [explainedGuestId, setExplainedGuestId] = useState(null)
  const [labExplainContext, setLabExplainContext] = useState(null)

  // Used to hand off an active event dataset directly into Live-Event Reallocation
  const [pendingPhase2Dataset, setPendingPhase2Dataset] = useState(null)
  const [liveSessionInfo, setLiveSessionInfo] = useState({
    sessionId: null,
    problem: null,
    mode: 'lexicographic',
    timeLimit: 8.0,
  })
  const [pendingBotUpdate, setPendingBotUpdate] = useState(null)

  useEffect(() => {
    let cancelled = false
    async function init() {
      try {
        const [schemaRes, eventRes, scRes] = await Promise.all([
          fetchPlatformSchema(),
          createEventConfiguration({
            event_name: 'Royal Pink City Wedding Banquet',
            event_type: 'wedding',
            guest_count: 36,
            table_count: 5,
            default_table_capacity: 10,
            reserved_seats_default: 1,
            mode: 'realistic',
            include_relationships: true,
            seed: 2026,
          }),
          fetchPhase1Scenarios(),
        ])
        if (cancelled) return
        setPlatformSchema(schemaRes)
        setScenarios(scRes.scenarios || [])
        if (eventRes?.problem) {
          setProblem(cloneProblem(eventRes.problem))
          setInitialEventSnapshot(cloneProblem(eventRes.problem))
        }
      } catch (err) {
        if (!cancelled) setError(err.message)
      }
    }
    init()
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    saveCustomDatasets(customDatasets)
  }, [customDatasets])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), 4200)
    return () => clearTimeout(timer)
  }, [toast])

  // Keep top Event Configuration bar synced whenever problem changes (uploads, resets, InputEditor edits)
  useEffect(() => {
    if (!problem) return
    setEventForm((prev) => ({
      ...prev,
      event_name: problem.name || prev.event_name,
      event_type: problem.event_config?.event_type || prev.event_type,
      guest_count: problem.guests?.length ?? prev.guest_count,
      table_count: problem.tables?.length ?? prev.table_count,
      default_table_capacity:
        problem.event_config?.default_table_capacity ??
        problem.tables?.[0]?.capacity ??
        prev.default_table_capacity,
      reserved_seats_default:
        problem.event_config?.reserved_seats_default ??
        problem.tables?.[0]?.reserved_seats ??
        prev.reserved_seats_default,
    }))
  }, [problem])

  const selectedCustom = customDatasets.find((d) => d.id === selectedDatasetId)
  const problemSummary = useMemo(() => summarizeDataset(problem), [problem])

  const handleCreateOrGenerateEvent = async (createMode) => {
    setRunningAction('create')
    setError(null)
    try {
      const nextSeed = createMode === 'realistic' ? Math.floor(Date.now() % 100000) : eventForm.seed
      const res = await createEventConfiguration({
        ...eventForm,
        guest_count: Math.max(1, Number(eventForm.guest_count) || 12),
        table_count: Math.max(1, Number(eventForm.table_count) || 2),
        default_table_capacity: Math.max(1, Number(eventForm.default_table_capacity) || 8),
        reserved_seats_default: Math.max(0, Number(eventForm.reserved_seats_default) || 0),
        mode: createMode,
        include_relationships: createMode === 'realistic',
        seed: nextSeed,
      })
      if (res?.problem) {
        setSelectedDatasetId('__active_event__')
        setProblem(cloneProblem(res.problem))
        setInitialEventSnapshot(cloneProblem(res.problem))
        setGreedyResult(null)
        setCpsatResult(null)
        setToast(
          createMode === 'realistic'
            ? `Generated mixed-constraint event "${res.problem.name}" (${res.problem.guests.length} guests, ${res.problem.tables.length} tables).`
            : `Created blank editable event "${res.problem.name}" (${res.problem.guests.length} guests, ${res.problem.tables.length} tables).`
        )
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setRunningAction(null)
    }
  }

  const loadCustomDataset = (datasetId) => {
    if (datasetId === '__active_event__' && initialEventSnapshot) {
      setSelectedDatasetId('__active_event__')
      setProblem(cloneProblem(initialEventSnapshot))
      setGreedyResult(null)
      setCpsatResult(null)
      setError(null)
      return
    }
    const custom = customDatasets.find((d) => d.id === datasetId)
    if (custom) {
      setSelectedDatasetId(custom.id)
      setProblem(cloneProblem(custom.problem))
      setGreedyResult(null)
      setCpsatResult(null)
      setError(null)
    }
  }

  const handleLoadNewDataset = ({ id, title, source, createdAt, problem: newProblem, targetPhase }) => {
    const entry = {
      id,
      title,
      source,
      createdAt,
      problem: cloneProblem(newProblem),
    }
    setCustomDatasets((prev) => [entry, ...prev])

    if (targetPhase === 'phase2') {
      setPhaseTab('live')
      setPendingPhase2Dataset(entry)
      setToast(`Loaded "${title}" (${newProblem.guests.length} guests) into Live-Event Reallocation.`)
    } else if (phaseTab === 'lab') {
      setCustomLabProblem(cloneProblem(newProblem))
      setToast(`Loaded "${title}" into Developer Mode Lab.`)
    } else {
      setPhaseTab('event')
      setSelectedDatasetId(entry.id)
      setProblem(cloneProblem(newProblem))
      setInitialEventSnapshot(cloneProblem(newProblem))
      setGreedyResult(null)
      setCpsatResult(null)
      setError(null)
      setToast(`Loaded "${title}" (${newProblem.guests.length} guests, ${newProblem.tables.length} tables).`)
    }
  }

  const handleDeleteCustomDataset = (datasetId) => {
    const remaining = customDatasets.filter((d) => d.id !== datasetId)
    setCustomDatasets(remaining)
    if (selectedDatasetId === datasetId) {
      setSelectedDatasetId('__active_event__')
      if (remaining[0]) {
        setSelectedDatasetId(remaining[0].id)
        setProblem(cloneProblem(remaining[0].problem))
      } else if (initialEventSnapshot) {
        setProblem(cloneProblem(initialEventSnapshot))
      }
      setGreedyResult(null)
      setCpsatResult(null)
    }
    setToast('Removed custom dataset from saved list.')
  }

  const handleSendCurrentToPhase2 = () => {
    if (!problem) return
    const entry = {
      id: selectedCustom ? selectedCustom.id : `event_${Date.now()}`,
      title: problem.name || 'Configured Event',
      source: selectedCustom ? selectedCustom.source : 'From Event Planning',
      createdAt: new Date().toISOString(),
      problem: cloneProblem(problem),
    }
    if (!customDatasets.some((d) => d.id === entry.id)) {
      setCustomDatasets((prev) => [entry, ...prev])
    }
    setPhaseTab('live')
    setPendingPhase2Dataset(entry)
  }

  const handleReset = () => {
    if (selectedCustom) {
      loadCustomDataset(selectedCustom.id)
    } else if (initialEventSnapshot) {
      setProblem(cloneProblem(initialEventSnapshot))
      setGreedyResult(null)
      setCpsatResult(null)
      setError(null)
    }
  }

  const handleProblemChange = (nextProblem) => {
    setProblem(nextProblem)
    setGreedyResult(null)
    setCpsatResult(null)
    setError(null)
  }

  const handleResizeProblem = ({
    guestCount = problem?.guests?.length ?? 10,
    tableCount = problem?.tables?.length ?? 2,
    tableCapacity = eventForm.default_table_capacity || 10,
    reservedSeats = null,
    updateExistingCapacity = true,
    preserveName = false,
  }) => {
    if (!problem) return
    const targetGuests = Math.max(1, Number(guestCount) || 1)
    const targetTables = Math.max(1, Number(tableCount) || 1)
    const targetCap = Math.max(1, Number(tableCapacity) || 1)
    const targetReserved =
      reservedSeats !== null
        ? Math.max(0, Number(reservedSeats) || 0)
        : Math.max(0, Number(eventForm.reserved_seats_default) || 0)

    const nextGuests = []
    let maxGuestId = 100
    for (let i = 0; i < Math.min(targetGuests, problem.guests.length); i++) {
      const g = { ...problem.guests[i] }
      if (g.id > maxGuestId) maxGuestId = g.id
      nextGuests.push(g)
    }
    for (let i = nextGuests.length; i < targetGuests; i++) {
      maxGuestId += 1
      nextGuests.push({
        id: maxGuestId,
        name: `Guest ${i + 1}`,
        family_id: null,
        social_groups: [],
        elderly: false,
        wheelchair: false,
        vip_priority: 0,
        comfort_preferences: [],
        must_sit_with: [],
        conflicts: [],
      })
    }
    const validIds = new Set(nextGuests.map((g) => g.id))
    nextGuests.forEach((g) => {
      g.conflicts = (g.conflicts || []).filter((c) => validIds.has(c))
      g.must_sit_with = (g.must_sit_with || []).filter((c) => validIds.has(c))
    })

    const nextTables = []
    let maxTableId = 0
    for (let i = 0; i < Math.min(targetTables, problem.tables.length); i++) {
      const existing = problem.tables[i]
      const cap = updateExistingCapacity ? targetCap : existing.capacity
      const res =
        reservedSeats !== null
          ? Math.min(targetReserved, Math.max(0, cap - 1))
          : Math.min(existing.reserved_seats ?? 0, Math.max(0, cap - 1))
      const t = { ...existing, capacity: cap, reserved_seats: res }
      if (t.id > maxTableId) maxTableId = t.id
      nextTables.push(t)
    }
    for (let i = nextTables.length; i < targetTables; i++) {
      maxTableId += 1
      nextTables.push({
        id: maxTableId,
        name: `Table ${maxTableId}`,
        capacity: targetCap,
        reserved_seats: Math.min(targetReserved, Math.max(0, targetCap - 1)),
        near_heater: i < Math.max(1, Math.round(targetTables * 0.4)),
        draught_free: true,
        accessible: i < Math.max(1, Math.round(targetTables * 0.25)),
        zone: problem.tables?.[i % Math.max(1, problem.tables.length)]?.zone || 'Main Hall',
        facilities: [],
        distance_from_stage: Math.floor(i / 4) + 1,
        available: true,
      })
    }

    handleProblemChange({
      ...problem,
      name: preserveName
        ? problem.name
        : `Custom (${targetGuests} guests, ${targetTables} tables of ${targetCap})`,
      event_config: {
        ...(problem.event_config || {}),
        default_table_capacity: targetCap,
        reserved_seats_default: targetReserved,
      },
      guests: nextGuests,
      tables: nextTables,
    })
  }

  const handleRunGreedy = async () => {
    if (!problem) return
    setRunningAction('greedy')
    setError(null)
    try {
      const data = await runGreedySolver(problem)
      setGreedyResult(data.result)
      setActiveView('greedy')
    } catch (err) {
      setError(err.message)
    } finally {
      setRunningAction(null)
    }
  }

  const handleRunCpsat = async () => {
    if (!problem) return
    setRunningAction('cpsat')
    setError(null)
    try {
      const data = await runCpsatSolver(problem)
      setCpsatResult(data.result)
      setActiveView('cpsat')
    } catch (err) {
      setError(err.message)
    } finally {
      setRunningAction(null)
    }
  }

  const handleCompareBoth = async () => {
    if (!problem) return
    setRunningAction('compare')
    setError(null)
    try {
      const data = await solveGeneralisedEvent({
        problem,
        strategy: 'compare',
        mode: problem.event_config?.optimisation_mode || 'weighted',
      })
      setGreedyResult(data.greedy)
      setCpsatResult(data.cpsat)
      setActiveView('cpsat')
    } catch (err) {
      setError(err.message)
    } finally {
      setRunningAction(null)
    }
  }

  return (
    <div className="min-h-screen text-[#2c1810] pb-14">
      {/* Ornamental Jaipur Pink-City Top Ribbon */}
      <div className="jaipur-ribbon h-1.5 w-full" />

      {/* Sticky Royal Jaipur Header */}
      <header className="sticky top-0 z-30 border-b border-[#d8b49b]/70 bg-[#fff8f1]/90 backdrop-blur-md shadow-[0_4px_20px_-10px_rgba(122,31,61,0.18)]">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3">
          {/* Nimbu Mirchi Official Brand Logo + Mode Switcher */}
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-3">
              <div
                title="Shunya — Generalised Event Seating Optimisation Platform"
                className="relative h-12 w-10 jharokha-frame overflow-hidden border-2 border-[#d97706] shadow-md bg-[#a93b2d] shrink-0 ring-2 ring-[#f6c4d5]/60"
              >
                <img
                  src="/jaipur/09-nimbu-mirchi-logo.jpg"
                  alt="Shunya Nimbu Mirchi Logo"
                  className="h-full w-full object-cover object-center scale-105"
                />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="font-royal text-xl sm:text-2xl font-bold tracking-tight text-[#7a1837] leading-none">
                    Shunya · Event Seating Platform
                  </h1>
                  <span className="hidden md:inline-flex items-center rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2.5 py-0.5 text-[10px] font-bold text-[#9f1d45]">
                    Jaipur Edition · CP-SAT
                  </span>
                </div>
                <p className="text-[11px] text-[#7c5647] mt-0.5">
                  {phaseTab === 'event'
                    ? 'Event Planning · Generalised Constraint Optimisation & Explainability Studio'
                    : phaseTab === 'compare'
                      ? 'Algorithm Comparison · Side-by-Side Greedy Baseline vs. OR-Tools CP-SAT Metrics'
                      : phaseTab === 'live'
                        ? 'Live-Event Reallocation · Social Graph, Venue Changes & Minimum Guest Disruption'
                        : 'Developer Mode · Deterministic Test Scenarios & Measured Benchmarks'}
                </p>
              </div>
            </div>

            <div className="inline-flex flex-wrap rounded-xl border border-[#dfbda7] bg-[#f7e7da]/80 p-1 text-xs">
              <button
                type="button"
                onClick={() => setPhaseTab('event')}
                className={`rounded-lg px-3.5 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'event'
                    ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                    : 'text-[#6c4134] hover:text-[#7a1837]'
                  }`}
              >
                Event Planning
              </button>
              <button
                type="button"
                onClick={() => setPhaseTab('compare')}
                className={`inline-flex items-center gap-1 rounded-lg px-3.5 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'compare'
                    ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                    : 'text-[#6c4134] hover:text-[#7a1837]'
                  }`}
              >
                <BarChart3 className="h-3.5 w-3.5" />
                Algorithm Comparison
              </button>
              <button
                type="button"
                onClick={() => setPhaseTab('live')}
                className={`rounded-lg px-3.5 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'live'
                    ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                    : 'text-[#6c4134] hover:text-[#7a1837]'
                  }`}
              >
                Live-Event Reallocation
              </button>
              <button
                type="button"
                onClick={() => setPhaseTab('lab')}
                className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'lab'
                    ? 'bg-gradient-to-r from-[#1f2a68] to-[#5b21b6] text-[#fff8f0] shadow-xs'
                    : 'text-[#6c4134] hover:text-[#1f2a68]'
                  }`}
              >
                <Beaker className="h-3.5 w-3.5" />
                Developer Mode · Lab
              </button>
            </div>
          </div>

          {/* Right Action Controls: Prominent Upload / Load Dataset button */}
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setIsDatasetModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#b8324c] to-[#c96228] px-4 py-2 text-xs font-semibold text-[#fff9f2] shadow-sm hover:brightness-105 transition cursor-pointer border border-[#e39c64]/40"
            >
              <Upload className="h-3.5 w-3.5" />
              Import CSV / JSON
              {customDatasets.length > 0 && (
                <span className="ml-0.5 rounded-full bg-white/20 px-1.5 py-0.2 text-[10px] font-mono">
                  {customDatasets.length}
                </span>
              )}
            </button>
          </div>
        </div>
      </header>

      {/* Main Content Container */}
      <main className="mx-auto max-w-7xl px-4 sm:px-6 pt-6 space-y-6">
        {/* Success Toast */}
        {toast && (
          <div className="rounded-xl border border-emerald-300 bg-emerald-50/95 backdrop-blur-sm px-4 py-2.5 text-xs text-emerald-950 flex items-center justify-between shadow-sm">
            <span className="inline-flex items-center gap-2 font-medium">
              <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
              {toast}
            </span>
            <button
              type="button"
              onClick={() => setToast(null)}
              className="text-emerald-700 hover:text-emerald-950 font-semibold text-[11px]"
            >
              Dismiss
            </button>
          </div>
        )}

        {phaseTab === 'live' ? (
          <Phase2Workspace
            customDatasets={customDatasets}
            onOpenDatasetModal={() => setIsDatasetModalOpen(true)}
            pendingDataset={pendingPhase2Dataset}
            onConsumePendingDataset={() => setPendingPhase2Dataset(null)}
            onSessionSync={setLiveSessionInfo}
            externalBotUpdate={pendingBotUpdate}
            onConsumeExternalBotUpdate={() => setPendingBotUpdate(null)}
          />
        ) : phaseTab === 'compare' ? (
          <section className="space-y-6">
            <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="inline-flex items-center gap-1.5 rounded-full border border-[#8e2948]/25 bg-[#fdf2f6] px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-[#7a1837]">
                  <BarChart3 className="h-3.5 w-3.5" />
                  Dedicated Algorithm Comparison View
                </div>
                <h2 className="mt-2 font-royal text-2xl font-bold text-[#7a1837]">
                  Greedy Baseline vs. Google OR-Tools CP-SAT
                </h2>
                <p className="mt-0.5 text-xs text-[#6e525b]">
                  Comparing both algorithms on <strong className="text-[#431523]">{problem?.name || 'Active Event'}</strong> ({problem?.guests?.length || 0} guests, {problem?.tables?.length || 0} tables) under identical objective weights.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => setPhaseTab('event')}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#8e2948]/25 bg-white px-3.5 py-2 text-xs font-semibold text-[#5c1630] hover:bg-[#fff5f8] cursor-pointer"
                >
                  Back to Event Planning
                </button>
                <button
                  type="button"
                  disabled={!problem || runningAction !== null}
                  onClick={handleCompareBoth}
                  className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-4 py-2 text-xs font-bold text-[#fffaf2] shadow-md hover:brightness-105 disabled:opacity-50 cursor-pointer"
                >
                  <Sparkles className="h-4 w-4 text-[#fde68a]" />
                  {runningAction === 'compare' ? 'Running Greedy & CP-SAT...' : 'Compare Both Solvers'}
                </button>
              </div>
            </div>

            <ComparisonTable greedy={greedyResult} cpsat={cpsatResult} />
          </section>
        ) : phaseTab === 'lab' ? (
          <DeveloperLabPanel
            scenarios={scenarios}
            customLabProblem={customLabProblem}
            onOpenDatasetModal={() => setIsDatasetModalOpen(true)}
            onSelectGuestExplain={(gid, ctx) => {
              setLabExplainContext({ ...ctx, guestId: gid })
            }}
          />
        ) : (
          <>
            {/* Hawa Mahal Royal Hero + Generalised Event Configuration Studio */}
            <section className="jaipur-card rounded-2xl overflow-hidden">
              {/* Image 1: Hawa Mahal Panoramic Palace Banner */}
              <div className="relative h-44 sm:h-48 w-full overflow-hidden border-b border-[#e2bfa9]">
                <img
                  src="/jaipur/01-hawa-mahal.jpg"
                  alt="Jaipur Hawa Mahal Royal Banner"
                  className="h-full w-full object-cover object-[center_26%] scale-[1.03]"
                />
                <div className="absolute inset-0 bg-gradient-to-r from-[#4b1024]/90 via-[#7a1837]/68 to-[#1f2a68]/30" />
                <div className="absolute inset-0 bg-gradient-to-t from-[#3a0d1c]/80 via-transparent to-transparent" />

                <div className="absolute inset-0 p-5 sm:p-6 flex flex-col justify-between">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider border backdrop-blur-sm bg-white/20 text-[#fff6ec] border-white/35">
                        <Database className="h-3 w-3" />
                        {(problem?.event_config?.event_type || 'wedding').replace('_', ' ')} Event
                      </span>
                      {problemSummary && (
                        <span className="font-mono text-[11px] text-[#f9d7e3]">
                          {problemSummary.guestCount} guests &middot; {problemSummary.tableCount} tables &middot; {problemSummary.allocatableSeats} allocatable seats
                        </span>
                      )}
                    </div>

                    <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full bg-black/25 backdrop-blur-sm border border-[#f5c89b]/40 px-3 py-1 text-[10px] font-semibold tracking-wider uppercase text-[#fde6c8]">
                      ✦ Unified Multi-Constraint Optimisation Engine ✦
                    </span>
                  </div>

                  <div className="flex flex-wrap items-end justify-between gap-4">
                    <div className="min-w-0 max-w-2xl">
                      <h2 className="font-royal text-2xl sm:text-3xl font-bold text-[#fffaf2] drop-shadow-xs truncate">
                        {problem?.name || 'Configure Your Event...'}
                      </h2>
                      <p className="text-xs text-[#fce4ec] mt-1">
                        Simultaneous capacity, reserved buffers, mandatory sit-together pairs, accessibility, thermal comfort, social circles &amp; conflicts.
                      </p>
                    </div>

                    {/* Saved Custom Datasets Switcher + Live Reallocation Handoff */}
                    <div className="flex flex-wrap items-center gap-2">
                      {customDatasets.length > 0 && (
                        <select
                          aria-label="Saved imported datasets"
                          value={selectedDatasetId}
                          onChange={(e) => loadCustomDataset(e.target.value)}
                          className="rounded-xl border border-[#f0c5a8]/70 bg-[#fffaf4]/95 px-3 py-2 text-xs font-medium text-[#3b1c14] focus:border-[#d97706] focus:outline-none max-w-xs shadow-sm"
                        >
                          <option value="__active_event__">Active Configured Event</option>
                          <optgroup label="Imported / Saved Events">
                            {customDatasets.map((d) => (
                              <option key={d.id} value={d.id}>
                                ★ {d.title} ({d.problem.guests.length}g / {d.problem.tables.length}t)
                              </option>
                            ))}
                          </optgroup>
                        </select>
                      )}

                      {selectedCustom && (
                        <button
                          type="button"
                          onClick={() => handleDeleteCustomDataset(selectedCustom.id)}
                          title="Delete saved dataset"
                          className="inline-flex items-center gap-1 rounded-xl border border-red-300/80 bg-red-50/95 px-2.5 py-2 text-xs font-medium text-red-700 hover:bg-red-100 transition cursor-pointer"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={handleReset}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-white/40 bg-white/90 px-3 py-2 text-xs font-semibold text-[#5a2232] hover:bg-white transition cursor-pointer shadow-xs"
                      >
                        <RotateCcw className="h-3.5 w-3.5" /> Reset
                      </button>

                      <button
                        type="button"
                        onClick={handleSendCurrentToPhase2}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-[#d97706] border border-[#fde68a]/50 px-3.5 py-2 text-xs font-bold text-[#fffaf2] hover:bg-[#b45309] transition cursor-pointer shadow-xs"
                        title="Send this event roster to Live-Event Reallocation"
                      >
                        Open in Live-Event Reallocation <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              </div>

              {/* Event Configuration Workflow Controls */}
              <div className="border-b border-[#efdccb] bg-[#fffaf4] px-4 sm:px-5 py-3.5">
                <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-12 gap-2.5 items-end">
                  <div className="col-span-2 sm:col-span-2 lg:col-span-4">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Event Name
                    </label>
                    <input
                      type="text"
                      value={eventForm.event_name}
                      onChange={(e) => {
                        const nextName = e.target.value
                        setEventForm({ ...eventForm, event_name: nextName })
                        if (problem) {
                          setProblem({
                            ...problem,
                            name: nextName,
                            event_config: { ...(problem.event_config || {}), event_name: nextName },
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#3b1521]"
                    />
                  </div>
                  <div className="col-span-2 sm:col-span-2 lg:col-span-3">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Event Type
                    </label>
                    <select
                      value={eventForm.event_type}
                      onChange={(e) => {
                        const nextType = e.target.value
                        setEventForm({ ...eventForm, event_type: nextType })
                        if (problem) {
                          setProblem({
                            ...problem,
                            event_config: { ...(problem.event_config || {}), event_type: nextType },
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2 py-1.5 text-xs font-semibold text-[#3b1521]"
                    >
                      {(platformSchema?.event_types || [
                        { id: 'wedding', label: 'Wedding Ceremony' },
                        { id: 'reception', label: 'Wedding Reception / Banquet' },
                        { id: 'conference', label: 'Conference / Summit' },
                        { id: 'corporate_event', label: 'Corporate Gala / Offsite' },
                        { id: 'custom', label: 'Custom Event' },
                      ]).map((et) => (
                        <option key={et.id} value={et.id}>
                          {et.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="lg:col-span-1">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Guests
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={1000}
                      value={eventForm.guest_count}
                      onChange={(e) => {
                        const raw = e.target.value
                        setEventForm((prev) => ({ ...prev, guest_count: raw }))
                        const parsed = parseInt(raw, 10)
                        if (raw !== '' && !Number.isNaN(parsed) && parsed >= 1) {
                          handleResizeProblem({
                            guestCount: Math.min(1000, parsed),
                            updateExistingCapacity: false,
                            preserveName: true,
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2 py-1.5 font-mono text-xs font-semibold text-[#3b1521]"
                    />
                  </div>
                  <div className="lg:col-span-1">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Tables
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={200}
                      value={eventForm.table_count}
                      onChange={(e) => {
                        const raw = e.target.value
                        setEventForm((prev) => ({ ...prev, table_count: raw }))
                        const parsed = parseInt(raw, 10)
                        if (raw !== '' && !Number.isNaN(parsed) && parsed >= 1) {
                          handleResizeProblem({
                            tableCount: Math.min(200, parsed),
                            tableCapacity: Math.max(1, Number(eventForm.default_table_capacity) || 10),
                            updateExistingCapacity: false,
                            preserveName: true,
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2 py-1.5 font-mono text-xs font-semibold text-[#3b1521]"
                    />
                  </div>
                  <div className="lg:col-span-2">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Seats / Table
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={40}
                      value={eventForm.default_table_capacity}
                      onChange={(e) => {
                        const raw = e.target.value
                        setEventForm((prev) => ({ ...prev, default_table_capacity: raw }))
                        const parsed = parseInt(raw, 10)
                        if (raw !== '' && !Number.isNaN(parsed) && parsed >= 1) {
                          handleResizeProblem({
                            tableCapacity: Math.min(40, parsed),
                            updateExistingCapacity: true,
                            preserveName: true,
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2 py-1.5 font-mono text-xs font-semibold text-[#3b1521]"
                    />
                  </div>
                  <div className="lg:col-span-1">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Reserved
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={20}
                      value={eventForm.reserved_seats_default}
                      onChange={(e) => {
                        const raw = e.target.value
                        setEventForm((prev) => ({ ...prev, reserved_seats_default: raw }))
                        const parsed = parseInt(raw, 10)
                        if (raw !== '' && !Number.isNaN(parsed) && parsed >= 0) {
                          handleResizeProblem({
                            reservedSeats: Math.min(20, parsed),
                            updateExistingCapacity: false,
                            preserveName: true,
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2 py-1.5 font-mono text-xs font-semibold text-[#3b1521]"
                    />
                  </div>
                </div>
              </div>

              {/* KPI Overview Strip */}
              {problemSummary && (
                <div className="p-4 sm:p-5 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 bg-[#fffaf4]/70">
                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48] flex items-center gap-1">
                      <Users className="h-3 w-3 text-[#b5335d]" /> Guests
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">
                      {problemSummary.guestCount}
                      <span className="text-[11px] font-normal text-[#8c6454]">
                        {' '}({problemSummary.vipCount} VIP)
                      </span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      Allocatable Seats
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">
                      {problemSummary.allocatableSeats}
                      <span className="text-[11px] font-normal text-[#8c6454]">
                        {' '}({problemSummary.reservedSeats} res.)
                      </span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      <span>Capacity Fill</span>
                      <span className="font-mono text-[#5c2635]">{problemSummary.utilizationPct}%</span>
                    </div>
                    <div className="mt-2.5 h-2 w-full rounded-full bg-[#f0dfd2] overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all ${problemSummary.totalSpaceRequired > problemSummary.allocatableSeats
                            ? 'bg-red-600'
                            : problemSummary.utilizationPct > 90
                              ? 'bg-amber-500'
                              : 'bg-gradient-to-r from-[#b5335d] to-[#d97706]'
                          }`}
                        style={{ width: `${problemSummary.utilizationPct}%` }}
                      />
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      Families / Circles
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#1f2a68]">
                      {problemSummary.familyCount}
                      <span className="text-[#c59d8a] font-normal"> / </span>
                      <span className="text-[#047857]">{problemSummary.socialGroupCount}</span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      Elderly / Wheelchair
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">
                      {problemSummary.elderlyCount}
                      <span className="text-[#c59d8a] font-normal"> / </span>
                      <span className="text-[#1f2a68]">{problemSummary.wheelchairCount}</span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      Conflicts / Sit-With
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#b91c1c]">
                      {problemSummary.conflictPairs}
                      <span className="text-[#c59d8a] font-normal"> / </span>
                      <span className="text-[#6d28d9]">{problemSummary.mandatoryGroupCount}</span>
                    </div>
                  </div>
                </div>
              )}
            </section>

            {error && (
              <div className="rounded-xl border border-red-300 bg-red-50/95 px-4 py-3 text-xs text-red-800 flex items-center gap-2 shadow-xs">
                <ShieldAlert className="h-4 w-4 shrink-0 text-red-600" />
                <span>
                  <strong>Error:</strong> {error}
                </span>
              </div>
            )}

            {cpsatResult?.status === 'INFEASIBLE' && (
              <div className="rounded-xl border border-red-300 bg-red-50/95 px-4 py-3 text-xs text-red-900 flex items-start gap-2.5 shadow-xs">
                <ShieldAlert className="h-4 w-4 shrink-0 text-red-600 mt-0.5" />
                <div>
                  <p className="font-bold">CP-SAT Proved This Event Configuration Infeasible</p>
                  <p className="mt-0.5 text-red-800">
                    {cpsatResult.infeasibility_reason ||
                      'Hard constraints conflict under current allocatable seats, accessibility bays, or mandatory sit-together links.'}
                  </p>
                </div>
              </div>
            )}

            {/* 1a. Configurable Constraint Rules & Objective Engine */}
            {problem && problemSummary && (
              <ConstraintConfigurator
                problem={problem}
                summary={problemSummary}
                schema={platformSchema}
                onChangeConstraints={(nextConstraints) =>
                  handleProblemChange({ ...problem, constraints: nextConstraints })
                }
                onChangeWeights={(nextWeights) =>
                  handleProblemChange({ ...problem, weights: nextWeights })
                }
                onChangeMode={(nextMode) =>
                  handleProblemChange({
                    ...problem,
                    event_config: { ...(problem.event_config || {}), optimisation_mode: nextMode },
                  })
                }
              />
            )}

            {/* 1b. Find the Perfect Match — Full-Width Horizontal Strip (Image 4: Perfect Match) */}
            <section className="jaipur-card rounded-2xl p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-5">
              <div className="flex items-center gap-4 min-w-0">
                {/* Image 4: Vintage Jaipur Tiger Matchbox Art */}
                <div className="h-20 w-16 shrink-0 rounded-xl overflow-hidden border-2 border-[#e06a92] shadow-md bg-[#f8b3ca]">
                  <img
                    src="/jaipur/04-perfect-match.jpg"
                    alt="You Are My Perfect Match Jaipur Art"
                    className="h-full w-full object-cover object-center"
                  />
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2.5">
                    <Cpu className="h-5 w-5 text-[#9f1d45] shrink-0" />
                    <h2 className="font-royal text-2xl sm:text-3xl font-bold tracking-tight text-[#7a1837]">
                      Find the Perfect Match
                    </h2>
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3 shrink-0">
                <button
                  type="button"
                  onClick={() => setIsDatasetModalOpen(true)}
                  className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#e5a3ba] bg-[#fdf0f5] px-4 py-2.5 text-xs font-semibold text-[#9f1d45] hover:bg-[#fae0ea] transition cursor-pointer"
                >
                  <Upload className="h-3.5 w-3.5" />
                  Upload Dataset
                  {customDatasets.length > 0 && (
                    <span className="ml-0.5 rounded-full bg-[#9f1d45]/15 px-1.5 py-0.2 text-[10px] font-mono font-bold text-[#9f1d45]">
                      {customDatasets.length}
                    </span>
                  )}
                </button>

                <button
                  type="button"
                  disabled={!problem || runningAction !== null}
                  onClick={handleCompareBoth}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-5 py-2.5 text-xs font-bold text-[#fffaf2] shadow-md hover:brightness-105 disabled:opacity-50 transition cursor-pointer"
                >
                  <Sparkles className="h-4 w-4 text-[#fde68a]" />
                  {runningAction === 'compare'
                    ? 'Running Greedy & CP-SAT...'
                    : 'Compare Both Solvers'}
                </button>
              </div>
            </section>

            {/* 2. Seating Visualisation */}
            {problem && (
              <SeatingCanvas
                problem={problem}
                greedy={greedyResult}
                cpsat={cpsatResult}
                activeView={activeView}
                onSelectView={setActiveView}
                onInspectGuest={(gid) => setExplainedGuestId(gid)}
              />
            )}

            {/* 3. Interactive Dataset & Input Editor */}
            {problem && (
              <InputEditor
                problem={problem}
                onChangeProblem={handleProblemChange}
                onResizeProblem={handleResizeProblem}
                onOpenDatasetModal={() => setIsDatasetModalOpen(true)}
              />
            )}
          </>
        )}

      </main>

      {/* Global Upload / Load Dataset Modal */}
      <DatasetModal
        isOpen={isDatasetModalOpen}
        onClose={() => setIsDatasetModalOpen(false)}
        activePhase={phaseTab === 'live' ? 'phase2' : 'phase1'}
        onLoadDataset={handleLoadNewDataset}
      />

      {/* Phase 4A WHY Engine & Counterfactual Side Drawer */}
      <GuestExplainDrawer
        isOpen={
          (explainedGuestId !== null && phaseTab === 'event') ||
          (labExplainContext !== null && phaseTab === 'lab')
        }
        onClose={() => {
          setExplainedGuestId(null)
          setLabExplainContext(null)
        }}
        problem={phaseTab === 'lab' && labExplainContext ? labExplainContext.problem : problem}
        assignments={
          phaseTab === 'lab' && labExplainContext
            ? labExplainContext.solution?.assignments || {}
            : (activeView === 'cpsat' ? cpsatResult : greedyResult)?.assignments || {}
        }
        guestId={
          phaseTab === 'lab' && labExplainContext ? labExplainContext.guestId : explainedGuestId
        }
        solverName={
          phaseTab === 'lab' && labExplainContext
            ? labExplainContext.solverName
            : activeView === 'cpsat'
              ? 'CP-SAT'
              : 'Greedy'
        }
        solverStatus={
          phaseTab === 'lab' && labExplainContext
            ? labExplainContext.solution?.status || 'UNKNOWN'
            : (activeView === 'cpsat' ? cpsatResult : greedyResult)?.status || 'UNKNOWN'
        }
        mode="weighted"
        onSelectGuest={(gid) => {
          if (phaseTab === 'lab' && labExplainContext) {
            setLabExplainContext({ ...labExplainContext, guestId: gid })
          } else {
            setExplainedGuestId(gid)
          }
        }}
      />

      {/* Background-Removed Jaipur Auto-Rickshaw Live Allocation & Diplomacy Chatbot */}
      <AutoChatbot
        liveSessionId={liveSessionInfo.sessionId}
        liveProblem={liveSessionInfo.problem}
        fallbackProblem={problem}
        liveMode={liveSessionInfo.mode}
        timeLimitSeconds={liveSessionInfo.timeLimit}
        onChatbotExecuted={(botRes) => {
          if (botRes.latest_event_result || botRes.initialised_session) {
            setPhaseTab('live')
            setPendingBotUpdate(botRes)
          }
        }}
      />
    </div>
  )
}
