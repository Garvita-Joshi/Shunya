import { useEffect, useState } from 'react'
import { Play, RotateCcw } from 'lucide-react'
import {
  fetchPhase1Scenarios,
  runCompareSolvers,
  runCpsatSolver,
  runGreedySolver,
} from './api'
import ComparisonTable from './components/ComparisonTable'
import InputEditor from './components/InputEditor'
import Phase2Workspace from './components/Phase2Workspace'
import SeatingCanvas from './components/SeatingCanvas'
import ValidationPanel from './components/ValidationPanel'

function cloneProblem(p) {
  return JSON.parse(JSON.stringify(p))
}

export default function App() {
  const [phaseTab, setPhaseTab] = useState('phase1')
  const [scenarios, setScenarios] = useState([])
  const [weights, setWeights] = useState({ family_split: 100, elderly_no_heater: 50 })
  const [selectedScenarioId, setSelectedScenarioId] = useState('basic_allocation')
  const [problem, setProblem] = useState(null)

  const [greedyResult, setGreedyResult] = useState(null)
  const [cpsatResult, setCpsatResult] = useState(null)
  const [activeView, setActiveView] = useState('cpsat')

  const [runningAction, setRunningAction] = useState(null) // 'greedy' | 'cpsat' | 'compare' | null
  const [error, setError] = useState(null)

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

  const selectedScenario = scenarios.find((s) => s.id === selectedScenarioId)

  const loadScenario = (scenarioId) => {
    const found = scenarios.find((s) => s.id === scenarioId)
    if (!found) return
    setSelectedScenarioId(found.id)
    setProblem(cloneProblem(found.problem))
    setGreedyResult(null)
    setCpsatResult(null)
    setError(null)
  }

  const handleReset = () => {
    loadScenario(selectedScenarioId)
  }

  const handleLoadSample = () => {
    const sample = scenarios.find((s) => s.id === 'combined_constraints') || scenarios[0]
    if (sample) loadScenario(sample.id)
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
    for (let i = 0; i < guestCount; i++) {
      if (i < problem.guests.length) {
        nextGuests.push({ ...problem.guests[i] })
      } else {
        const nextId = Math.max(100, ...nextGuests.map((g) => g.id)) + 1
        nextGuests.push({
          id: nextId,
          name: `Guest ${i + 1}`,
          family_id: null,
          elderly: false,
          wheelchair: false,
          conflicts: [],
        })
      }
    }
    const validIds = new Set(nextGuests.map((g) => g.id))
    nextGuests.forEach((g) => {
      g.conflicts = (g.conflicts || []).filter((c) => validIds.has(c))
    })

    const nextTables = []
    for (let i = 0; i < tableCount; i++) {
      if (i < problem.tables.length) {
        nextTables.push({ ...problem.tables[i], capacity: tableCapacity })
      } else {
        const nextId = Math.max(0, ...nextTables.map((t) => t.id)) + 1
        nextTables.push({
          id: nextId,
          capacity: tableCapacity,
          near_heater: i === 0,
          accessible: i === 0,
        })
      }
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
    <div className="min-h-screen bg-zinc-50 text-zinc-900">
      {/* Minimal Header */}
      <header className="border-b border-zinc-200 bg-white">
        <div className="mx-auto max-w-6xl px-6 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div>
              <h1 className="text-base font-semibold tracking-tight text-zinc-950">
                Shaadi Seating Solver
              </h1>
              <p className="text-xs text-zinc-500 mt-0.5">
                {phaseTab === 'phase1'
                  ? 'Phase 1 — Constraint Optimisation Testing'
                  : 'Phase 2 — Dynamic Reallocation & Minimum Movement'}
              </p>
            </div>

            <div className="inline-flex rounded-md border border-zinc-200 bg-zinc-50 p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setPhaseTab('phase1')}
                className={`rounded px-3 py-1 font-medium transition ${
                  phaseTab === 'phase1'
                    ? 'bg-white text-zinc-900 shadow-xs border border-zinc-200'
                    : 'text-zinc-500 hover:text-zinc-900'
                }`}
              >
                Phase 1
              </button>
              <button
                type="button"
                onClick={() => setPhaseTab('phase2')}
                className={`rounded px-3 py-1 font-medium transition ${
                  phaseTab === 'phase2'
                    ? 'bg-white text-zinc-900 shadow-xs border border-zinc-200'
                    : 'text-zinc-500 hover:text-zinc-900'
                }`}
              >
                Phase 2
              </button>
            </div>
          </div>

          {phaseTab === 'phase1' && (
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Test scenario"
                value={selectedScenarioId}
                onChange={(e) => loadScenario(e.target.value)}
                className="rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs text-zinc-800 focus:border-indigo-500 focus:outline-none max-w-xs sm:max-w-sm"
              >
                {scenarios.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title}
                  </option>
                ))}
              </select>

              <button
                type="button"
                onClick={handleLoadSample}
                className="rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50 transition"
              >
                Load sample data
              </button>

              <button
                type="button"
                onClick={handleReset}
                className="inline-flex items-center gap-1 rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50 transition"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Reset
              </button>
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-6 space-y-6">
        {phaseTab === 'phase2' ? (
          <Phase2Workspace />
        ) : (
          <>
        {selectedScenario && (
          <div className="rounded-lg border border-zinc-200 bg-white px-5 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div>
              <span className="font-medium text-zinc-900">{selectedScenario.title}</span>
              <span className="mx-2 text-zinc-300">·</span>
              <span className="text-zinc-500">{selectedScenario.expected}</span>
            </div>
            <span className="font-mono text-[11px] text-zinc-400">
              Scenario ID: {selectedScenario.id}
            </span>
          </div>
        )}

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
            <strong>Error:</strong> {error}
          </div>
        )}

        {/* 1. Input Configuration */}
        {problem && (
          <InputEditor
            problem={problem}
            onChangeProblem={handleProblemChange}
            onResizeProblem={handleResizeProblem}
          />
        )}

        {/* 2. Constraint Configuration + 3. Algorithm Execution */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <section className="lg:col-span-7 rounded-lg border border-zinc-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-zinc-900">Constraint Configuration</h2>
            <p className="text-xs text-zinc-500 mt-0.5">
              Fixed Phase 1 constraints and default objective weights shared identically by Greedy and CP-SAT.
            </p>

            <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500 mb-2">
                  Hard Constraints (Compulsory)
                </div>
                <ul className="space-y-1.5 text-zinc-700">
                  <li>1. Every guest assigned exactly once</li>
                  <li>2. Table capacity never exceeded</li>
                  <li>3. Wheelchair users on accessible tables</li>
                  <li>4. Conflicting guests never share a table</li>
                </ul>
              </div>

              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500 mb-2">
                  Soft Constraints (Fixed Weights)
                </div>
                <ul className="space-y-1.5 text-zinc-700">
                  <li className="flex items-center justify-between">
                    <span>Family grouping (per split)</span>
                    <span className="font-mono font-semibold text-zinc-900">
                      +{weights.family_split}
                    </span>
                  </li>
                  <li className="flex items-center justify-between">
                    <span>Elderly without heater</span>
                    <span className="font-mono font-semibold text-zinc-900">
                      +{weights.elderly_no_heater}
                    </span>
                  </li>
                </ul>
              </div>
            </div>
          </section>

          <section className="lg:col-span-5 rounded-lg border border-zinc-200 bg-white p-5 flex flex-col justify-between">
            <div>
              <h2 className="text-sm font-semibold text-zinc-900">Algorithm Execution</h2>
              <p className="text-xs text-zinc-500 mt-0.5">
                Execute the Python backend solvers directly on the current input configuration.
              </p>
            </div>

            <div className="mt-4 flex flex-wrap gap-2.5">
              <button
                type="button"
                disabled={!problem || runningAction !== null}
                onClick={handleRunGreedy}
                className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-md border border-zinc-300 bg-white px-3.5 py-2 text-xs font-medium text-zinc-800 hover:bg-zinc-50 disabled:opacity-50 transition"
              >
                <Play className="h-3.5 w-3.5" />
                {runningAction === 'greedy' ? 'Running...' : 'Run Greedy'}
              </button>

              <button
                type="button"
                disabled={!problem || runningAction !== null}
                onClick={handleRunCpsat}
                className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-md border border-indigo-200 bg-indigo-50 px-3.5 py-2 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50 transition"
              >
                <Play className="h-3.5 w-3.5" />
                {runningAction === 'cpsat' ? 'Running...' : 'Run CP-SAT'}
              </button>

              <button
                type="button"
                disabled={!problem || runningAction !== null}
                onClick={handleCompareBoth}
                className="w-full inline-flex items-center justify-center gap-1.5 rounded-md bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50 transition"
              >
                <Play className="h-3.5 w-3.5" />
                {runningAction === 'compare' ? 'Running Comparison...' : 'Compare Both'}
              </button>
            </div>
          </section>
        </div>

        {/* 4. Seating Visualisation */}
        {problem && (
          <SeatingCanvas
            problem={problem}
            greedy={greedyResult}
            cpsat={cpsatResult}
            activeView={activeView}
            onSelectView={setActiveView}
          />
        )}

        {/* 5. Independent Validation + 6. Algorithm Comparison */}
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
          </>
        )}
      </main>
    </div>
  )
}
