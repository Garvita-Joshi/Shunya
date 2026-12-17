import { useEffect, useMemo, useState } from 'react'
import {
  ArrowRight,
  CheckCircle2,
  Cpu,
  Database,
  Play,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Trash2,
  Upload,
  Users,
  Zap,
} from 'lucide-react'
import {
  fetchPhase1Scenarios,
  runCompareSolvers,
  runCpsatSolver,
  runGreedySolver,
} from './api'
import ComparisonTable from './components/ComparisonTable'
import DatasetModal from './components/DatasetModal'
import InputEditor from './components/InputEditor'
import Phase2Workspace from './components/Phase2Workspace'
import SeatingCanvas from './components/SeatingCanvas'
import ValidationPanel from './components/ValidationPanel'
import {
  loadSavedCustomDatasets,
  saveCustomDatasets,
  summarizeDataset,
} from './utils/datasetUtils'

function cloneProblem(p) {
  return JSON.parse(JSON.stringify(p))
}

export default function App() {
  const [phaseTab, setPhaseTab] = useState('phase1')
  const [scenarios, setScenarios] = useState([])
  const [customDatasets, setCustomDatasets] = useState(() => loadSavedCustomDatasets())
  const [weights, setWeights] = useState({ family_split: 100, elderly_no_heater: 50 })
  const [selectedScenarioId, setSelectedScenarioId] = useState('basic_allocation')
  const [problem, setProblem] = useState(null)

  const [greedyResult, setGreedyResult] = useState(null)
  const [cpsatResult, setCpsatResult] = useState(null)
  const [activeView, setActiveView] = useState('cpsat')

  const [runningAction, setRunningAction] = useState(null) // 'greedy' | 'cpsat' | 'compare' | null
  const [error, setError] = useState(null)
  const [toast, setToast] = useState(null)
  const [isDatasetModalOpen, setIsDatasetModalOpen] = useState(false)

  // Used to hand off a newly uploaded/selected dataset directly into Phase 2
  const [pendingPhase2Dataset, setPendingPhase2Dataset] = useState(null)

  useEffect(() => {
    let cancelled = false
    async function init() {
      try {
        const data = await fetchPhase1Scenarios()
        if (cancelled) return
        setScenarios(data.scenarios || [])
        if (data.weights) setWeights(data.weights)
        const first = data.scenarios?.[0]
        if (first) {
          setSelectedScenarioId(first.id)
          setProblem(cloneProblem(first.problem))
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

  const selectedBuiltIn = scenarios.find((s) => s.id === selectedScenarioId)
  const selectedCustom = customDatasets.find((d) => d.id === selectedScenarioId)

  const problemSummary = useMemo(() => summarizeDataset(problem), [problem])

  const loadScenario = (scenarioId) => {
    const builtIn = scenarios.find((s) => s.id === scenarioId)
    if (builtIn) {
      setSelectedScenarioId(builtIn.id)
      setProblem(cloneProblem(builtIn.problem))
      setGreedyResult(null)
      setCpsatResult(null)
      setError(null)
      return
    }
    const custom = customDatasets.find((d) => d.id === scenarioId)
    if (custom) {
      setSelectedScenarioId(custom.id)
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
      setPhaseTab('phase2')
      setPendingPhase2Dataset(entry)
      setToast(`Loaded "${title}" (${newProblem.guests.length} guests) into Phase 2.`)
    } else {
      setPhaseTab('phase1')
      setSelectedScenarioId(entry.id)
      setProblem(cloneProblem(newProblem))
      setGreedyResult(null)
      setCpsatResult(null)
      setError(null)
      setToast(`Loaded "${title}" (${newProblem.guests.length} guests, ${newProblem.tables.length} tables).`)
    }
  }

  const handleDeleteCustomDataset = (datasetId) => {
    const remaining = customDatasets.filter((d) => d.id !== datasetId)
    setCustomDatasets(remaining)
    if (selectedScenarioId === datasetId) {
      const fallback = remaining[0] || scenarios[0]
      if (fallback) {
        setSelectedScenarioId(fallback.id)
        setProblem(cloneProblem(fallback.problem))
        setGreedyResult(null)
        setCpsatResult(null)
      }
    }
    setToast('Removed custom dataset from saved list.')
  }

  const handleSendCurrentToPhase2 = () => {
    if (!problem) return
    const entry = {
      id: selectedCustom ? selectedCustom.id : `custom_${Date.now()}`,
      title: problem.name || selectedBuiltIn?.title || 'Current Dataset',
      source: selectedCustom ? selectedCustom.source : 'From Phase 1',
      createdAt: new Date().toISOString(),
      problem: cloneProblem(problem),
    }
    if (!customDatasets.some((d) => d.id === entry.id)) {
      setCustomDatasets((prev) => [entry, ...prev])
    }
    setPhaseTab('phase2')
    setPendingPhase2Dataset(entry)
  }

  const handleReset = () => {
    loadScenario(selectedScenarioId)
  }

  const handleProblemChange = (nextProblem) => {
    setProblem(nextProblem)
    setGreedyResult(null)
    setCpsatResult(null)
    setError(null)
  }

  const handleResizeProblem = ({ guestCount, tableCount, tableCapacity }) => {
    if (!problem) return
    const nextGuests = []
    let maxGuestId = 100
    for (let i = 0; i < Math.min(guestCount, problem.guests.length); i++) {
      const g = { ...problem.guests[i] }
      if (g.id > maxGuestId) maxGuestId = g.id
      nextGuests.push(g)
    }
    for (let i = nextGuests.length; i < guestCount; i++) {
      maxGuestId += 1
      nextGuests.push({
        id: maxGuestId,
        name: `Guest ${i + 1}`,
        family_id: null,
        elderly: false,
        wheelchair: false,
        conflicts: [],
      })
    }
    const validIds = new Set(nextGuests.map((g) => g.id))
    nextGuests.forEach((g) => {
      g.conflicts = (g.conflicts || []).filter((c) => validIds.has(c))
    })

    const nextTables = []
    let maxTableId = 0
    for (let i = 0; i < Math.min(tableCount, problem.tables.length); i++) {
      const t = { ...problem.tables[i], capacity: tableCapacity }
      if (t.id > maxTableId) maxTableId = t.id
      nextTables.push(t)
    }
    for (let i = nextTables.length; i < tableCount; i++) {
      maxTableId += 1
      nextTables.push({
        id: maxTableId,
        capacity: tableCapacity,
        near_heater: i < Math.max(1, Math.round(tableCount * 0.4)),
        accessible: i < Math.max(1, Math.round(tableCount * 0.25)),
        available: true,
      })
    }

    handleProblemChange({
      ...problem,
      name: `Custom (${guestCount} guests, ${tableCount} tables of ${tableCapacity})`,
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
      const data = await runCompareSolvers(problem)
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
    <div className="min-h-screen text-slate-900 pb-12">
      {/* Sticky Top Header */}
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/88 backdrop-blur-md">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          {/* Brand + Phase Switcher */}
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2.5">
              <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-indigo-600 via-indigo-600 to-amber-500 text-white flex items-center justify-center shadow-sm font-bold text-sm tracking-tight">
                शू
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="text-sm sm:text-base font-extrabold tracking-tight text-slate-950">
                    Shaadi Seating Solver
                  </h1>
                  <span className="hidden md:inline-flex items-center rounded-full bg-indigo-50 border border-indigo-200/80 px-2 py-0.5 text-[10px] font-bold text-indigo-700">
                    OR-Tools CP-SAT
                  </span>
                </div>
                <p className="text-[11px] text-slate-500">
                  {phaseTab === 'phase1'
                    ? 'Phase 1 · Constraint Optimisation & Benchmark Studio'
                    : 'Phase 2 · Live Dynamic Reallocation & Minimum Disruption'}
                </p>
              </div>
            </div>

            <div className="inline-flex rounded-xl border border-slate-200 bg-slate-100/80 p-1 text-xs">
              <button
                type="button"
                onClick={() => setPhaseTab('phase1')}
                className={`rounded-lg px-3 py-1.5 font-semibold transition ${
                  phaseTab === 'phase1'
                    ? 'bg-white text-indigo-700 shadow-xs'
                    : 'text-slate-600 hover:text-slate-950'
                }`}
              >
                Phase 1
              </button>
              <button
                type="button"
                onClick={() => setPhaseTab('phase2')}
                className={`rounded-lg px-3 py-1.5 font-semibold transition ${
                  phaseTab === 'phase2'
                    ? 'bg-white text-indigo-700 shadow-xs'
                    : 'text-slate-600 hover:text-slate-950'
                }`}
              >
                Phase 2
              </button>
            </div>
          </div>

          {/* Right Action Controls: Prominent Upload / Load Dataset button always visible */}
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setIsDatasetModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-700 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:from-indigo-700 hover:to-indigo-800 transition cursor-pointer"
            >
              <Upload className="h-3.5 w-3.5" />
              Upload / Load Dataset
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
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900 flex items-center justify-between shadow-xs">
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

        {phaseTab === 'phase2' ? (
          <Phase2Workspace
            customDatasets={customDatasets}
            onOpenDatasetModal={() => setIsDatasetModalOpen(true)}
            pendingDataset={pendingPhase2Dataset}
            onConsumePendingDataset={() => setPendingPhase2Dataset(null)}
          />
        ) : (
          <>
            {/* Dataset Selector & Context Hero Card */}
            <section className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-xs space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-1.5 min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider border ${
                        selectedCustom
                          ? 'bg-amber-50 text-amber-800 border-amber-200'
                          : 'bg-indigo-50 text-indigo-700 border-indigo-200'
                      }`}
                    >
                      <Database className="h-3 w-3" />
                      {selectedCustom ? `Custom · ${selectedCustom.source}` : 'Built-in Scenario'}
                    </span>
                    <span className="font-mono text-[11px] text-slate-400">
                      ID: {selectedScenarioId}
                    </span>
                  </div>
                  <h2 className="text-base sm:text-lg font-bold text-slate-950 truncate">
                    {problem?.name || selectedBuiltIn?.title || 'Loading scenario...'}
                  </h2>
                  {selectedBuiltIn && (
                    <p className="text-xs text-slate-500">{selectedBuiltIn.expected}</p>
                  )}
                </div>

                {/* Dataset Switcher + Actions */}
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label="Active dataset"
                    value={selectedScenarioId}
                    onChange={(e) => loadScenario(e.target.value)}
                    className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 focus:border-indigo-500 focus:outline-none max-w-xs sm:max-w-sm shadow-2xs"
                  >
                    {customDatasets.length > 0 && (
                      <optgroup label="Custom Loaded Datasets">
                        {customDatasets.map((d) => (
                          <option key={d.id} value={d.id}>
                            ★ {d.title} ({d.problem.guests.length}g / {d.problem.tables.length}t)
                          </option>
                        ))}
                      </optgroup>
                    )}
                    <optgroup label="Built-in Phase 1 Scenarios">
                      {scenarios.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.title}
                        </option>
                      ))}
                    </optgroup>
                  </select>

                  {selectedCustom && (
                    <button
                      type="button"
                      onClick={() => handleDeleteCustomDataset(selectedCustom.id)}
                      title="Delete this custom dataset"
                      className="inline-flex items-center gap-1 rounded-xl border border-red-200 bg-red-50 px-2.5 py-2 text-xs font-medium text-red-700 hover:bg-red-100 transition"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={handleReset}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
                  >
                    <RotateCcw className="h-3.5 w-3.5" /> Reset
                  </button>

                  <button
                    type="button"
                    onClick={handleSendCurrentToPhase2}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50/80 px-3 py-2 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 transition"
                    title="Load this exact dataset into Phase 2 Dynamic Reallocation"
                  >
                    Open in Phase 2 <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              {/* KPI Overview Strip */}
              {problemSummary && (
                <div className="pt-3 border-t border-slate-100 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
                  <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 flex items-center gap-1">
                      <Users className="h-3 w-3 text-indigo-500" /> Guests
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-slate-900">
                      {problemSummary.guestCount}
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      Tables &amp; Seats
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-slate-900">
                      {problemSummary.tableCount}
                      <span className="text-xs font-normal text-slate-500">
                        {' '}
                        ({problemSummary.totalSeats} seats)
                      </span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5">
                    <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      <span>Capacity Fill</span>
                      <span className="font-mono text-slate-700">{problemSummary.utilizationPct}%</span>
                    </div>
                    <div className="mt-2.5 h-2 w-full rounded-full bg-slate-200 overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all ${
                          problemSummary.guestCount > problemSummary.totalSeats
                            ? 'bg-red-500'
                            : problemSummary.utilizationPct > 90
                              ? 'bg-amber-500'
                              : 'bg-emerald-500'
                        }`}
                        style={{ width: `${problemSummary.utilizationPct}%` }}
                      />
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      Family Groups
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-indigo-700">
                      {problemSummary.familyCount}
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      Elderly / Wheelchair
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-slate-900">
                      {problemSummary.elderlyCount}
                      <span className="text-slate-400 font-normal"> / </span>
                      <span className="text-indigo-700">{problemSummary.wheelchairCount}</span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      Conflict Pairs
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-rose-600">
                      {problemSummary.conflictPairs}
                    </div>
                  </div>
                </div>
              )}
            </section>

            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700 flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 shrink-0 text-red-600" />
                <span>
                  <strong>Error:</strong> {error}
                </span>
              </div>
            )}

            {/* 1. Algorithm Execution & Constraint Configuration */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <section className="lg:col-span-7 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-xs">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-bold text-slate-900">Constraint Rules &amp; Objective</h2>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      Shared identically by Greedy Baseline and OR-Tools CP-SAT for fair comparison.
                    </p>
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  <div className="rounded-xl border border-slate-200/80 bg-slate-50/60 p-3.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-2">
                      Hard Constraints (Must Pass)
                    </div>
                    <ul className="space-y-1.5 text-slate-700">
                      <li className="flex items-center gap-2">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                        Every guest assigned exactly once
                      </li>
                      <li className="flex items-center gap-2">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                        Physical seat-unit capacity never exceeded
                      </li>
                      <li className="flex items-center gap-2">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                        Wheelchair users on accessible tables with physical bays
                      </li>
                      <li className="flex items-center gap-2">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                        Grandparents guaranteed warm &amp; draught-free tables
                      </li>
                      <li className="flex items-center gap-2">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                        Conflicting guests (e.g. feuding uncles) separated
                      </li>
                    </ul>
                  </div>

                  <div className="rounded-xl border border-slate-200/80 bg-slate-50/60 p-3.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-2">
                      Soft Preferences (Penalty Weights)
                    </div>
                    <ul className="space-y-2.5 text-slate-700">
                      <li className="flex items-center justify-between">
                        <span>Family grouping (per split)</span>
                        <span className="rounded-md bg-indigo-100 px-2 py-0.5 font-mono font-bold text-indigo-800">
                          +{weights.family_split}
                        </span>
                      </li>
                      <li className="flex items-center justify-between">
                        <span>Elderly without heater</span>
                        <span className="rounded-md bg-amber-100 px-2 py-0.5 font-mono font-bold text-amber-800">
                          +{weights.elderly_no_heater}
                        </span>
                      </li>
                      <li className="flex items-center justify-between">
                        <span>Individual warm-table preference</span>
                        <span className="rounded-md bg-orange-100 px-2 py-0.5 font-mono font-bold text-orange-800">
                          +15
                        </span>
                      </li>
                    </ul>
                  </div>
                </div>
              </section>

              <section className="lg:col-span-5 rounded-2xl border border-indigo-200/80 bg-gradient-to-br from-indigo-50/50 via-white to-amber-50/40 p-5 shadow-xs flex flex-col justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <Cpu className="h-4 w-4 text-indigo-600" />
                    <h2 className="text-sm font-bold text-slate-900">Run Optimisation Solvers</h2>
                  </div>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Execute Greedy and Google OR-Tools CP-SAT directly on the active dataset.
                  </p>
                </div>

                <div className="mt-4 space-y-2.5">
                  <button
                    type="button"
                    disabled={!problem || runningAction !== null}
                    onClick={handleCompareBoth}
                    className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-bold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-50 transition cursor-pointer"
                  >
                    <Sparkles className="h-4 w-4 text-amber-300" />
                    {runningAction === 'compare'
                      ? 'Running Greedy & CP-SAT...'
                      : 'Compare Both Solvers'}
                  </button>

                  <div className="grid grid-cols-2 gap-2.5">
                    <button
                      type="button"
                      disabled={!problem || runningAction !== null}
                      onClick={handleRunCpsat}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-indigo-200 bg-white px-3.5 py-2 text-xs font-semibold text-indigo-700 hover:bg-indigo-50 disabled:opacity-50 transition cursor-pointer"
                    >
                      <Play className="h-3.5 w-3.5" />
                      {runningAction === 'cpsat' ? 'Solving...' : 'Run CP-SAT'}
                    </button>

                    <button
                      type="button"
                      disabled={!problem || runningAction !== null}
                      onClick={handleRunGreedy}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50 transition cursor-pointer"
                    >
                      <Zap className="h-3.5 w-3.5 text-amber-500" />
                      {runningAction === 'greedy' ? 'Running...' : 'Run Greedy'}
                    </button>
                  </div>
                </div>
              </section>
            </div>

            {/* 2. Seating Visualisation */}
            {problem && (
              <SeatingCanvas
                problem={problem}
                greedy={greedyResult}
                cpsat={cpsatResult}
                activeView={activeView}
                onSelectView={setActiveView}
              />
            )}

            {/* 3. Validation + Algorithm Comparison */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <div className="lg:col-span-5">
                <ValidationPanel
                  greedy={greedyResult}
                  cpsat={cpsatResult}
                  activeView={activeView}
                />
              </div>
              <div className="lg:col-span-7">
                <ComparisonTable greedy={greedyResult} cpsat={cpsatResult} />
              </div>
            </div>

            {/* 4. Interactive Dataset & Input Editor */}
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
        activePhase={phaseTab}
        onLoadDataset={handleLoadNewDataset}
      />
    </div>
  )
}
