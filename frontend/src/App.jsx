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
import GuestExplainDrawer from './components/GuestExplainDrawer'
import InputEditor from './components/InputEditor'
import Phase2Workspace from './components/Phase2Workspace'
import SeatingCanvas from './components/SeatingCanvas'
import SocialGraphPanel from './components/SocialGraphPanel'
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
  const [explainedGuestId, setExplainedGuestId] = useState(null)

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
      setToast(`Loaded "${title}" (${newProblem.guests.length} guests) into Live-Event Reallocation.`)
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
      source: selectedCustom ? selectedCustom.source : 'From Pre-Event Allocation',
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
    <div className="min-h-screen text-[#2c1810] pb-14">
      {/* Ornamental Jaipur Pink-City Top Ribbon */}
      <div className="jaipur-ribbon h-1.5 w-full" />

      {/* Sticky Royal Jaipur Header */}
      <header className="sticky top-0 z-30 border-b border-[#d8b49b]/70 bg-[#fff8f1]/90 backdrop-blur-md shadow-[0_4px_20px_-10px_rgba(122,31,61,0.18)]">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3">
          {/* Nimbu Mirchi Official Brand Logo + Phase Switcher */}
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-3">
              <div
                title="Shunya — Jaipur Royal Shaadi Seating Solver"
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
                    Shunya · Shaadi Seating Solver
                  </h1>
                  <span className="hidden md:inline-flex items-center rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2.5 py-0.5 text-[10px] font-bold text-[#9f1d45]">
                    Jaipur Edition · CP-SAT
                  </span>
                </div>
                <p className="text-[11px] text-[#7c5647] mt-0.5">
                  {phaseTab === 'phase1'
                    ? 'Pre-Event Allocation · Royal Darbar Constraint Optimisation & Benchmark Studio'
                    : 'Live-Event Reallocation · Real-Time Ceremony Changes & Minimum Guest Disruption'}
                </p>
              </div>
            </div>

            <div className="inline-flex rounded-xl border border-[#dfbda7] bg-[#f7e7da]/80 p-1 text-xs">
              <button
                type="button"
                onClick={() => setPhaseTab('phase1')}
                className={`rounded-lg px-3.5 py-1.5 font-semibold transition cursor-pointer ${
                  phaseTab === 'phase1'
                    ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                    : 'text-[#6c4134] hover:text-[#7a1837]'
                }`}
              >
                Pre-Event Allocation
              </button>
              <button
                type="button"
                onClick={() => setPhaseTab('phase2')}
                className={`rounded-lg px-3.5 py-1.5 font-semibold transition cursor-pointer ${
                  phaseTab === 'phase2'
                    ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                    : 'text-[#6c4134] hover:text-[#7a1837]'
                }`}
              >
                Live-Event Reallocation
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

        {phaseTab === 'phase2' ? (
          <Phase2Workspace
            customDatasets={customDatasets}
            onOpenDatasetModal={() => setIsDatasetModalOpen(true)}
            pendingDataset={pendingPhase2Dataset}
            onConsumePendingDataset={() => setPendingPhase2Dataset(null)}
          />
        ) : (
          <>
            {/* Hawa Mahal Royal Hero + Dataset Selector Card */}
            <section className="jaipur-card rounded-2xl overflow-hidden">
              {/* Image 1: Hawa Mahal Panoramic Palace Banner */}
              <div className="relative h-44 sm:h-52 w-full overflow-hidden border-b border-[#e2bfa9]">
                <img
                  src="/jaipur/01-hawa-mahal.jpg"
                  alt="Jaipur Hawa Mahal Royal Banner"
                  className="h-full w-full object-cover object-[center_26%] scale-[1.03]"
                />
                <div className="absolute inset-0 bg-gradient-to-r from-[#4b1024]/88 via-[#7a1837]/65 to-[#1f2a68]/25" />
                <div className="absolute inset-0 bg-gradient-to-t from-[#3a0d1c]/75 via-transparent to-transparent" />

                <div className="absolute inset-0 p-5 sm:p-6 flex flex-col justify-between">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider border backdrop-blur-sm ${
                          selectedCustom
                            ? 'bg-amber-400/25 text-amber-100 border-amber-300/60'
                            : 'bg-white/20 text-[#fff6ec] border-white/35'
                        }`}
                      >
                        <Database className="h-3 w-3" />
                        {selectedCustom ? `Custom · ${selectedCustom.source}` : 'Pink City Built-in Scenario'}
                      </span>
                      <span className="font-mono text-[11px] text-[#f9d7e3]">
                        ID: {selectedScenarioId}
                      </span>
                    </div>

                    <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full bg-black/25 backdrop-blur-sm border border-[#f5c89b]/40 px-3 py-1 text-[10px] font-semibold tracking-wider uppercase text-[#fde6c8]">
                      ✦ Padharo Mhare Des · Jaipur Wedding Engine ✦
                    </span>
                  </div>

                  <div className="flex flex-wrap items-end justify-between gap-4">
                    <div className="min-w-0 max-w-2xl">
                      <h2 className="font-royal text-2xl sm:text-3xl font-bold text-[#fffaf2] drop-shadow-xs truncate">
                        {problem?.name || selectedBuiltIn?.title || 'Loading scenario...'}
                      </h2>
                      {selectedBuiltIn && (
                        <p className="text-xs text-[#fce4ec] mt-1 line-clamp-2">
                          {selectedBuiltIn.expected}
                        </p>
                      )}
                    </div>

                    {/* Dataset Switcher + Actions */}
                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        aria-label="Active dataset"
                        value={selectedScenarioId}
                        onChange={(e) => loadScenario(e.target.value)}
                        className="rounded-xl border border-[#f0c5a8]/70 bg-[#fffaf4]/95 px-3 py-2 text-xs font-medium text-[#3b1c14] focus:border-[#d97706] focus:outline-none max-w-xs sm:max-w-sm shadow-sm"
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
                        <optgroup label="Built-in Pre-Event Allocation Scenarios">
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
                        title="Load this exact dataset into Live-Event Reallocation"
                      >
                        Open in Live-Event Reallocation <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    </div>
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
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      Tables &amp; Seats
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">
                      {problemSummary.tableCount}
                      <span className="text-xs font-normal text-[#8c6454]">
                        {' '}
                        ({problemSummary.totalSeats} seats)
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
                        className={`h-full rounded-full transition-all ${
                          problemSummary.guestCount > problemSummary.totalSeats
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
                      Family Groups
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#1f2a68]">
                      {problemSummary.familyCount}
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
                      Conflict Pairs
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#b91c1c]">
                      {problemSummary.conflictPairs}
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

            {/* 1. Algorithm Execution (Image 4: Perfect Match) & Constraint Rules (Image 5: Dil Se Desi) */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <section className="lg:col-span-7 jaipur-card rounded-2xl p-5 flex flex-col sm:flex-row gap-4">
                {/* Image 5: Dil se Desi Arch Art Card */}
                <div className="hidden sm:block w-32 shrink-0 rounded-xl overflow-hidden border-2 border-[#d97706]/50 shadow-sm relative bg-[#0c1452]">
                  <img
                    src="/jaipur/05-dil-se-desi.jpg"
                    alt="Dil Se Desi Jaipur Arch"
                    className="h-full w-full object-cover object-center"
                  />
                  <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-[#0c1452]/90 via-transparent to-transparent p-2 text-center">
                    <span className="text-[9px] font-bold uppercase tracking-widest text-[#fde68a]">
                      Shahi Rules
                    </span>
                  </div>
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <h2 className="font-royal text-xl font-bold text-[#7a1837]">
                        Constraint Rules &amp; Objective
                      </h2>
                      <p className="text-[11px] text-[#7c5647] mt-0.5">
                        Shared identically by Greedy Baseline and OR-Tools CP-SAT for fair comparison.
                      </p>
                    </div>
                  </div>

                  <div className="mt-3.5 grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-xs">
                    <div className="rounded-xl border border-[#e6cbb8] bg-white/80 p-3.5">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-[#9f1d45] mb-2">
                        Hard Constraints (Must Pass)
                      </div>
                      <ul className="space-y-1.5 text-[#3e2218]">
                        <li className="flex items-start gap-2">
                          <span className="h-1.5 w-1.5 rounded-full bg-[#b5335d] mt-1.5 shrink-0" />
                          Every guest assigned exactly once
                        </li>
                        <li className="flex items-start gap-2">
                          <span className="h-1.5 w-1.5 rounded-full bg-[#b5335d] mt-1.5 shrink-0" />
                          Physical seat-unit capacity never exceeded
                        </li>
                        <li className="flex items-start gap-2">
                          <span className="h-1.5 w-1.5 rounded-full bg-[#b5335d] mt-1.5 shrink-0" />
                          Wheelchair users on accessible tables with bays
                        </li>
                        <li className="flex items-start gap-2">
                          <span className="h-1.5 w-1.5 rounded-full bg-[#b5335d] mt-1.5 shrink-0" />
                          Grandparents guaranteed warm &amp; draught-free tables
                        </li>
                        <li className="flex items-start gap-2">
                          <span className="h-1.5 w-1.5 rounded-full bg-[#b5335d] mt-1.5 shrink-0" />
                          Conflicting guests (feuding uncles) separated
                        </li>
                      </ul>
                    </div>

                    <div className="rounded-xl border border-[#e6cbb8] bg-white/80 p-3.5">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-[#1f2a68] mb-2">
                        Soft Preferences (Penalties)
                      </div>
                      <ul className="space-y-2.5 text-[#3e2218]">
                        <li className="flex items-center justify-between gap-2">
                          <span>Family grouping (per split)</span>
                          <span className="rounded-md bg-[#eef0fb] border border-[#c7cdf0] px-2 py-0.5 font-mono font-bold text-[#1f2a68]">
                            +{weights.family_split}
                          </span>
                        </li>
                        <li className="flex items-center justify-between gap-2">
                          <span>Elderly without heater</span>
                          <span className="rounded-md bg-amber-100 border border-amber-300 px-2 py-0.5 font-mono font-bold text-amber-900">
                            +{weights.elderly_no_heater}
                          </span>
                        </li>
                        <li className="flex items-center justify-between gap-2">
                          <span>Warm-table preference</span>
                          <span className="rounded-md bg-rose-100 border border-rose-200 px-2 py-0.5 font-mono font-bold text-rose-900">
                            +15
                          </span>
                        </li>
                      </ul>
                    </div>
                  </div>
                </div>
              </section>

              {/* Run Solvers Card featuring Image 4: You Are My Perfect Match */}
              <section className="lg:col-span-5 jaipur-card rounded-2xl p-5 flex flex-col justify-between relative overflow-hidden">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <Cpu className="h-4 w-4 text-[#9f1d45]" />
                      <h2 className="font-royal text-xl font-bold text-[#7a1837]">
                        Find the Perfect Match
                      </h2>
                    </div>
                    <p className="text-[11px] text-[#7c5647] mt-1">
                      Execute Greedy Baseline and Google OR-Tools CP-SAT directly on the active wedding dataset.
                    </p>
                  </div>

                  {/* Image 4: Vintage Jaipur Tiger Matchbox Art */}
                  <div className="h-24 w-18 shrink-0 rounded-xl overflow-hidden border-2 border-[#e06a92] shadow-md bg-[#f8b3ca] rotate-1">
                    <img
                      src="/jaipur/04-perfect-match.jpg"
                      alt="You Are My Perfect Match Jaipur Art"
                      className="h-full w-full object-cover object-center"
                    />
                  </div>
                </div>

                <div className="mt-4 space-y-2.5">
                  <button
                    type="button"
                    disabled={!problem || runningAction !== null}
                    onClick={handleCompareBoth}
                    className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-4 py-2.5 text-xs font-bold text-[#fffaf2] shadow-md hover:brightness-105 disabled:opacity-50 transition cursor-pointer"
                  >
                    <Sparkles className="h-4 w-4 text-[#fde68a]" />
                    {runningAction === 'compare'
                      ? 'Running Greedy & CP-SAT...'
                      : 'Compare Both Solvers'}
                  </button>

                  <div className="grid grid-cols-2 gap-2.5">
                    <button
                      type="button"
                      disabled={!problem || runningAction !== null}
                      onClick={handleRunCpsat}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#c7cdf0] bg-[#f4f5fc] px-3.5 py-2 text-xs font-semibold text-[#1f2a68] hover:bg-[#e7eaf9] disabled:opacity-50 transition cursor-pointer"
                    >
                      <Play className="h-3.5 w-3.5" />
                      {runningAction === 'cpsat' ? 'Solving...' : 'Run CP-SAT'}
                    </button>

                    <button
                      type="button"
                      disabled={!problem || runningAction !== null}
                      onClick={handleRunGreedy}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#e0c3af] bg-white px-3.5 py-2 text-xs font-semibold text-[#6b3a2c] hover:bg-[#fdf2e9] disabled:opacity-50 transition cursor-pointer"
                    >
                      <Zap className="h-3.5 w-3.5 text-[#d97706]" />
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
                onInspectGuest={(gid) => setExplainedGuestId(gid)}
              />
            )}

            {/* 2b. Phase 4A Interactive Social Relationship Graph */}
            {problem && (
              <SocialGraphPanel
                problem={problem}
                assignments={(activeView === 'cpsat' ? cpsatResult : greedyResult)?.assignments || null}
                greedyBreakdown={greedyResult?.breakdown || null}
                cpsatBreakdown={cpsatResult?.breakdown || null}
                onReplaceProblem={handleProblemChange}
                onInspectGuest={(gid) => setExplainedGuestId(gid)}
                disabled={runningAction !== null}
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

        {/* Jaipur Royal Heritage Footer Strip showcasing the complete visual collection */}
        <footer className="jaipur-card rounded-2xl px-5 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="h-10 w-8 jharokha-frame overflow-hidden border border-[#d97706] shadow-xs shrink-0">
              <img
                src="/jaipur/09-nimbu-mirchi-logo.jpg"
                alt="Shunya Nimbu Mirchi Seal"
                className="h-full w-full object-cover"
              />
            </div>
            <div>
              <div className="font-royal text-base font-bold text-[#7a1837]">
                Shunya — Pink City Constraint Engine
              </div>
              <p className="text-[11px] text-[#7c5647]">
                Google OR-Tools CP-SAT · State-Aware Greedy · Independent Validation · Built for Amazon Winter Hacks
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {[
              { src: '/jaipur/01-hawa-mahal.jpg', alt: 'Hawa Mahal' },
              { src: '/jaipur/02-alta-hands.jpg', alt: 'Alta Hands' },
              { src: '/jaipur/03-royal-elephant.jpg', alt: 'Royal Elephant' },
              { src: '/jaipur/04-perfect-match.jpg', alt: 'Perfect Match' },
              { src: '/jaipur/05-dil-se-desi.jpg', alt: 'Dil Se Desi' },
              { src: '/jaipur/06-lotus-hands.jpg', alt: 'Lotus Harmony' },
              { src: '/jaipur/08-pink-arches.jpg', alt: 'Jaipur Arches' },
            ].map((art) => (
              <div
                key={art.src}
                title={art.alt}
                className="h-8 w-8 rounded-lg overflow-hidden border border-[#d9a68c] shadow-2xs"
              >
                <img
                  src={art.src}
                  alt={art.alt}
                  className="h-full w-full object-cover object-center scale-110"
                />
              </div>
            ))}
          </div>
        </footer>
      </main>

      {/* Global Upload / Load Dataset Modal */}
      <DatasetModal
        isOpen={isDatasetModalOpen}
        onClose={() => setIsDatasetModalOpen(false)}
        activePhase={phaseTab}
        onLoadDataset={handleLoadNewDataset}
      />

      {/* Phase 4A WHY Engine & Counterfactual Side Drawer */}
      <GuestExplainDrawer
        isOpen={explainedGuestId !== null && phaseTab === 'phase1'}
        onClose={() => setExplainedGuestId(null)}
        problem={problem}
        assignments={(activeView === 'cpsat' ? cpsatResult : greedyResult)?.assignments || {}}
        guestId={explainedGuestId}
        solverName={activeView === 'cpsat' ? 'CP-SAT' : 'Greedy'}
        solverStatus={(activeView === 'cpsat' ? cpsatResult : greedyResult)?.status || 'UNKNOWN'}
        mode="weighted"
        onSelectGuest={(gid) => setExplainedGuestId(gid)}
      />
    </div>
  )
}
