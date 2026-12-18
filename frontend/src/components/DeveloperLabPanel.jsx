import React, { useEffect, useState } from 'react'
import {
  Beaker,
  Play,
  Zap,
  Sparkles,
  Upload,
  AlertTriangle,
  Activity,
  RotateCcw,
} from 'lucide-react'
import {
  runGreedySolver,
  runCpsatSolver,
  runCompareSolvers,
  fetchBenchmarksReport,
} from '../api'
import { summarizeDataset } from '../utils/datasetUtils'
import SeatingCanvas from './SeatingCanvas'
import ComparisonTable from './ComparisonTable'
import ValidationPanel from './ValidationPanel'

export default function DeveloperLabPanel({
  scenarios = [],
  onOpenDatasetModal,
  onSelectGuestExplain,
  customLabProblem = null,
}) {
  const [selectedKey, setSelectedKey] = useState('')
  const [problem, setProblem] = useState(null)
  const [greedy, setGreedy] = useState(null)
  const [cpsat, setCpsat] = useState(null)
  const [activeView, setActiveView] = useState('cpsat')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState(null)
  const [benchmarks, setBenchmarks] = useState(null)
  const [benchError, setBenchError] = useState(null)

  useEffect(() => {
    if (customLabProblem) {
      setSelectedKey('__custom__')
      setProblem(structuredClone(customLabProblem))
      setGreedy(null)
      setCpsat(null)
    }
  }, [customLabProblem])

  useEffect(() => {
    if (!problem && scenarios.length > 0) {
      setSelectedKey(scenarios[0].id)
      setProblem(structuredClone(scenarios[0].problem))
    }
  }, [scenarios, problem])

  useEffect(() => {
    fetchBenchmarksReport()
      .then((res) => setBenchmarks(res))
      .catch((err) => setBenchError(err.message || 'Benchmarks unavailable'))
  }, [])

  const selectedScenario = scenarios.find((s) => s.id === selectedKey) || null
  const summary = problem ? summarizeDataset(problem) : null

  const handleSelectScenario = (id) => {
    const found = scenarios.find((s) => s.id === id)
    if (!found) return
    setSelectedKey(id)
    setProblem(structuredClone(found.problem))
    setGreedy(null)
    setCpsat(null)
    setError(null)
  }

  const handleReset = () => {
    if (selectedScenario) {
      setProblem(structuredClone(selectedScenario.problem))
    } else if (customLabProblem) {
      setProblem(structuredClone(customLabProblem))
    }
    setGreedy(null)
    setCpsat(null)
    setError(null)
  }

  const runMode = async (mode) => {
    if (!problem) return
    setRunning(true)
    setError(null)
    try {
      if (mode === 'greedy') {
        const res = await runGreedySolver(problem)
        setGreedy(res.result)
        setActiveView('greedy')
      } else if (mode === 'cpsat') {
        const res = await runCpsatSolver(problem)
        setCpsat(res.result)
        setActiveView('cpsat')
      } else {
        const res = await runCompareSolvers(problem)
        setGreedy(res.greedy)
        setCpsat(res.cpsat)
        setActiveView('cpsat')
      }
    } catch (err) {
      setError(err.message || 'Failed to run benchmark scenario.')
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="space-y-6">
      <section className="jaipur-card overflow-hidden p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-2 rounded-full border border-[#8e2948]/25 bg-[#fdf2f6] px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-[#7a1837]">
              <Beaker className="h-3.5 w-3.5" />
              Developer Mode · Algorithm Testing Lab
            </div>
            <h2 className="font-display text-lg font-bold text-[#431523]">
              Deterministic Test Scenarios, Infeasibility Checks &amp; Benchmarks
            </h2>
            <p className="max-w-3xl text-xs text-[#6e525b]">
              Preserves the 7 deterministic Phase 1 regression datasets, custom test fixtures,
              independent constraint verification, and measured scalability telemetry separately from
              the main Event Planning workflow.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {onOpenDatasetModal && (
              <button
                type="button"
                onClick={onOpenDatasetModal}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#8e2948]/25 bg-white px-3.5 py-2 text-xs font-semibold text-[#5c1630] shadow-xs hover:bg-[#fff5f8]"
              >
                <Upload className="h-3.5 w-3.5" />
                Load Custom Test Case
              </button>
            )}
            <button
              type="button"
              onClick={handleReset}
              disabled={!problem || running}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Fixture
            </button>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 rounded-xl border border-[#8e2948]/15 bg-[#fffdfb] p-4 lg:grid-cols-12 lg:items-end">
          <div className="lg:col-span-5">
            <label className="mb-1 block text-[11px] font-bold uppercase tracking-wider text-[#7a1837]">
              Deterministic Regression Scenario
            </label>
            <select
              value={selectedKey}
              onChange={(e) => handleSelectScenario(e.target.value)}
              className="w-full rounded-xl border border-[#8e2948]/25 bg-white px-3 py-2 text-xs font-semibold text-[#431523] focus:outline-none"
            >
              {scenarios.map((sc) => (
                <option key={sc.id} value={sc.id}>
                  {sc.title}
                </option>
              ))}
              {customLabProblem && (
                <option value="__custom__">
                  Custom Test Case — {customLabProblem.name || 'Loaded Fixture'}
                </option>
              )}
            </select>
            {selectedScenario?.expected && (
              <p className="mt-1.5 text-[11px] text-[#6e525b]">
                {selectedScenario.expected}
              </p>
            )}
          </div>

          <div className="lg:col-span-3">
            {summary && (
              <div className="flex flex-wrap gap-1.5 text-[11px]">
                <span className="rounded-lg border border-[#8e2948]/15 bg-[#fff6f9] px-2 py-1 font-mono font-semibold text-[#6e1f3a]">
                  {summary.guestCount} guests
                </span>
                <span className="rounded-lg border border-[#8e2948]/15 bg-[#fff6f9] px-2 py-1 font-mono font-semibold text-[#6e1f3a]">
                  {summary.tableCount} tables ({summary.totalCapacity} seats)
                </span>
                <span className="rounded-lg border border-amber-200 bg-amber-50 px-2 py-1 font-mono font-semibold text-amber-800">
                  {summary.wheelchairCount} WC / {summary.conflictPairs} conflicts
                </span>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2 lg:col-span-4">
            <button
              type="button"
              disabled={!problem || running}
              onClick={() => runMode('greedy')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-100 disabled:opacity-50"
            >
              <Zap className="h-3.5 w-3.5" />
              Run Greedy
            </button>
            <button
              type="button"
              disabled={!problem || running}
              onClick={() => runMode('cpsat')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-900 hover:bg-indigo-100 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              Run CP-SAT
            </button>
            <button
              type="button"
              disabled={!problem || running}
              onClick={() => runMode('compare')}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#8e2948] to-[#b5472d] px-3.5 py-2 text-xs font-bold text-white shadow-xs hover:opacity-95 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {running ? 'Running...' : 'Compare Both'}
            </button>
          </div>
        </div>

        {error && (
          <div className="mt-3 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-800">
            {error}
          </div>
        )}

        {cpsat?.status === 'INFEASIBLE' && (
          <div className="mt-3 flex items-start gap-2.5 rounded-xl border border-red-300 bg-red-50 px-4 py-3 text-xs text-red-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
            <div>
              <p className="font-bold">CP-SAT Proved Problem Infeasible</p>
              <p className="mt-0.5 text-red-800">
                {cpsat.infeasibility_reason ||
                  'Hard constraints cannot be satisfied simultaneously under current capacity/accessibility limits.'}
              </p>
            </div>
          </div>
        )}

        {cpsat?.status === 'UNKNOWN' && (
          <div className="mt-3 flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div>
              <p className="font-bold">Solver Timed Out (UNKNOWN)</p>
              <p className="mt-0.5">
                CP-SAT reached its configured time limit without proving feasibility or infeasibility.
              </p>
            </div>
          </div>
        )}
      </section>

      {problem && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
          <div className="xl:col-span-7">
            <SeatingCanvas
              problem={problem}
              greedy={greedy}
              cpsat={cpsat}
              activeView={activeView}
              onSelectView={setActiveView}
              onInspectGuest={(gid) =>
                onSelectGuestExplain &&
                onSelectGuestExplain(gid, {
                  problem,
                  solution: activeView === 'cpsat' ? cpsat : greedy,
                  solverName: activeView === 'cpsat' ? 'CP-SAT' : 'Greedy',
                })
              }
            />
          </div>
          <div className="space-y-6 xl:col-span-5">
            <ValidationPanel greedy={greedy} cpsat={cpsat} activeView={activeView} />
            <ComparisonTable greedy={greedy} cpsat={cpsat} />
          </div>
        </div>
      )}

      {/* Measured Scalability Benchmarks */}
      <section className="jaipur-card overflow-hidden p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-[#8e2948]" />
            <div>
              <h3 className="font-display text-base font-bold text-[#431523]">
                Measured Scalability Benchmarks (From Repo Telemetry)
              </h3>
              <p className="text-xs text-[#6e525b]">
                Real recorded solver timings &amp; constraint growth loaded directly from{' '}
                <code>benchmarks/phase2_results.json</code> and <code>benchmarks/phase4a_results.json</code>.
              </p>
            </div>
          </div>
        </div>

        {benchError && (
          <p className="text-xs text-red-700">{benchError}</p>
        )}

        {benchmarks?.phase2?.initial_allocation && (
          <div className="mb-6 overflow-x-auto rounded-xl border border-[#8e2948]/15 bg-white">
            <div className="border-b border-[#f0dce3] bg-[#fdf5f8] px-4 py-2 text-[11px] font-bold uppercase tracking-wider text-[#7a1837]">
              Scale Sweep: Initial Allocation (10 &rarr; 400 Guests, Time Limit{' '}
              {benchmarks.phase2.config?.time_limit_seconds ?? 4}s)
            </div>
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-[11px] uppercase text-slate-600">
                <tr>
                  <th className="px-3 py-2 text-left">Scale</th>
                  <th className="px-3 py-2 text-right">Greedy Time (ms)</th>
                  <th className="px-3 py-2 text-right">Greedy Penalty</th>
                  <th className="px-3 py-2 text-left">CP-SAT Status</th>
                  <th className="px-3 py-2 text-right">CP-SAT Time (ms)</th>
                  <th className="px-3 py-2 text-right">CP-SAT Penalty</th>
                  <th className="px-3 py-2 text-right">Opt. Gap</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {benchmarks.phase2.initial_allocation.map((row) => (
                  <tr key={row.guests} className="hover:bg-slate-50/70">
                    <td className="px-3 py-2 font-mono font-semibold text-slate-900">
                      {row.guests} guests / {row.tables} tables
                    </td>
                    <td className="px-3 py-2 text-right font-mono">{row.greedy?.median_ms ?? '—'}</td>
                    <td className="px-3 py-2 text-right font-mono">{row.greedy?.penalty ?? '—'}</td>
                    <td className="px-3 py-2">
                      <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] font-bold text-indigo-800">
                        {row.cpsat?.status || '—'}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right font-mono">{row.cpsat?.median_ms ?? '—'}</td>
                    <td className="px-3 py-2 text-right font-mono font-semibold text-emerald-700">
                      {row.cpsat?.penalty ?? '—'}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {row.cpsat?.optimality_gap !== undefined ? row.cpsat.optimality_gap : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {benchmarks?.phase4a?.static_scales && (
          <div className="overflow-x-auto rounded-xl border border-[#8e2948]/15 bg-white">
            <div className="border-b border-[#f0dce3] bg-[#fdf5f8] px-4 py-2 text-[11px] font-bold uppercase tracking-wider text-[#7a1837]">
              Sparse Social Graph Scaling (Adjacency Variables vs Dense Pairs)
            </div>
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-[11px] uppercase text-slate-600">
                <tr>
                  <th className="px-3 py-2 text-left">Guests</th>
                  <th className="px-3 py-2 text-right">Sparse Edges</th>
                  <th className="px-3 py-2 text-right">Dense Pairs</th>
                  <th className="px-3 py-2 text-right">CP-SAT Vars</th>
                  <th className="px-3 py-2 text-right">CP-SAT Constraints</th>
                  <th className="px-3 py-2 text-right">Rel. Score</th>
                  <th className="px-3 py-2 text-right">Time (ms)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {benchmarks.phase4a.static_scales.map((row) => (
                  <tr key={row.guests} className="hover:bg-slate-50/70">
                    <td className="px-3 py-2 font-mono font-semibold text-slate-900">
                      {row.guests} guests ({row.tables} tables)
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-emerald-700">
                      {row.sparse_relationship_edges}
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-slate-500">
                      {row.max_dense_pairs}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {row.relationship_cpsat?.num_variables ?? '—'}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {row.relationship_cpsat?.num_constraints ?? '—'}
                    </td>
                    <td className="px-3 py-2 text-right font-mono font-semibold text-indigo-700">
                      {row.relationship_cpsat?.relationship_score ?? '—'}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {row.relationship_cpsat?.solve_time_ms ?? '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
