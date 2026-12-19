import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  ArrowRightLeft,
  CheckCircle2,
  Flame,
  GitCompare,
  HelpCircle,
  Info,
  Lock,
  Play,
  ShieldCheck,
  Users,
  X,
  XCircle,
} from 'lucide-react'
import { fetchAlternativeExplanation, fetchGuestExplanation } from '../api'

const CLASSIFICATION_STYLES = {
  ALREADY_ASSIGNED: {
    badge: 'bg-slate-100 text-slate-800 border-slate-300',
    label: 'Already Seated Here',
  },
  INVALID_HARD_CONSTRAINT: {
    badge: 'bg-red-100 text-red-900 border-red-300',
    label: 'Blocked by Hard Constraint',
  },
  INFEASIBLE_EVEN_WITH_REOPTIMISATION: {
    badge: 'bg-red-100 text-red-900 border-red-300',
    label: 'Globally Infeasible (Proven by CP-SAT)',
  },
  UNRESOLVED_TIMEOUT: {
    badge: 'bg-amber-100 text-amber-900 border-amber-300',
    label: 'Unresolved Within Time Limit',
  },
  POSSIBLE_WITHOUT_MOVING_OTHERS: {
    badge: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    label: 'Possible Without Moving Other Guests',
  },
  EQUALLY_GOOD_ALTERNATIVE: {
    badge: 'bg-blue-100 text-blue-900 border-blue-300',
    label: 'Equally Good Alternative Optimum',
  },
  FEASIBLE_WORSE_OBJECTIVE: {
    badge: 'bg-amber-100 text-amber-950 border-amber-300',
    label: 'Feasible · Higher Penalty Trade-off',
  },
  FEASIBLE_BETTER_INCUMBENT: {
    badge: 'bg-indigo-100 text-indigo-900 border-indigo-300',
    label: 'Feasible · Lower Penalty Than Baseline',
  },
}

export default function GuestExplainDrawer({
  isOpen,
  onClose,
  problem,
  assignments,
  guestId,
  solverName = 'CP-SAT',
  solverStatus = 'OPTIMAL',
  mode = 'weighted',
  heaterAssignments = [],
  onSelectGuest,
}) {
  const [activeTab, setActiveTab] = useState('why_seat') // why_seat | why_moved | counterfactual
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [explanation, setExplanation] = useState(null)

  const [targetTableId, setTargetTableId] = useState('')
  const [cfLoading, setCfLoading] = useState(false)
  const [cfError, setCfError] = useState(null)
  const [cfResult, setCfResult] = useState(null)

  useEffect(() => {
    if (!isOpen || !problem || guestId == null) return
    let cancelled = false

    async function load() {
      setLoading(true)
      setError(null)
      setCfResult(null)
      setCfError(null)
      try {
        const res = await fetchGuestExplanation({
          problem,
          assignments,
          guestId,
          solverName,
          solverStatus,
          includeRelocation: true,
          mode,
          heaterAssignments,
        })
        if (cancelled) return
        setExplanation(res)
        const assignedTid = res.seat_explanation?.assigned_table_id
        const altTables = (problem.tables || []).filter((t) => t.id !== assignedTid)
        if (altTables.length > 0) {
          setTargetTableId(String(altTables[0].id))
        }
        setActiveTab(res.seat_explanation?.relocated ? 'why_moved' : 'why_seat')
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [isOpen, problem, assignments, guestId, solverName, solverStatus, mode])

  if (!isOpen || !problem || guestId == null) return null

  const seatExp = explanation?.seat_explanation
  const relocExp = explanation?.relocation_explanation
  const profile = seatExp?.guest_profile

  const handleRunCounterfactual = async (explicitTableId = null) => {
    const tid = Number(explicitTableId ?? targetTableId)
    if (!tid) return
    setCfLoading(true)
    setCfError(null)
    try {
      const res = await fetchAlternativeExplanation({
        problem,
        assignments,
        guestId,
        targetTableId: tid,
        mode,
        timeLimitSeconds: 3.5,
        baselineSolverStatus: solverStatus,
      })
      setCfResult(res)
    } catch (err) {
      setCfError(err.message)
    } finally {
      setCfLoading(false)
    }
  }

  const cfStyle = cfResult
    ? CLASSIFICATION_STYLES[cfResult.classification] || {
        badge: 'bg-slate-100 text-slate-800 border-slate-300',
        label: cfResult.classification,
      }
    : null

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/35 backdrop-blur-xs">
      <div className="w-full max-w-xl bg-[#fffaf5] h-full shadow-2xl border-l border-[#dfbda7] flex flex-col overflow-hidden">
        {/* Drawer Header */}
        <div className="jaipur-card-header px-5 py-4 border-b border-[#e5cab7] flex items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded-full bg-[#9f1d45] px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-white">
                <HelpCircle className="h-3 w-3" /> WHY Engine
              </span>
              <span className="font-mono text-xs text-[#7c5647]">
                {solverName} ({solverStatus})
              </span>
            </div>
            <h3 className="font-royal text-2xl font-bold text-[#7a1837] mt-1">
              {seatExp ? `#${seatExp.guest_id} · ${seatExp.guest_name}` : `Inspecting Guest #${guestId}`}
            </h3>
            {profile && (
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                {seatExp.assigned_table_id && (
                  <span className="rounded-md bg-[#3b1521] text-white px-2 py-0.5 font-mono font-bold">
                    Table {seatExp.assigned_table_id}
                  </span>
                )}
                {profile.previous_table != null && (
                  <span className="rounded-md bg-amber-100 border border-amber-300 text-amber-950 px-2 py-0.5 font-mono">
                    Prev: T{profile.previous_table}
                  </span>
                )}
                {profile.family_id && (
                  <span className="rounded-md bg-[#eef0fb] border border-[#c7cdf0] text-[#1f2a68] px-2 py-0.5 font-mono font-semibold">
                    Family {profile.family_id}
                  </span>
                )}
                {profile.wheelchair && (
                  <span className="rounded-md bg-slate-900 text-white px-2 py-0.5 font-semibold">
                    Wheelchair ({profile.space_required}u)
                  </span>
                )}
                {profile.grandparent && (
                  <span className="rounded-md bg-rose-100 border border-rose-300 text-rose-900 px-2 py-0.5 font-semibold">
                    Grandparent
                  </span>
                )}
                {profile.elderly && !profile.grandparent && (
                  <span className="rounded-md bg-amber-50 border border-amber-200 text-amber-900 px-2 py-0.5">
                    Elderly
                  </span>
                )}
                {profile.locked && (
                  <span className="inline-flex items-center gap-1 rounded-md bg-emerald-100 border border-emerald-300 text-emerald-900 px-2 py-0.5 font-semibold">
                    <Lock className="h-3 w-3" /> Locked
                  </span>
                )}
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close explanation drawer"
            className="rounded-xl border border-[#dfbda7] bg-white p-1.5 text-[#5a2232] hover:bg-[#fcecf1] transition cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Navigation Tabs */}
        <div className="px-5 py-2.5 bg-[#f9ece1] border-b border-[#e5cab7] flex items-center gap-2 text-xs">
          <button
            type="button"
            onClick={() => setActiveTab('why_seat')}
            className={`rounded-lg px-3 py-1.5 font-semibold transition cursor-pointer ${
              activeTab === 'why_seat'
                ? 'bg-[#9f1d45] text-white shadow-xs'
                : 'bg-white/80 text-[#5e382b] hover:bg-white'
            }`}
          >
            Why this seat?
          </button>
          {seatExp?.relocated && (
            <button
              type="button"
              onClick={() => setActiveTab('why_moved')}
              className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-semibold transition cursor-pointer ${
                activeTab === 'why_moved'
                  ? 'bg-amber-700 text-white shadow-xs'
                  : 'bg-amber-100 text-amber-950 hover:bg-amber-200'
              }`}
            >
              <ArrowRightLeft className="h-3.5 w-3.5" /> Why was I moved?
            </button>
          )}
          <button
            type="button"
            onClick={() => setActiveTab('counterfactual')}
            className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-semibold transition cursor-pointer ${
              activeTab === 'counterfactual'
                ? 'bg-[#1f2a68] text-white shadow-xs'
                : 'bg-white/80 text-[#1f2a68] hover:bg-white'
            }`}
          >
            <GitCompare className="h-3.5 w-3.5" /> Why not another table?
          </button>
        </div>

        {/* Drawer Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4 text-xs">
          {loading && (
            <div className="py-12 text-center text-[#7c5647] font-medium">
              Verifying seating constraints and social graph relationships...
            </div>
          )}

          {error && (
            <div className="rounded-xl border border-red-300 bg-red-50 p-3.5 text-red-800">
              {error}
            </div>
          )}

          {/* TAB 1: WHY THIS SEAT? */}
          {!loading && seatExp && activeTab === 'why_seat' && (
            <>
              {/* Human-Friendly Reasons */}
              <div className="rounded-2xl border border-[#e6cbb8] bg-white p-4 space-y-2.5 shadow-2xs">
                <div className="text-[11px] font-bold uppercase tracking-wider text-[#9f1d45]">
                  Reasons Supported by Current Arrangement
                </div>
                <ul className="space-y-2 text-[#2c1810]">
                  {(seatExp.supported_reasons || []).map((reason, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                      <span>{reason}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {/* Hard Constraints Checklist */}
              <div className="rounded-2xl border border-[#e6cbb8] bg-white p-4 space-y-2.5">
                <div className="text-[11px] font-bold uppercase tracking-wider text-[#1f2a68] flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5" /> Hard Constraints Verified
                </div>
                <div className="divide-y divide-slate-100">
                  {(seatExp.hard_constraints_satisfied || []).map((hc) => (
                    <div key={hc.code} className="py-2 flex items-start justify-between gap-2">
                      <div>
                        <div className="font-semibold text-slate-900">{hc.label || hc.code}</div>
                        <div className="text-[11px] text-slate-600">{hc.detail}</div>
                      </div>
                      <span
                        className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold ${
                          hc.satisfied
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                            : 'bg-red-50 text-red-700 border border-red-200'
                        }`}
                      >
                        {hc.satisfied ? 'PASS' : 'FAIL'}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Family & Social Relationships Breakdown */}
              {seatExp.relationships && (
                <div className="rounded-2xl border border-[#e6cbb8] bg-white p-4 space-y-3">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-[#7a1837] flex items-center gap-1.5">
                    <Users className="h-3.5 w-3.5" /> Family &amp; Social Graph Connections
                  </div>

                  {seatExp.family_grouping?.family_id && (
                    <div className="rounded-xl bg-[#f8f9fe] border border-[#dce0f7] p-3 space-y-1.5">
                      <div className="font-semibold text-[#1f2a68]">
                        Family {seatExp.family_grouping.family_id}:{' '}
                        {seatExp.family_grouping.at_same_table.length} at this table ·{' '}
                        {seatExp.family_grouping.at_other_tables.length} elsewhere
                      </div>
                      {seatExp.family_grouping.at_same_table.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {seatExp.family_grouping.at_same_table.map((m) => (
                            <button
                              key={m.guest_id}
                              type="button"
                              onClick={() => onSelectGuest && onSelectGuest(m.guest_id)}
                              className="rounded-md bg-white border border-indigo-200 px-2 py-0.5 text-[11px] font-medium text-indigo-900 hover:bg-indigo-50 cursor-pointer"
                            >
                              #{m.guest_id} {m.name}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {seatExp.relationships.positive_accommodated.length > 0 && (
                    <div>
                      <div className="text-[11px] font-semibold text-emerald-800 mb-1">
                        Positive Relationships Seated Together ({seatExp.relationships.positive_accommodated.length})
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {seatExp.relationships.positive_accommodated.map((p) => (
                          <span
                            key={p.guest_id}
                            className="rounded-lg bg-emerald-50 border border-emerald-200 px-2.5 py-1 text-[11px] text-emerald-900"
                          >
                            #{p.guest_id} {p.name} · <strong>{p.label}</strong>
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {seatExp.relationships.positive_missed.length > 0 && (
                    <div>
                      <div className="text-[11px] font-semibold text-amber-800 mb-1">
                        Positive Ties at Other Tables ({seatExp.relationships.positive_missed.length})
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {seatExp.relationships.positive_missed.map((p) => (
                          <span
                            key={p.guest_id}
                            className="rounded-lg bg-amber-50 border border-amber-200 px-2.5 py-1 text-[11px] text-amber-900"
                          >
                            #{p.guest_id} {p.name} (T{p.table_id}) · {p.label}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {seatExp.relationships.negative_avoided.length > 0 && (
                    <div>
                      <div className="text-[11px] font-semibold text-slate-700 mb-1">
                        Negative Preferences Avoided ({seatExp.relationships.negative_avoided.length})
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {seatExp.relationships.negative_avoided.map((n) => (
                          <span
                            key={n.guest_id}
                            className="rounded-lg bg-slate-100 border border-slate-200 px-2.5 py-1 text-[11px] text-slate-800"
                          >
                            #{n.guest_id} {n.name} (T{n.table_id}) · {n.label}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {seatExp.relationships.strict_conflicts_separated.length > 0 && (
                    <div>
                      <div className="text-[11px] font-semibold text-red-800 mb-1">
                        Strict Conflicts Separated ({seatExp.relationships.strict_conflicts_separated.length})
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {seatExp.relationships.strict_conflicts_separated.map((c) => (
                          <span
                            key={c.guest_id}
                            className="rounded-lg bg-red-50 border border-red-200 px-2.5 py-1 text-[11px] text-red-900"
                          >
                            #{c.guest_id} {c.name} (seated at T{c.assigned_table_id})
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Objective Contribution & Epistemic Honesty Note */}
              {seatExp.objective_contribution && (
                <div className="rounded-2xl border border-[#e6cbb8] bg-white p-4 space-y-2">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-[#8a5a48]">
                    Objective Contribution
                  </div>
                  <div className="grid grid-cols-3 gap-2 font-mono text-[11px]">
                    <div className="rounded-lg bg-slate-50 p-2">
                      <div className="text-slate-500">Comfort Pen.</div>
                      <div className="text-sm font-bold text-slate-900">
                        +{seatExp.objective_contribution.elderly_no_heater_penalty + seatExp.objective_contribution.warm_preference_penalty}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-2">
                      <div className="text-slate-500">Move Pen.</div>
                      <div className="text-sm font-bold text-slate-900">
                        +{seatExp.objective_contribution.movement_penalty}
                      </div>
                    </div>
                    <div className="rounded-lg bg-emerald-50/70 p-2">
                      <div className="text-emerald-800">Social Reward</div>
                      <div className="text-sm font-bold text-emerald-800">
                        +{seatExp.objective_contribution.pairwise_relationship_reward}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 flex items-start gap-2 text-[11px] text-slate-600">
                <Info className="h-4 w-4 text-slate-400 shrink-0 mt-0.5" />
                <span>{seatExp.epistemic_note}</span>
              </div>
            </>
          )}

          {/* TAB 2: WHY WAS THIS GUEST MOVED? */}
          {!loading && activeTab === 'why_moved' && (
            <div className="space-y-4">
              {relocExp ? (
                <>
                  <div className="rounded-2xl border border-amber-300 bg-amber-50/80 p-4 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-amber-900">
                        Relocation Diagnosis · Table {relocExp.previous_table_id} → Table{' '}
                        {relocExp.current_table_id}
                      </span>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-bold ${
                          relocExp.proven_mandatory
                            ? 'bg-red-100 text-red-900 border-red-300'
                            : 'bg-indigo-100 text-indigo-900 border-indigo-300'
                        }`}
                      >
                        {relocExp.move_necessity}
                      </span>
                    </div>
                    <p className="text-slate-900 font-medium">{relocExp.summary}</p>
                  </div>

                  <div className="rounded-2xl border border-[#e6cbb8] bg-white p-4 space-y-2">
                    <div className="text-[11px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Observed Triggers at Previous Table {relocExp.previous_table_id}
                    </div>
                    <ul className="space-y-1.5 list-disc pl-4 text-slate-800">
                      {(relocExp.triggers || []).map((t, i) => (
                        <li key={i}>{t}</li>
                      ))}
                    </ul>
                  </div>

                  {relocExp.stay_at_previous_table_counterfactual?.deltas && (
                    <div className="rounded-2xl border border-[#e6cbb8] bg-white p-4 space-y-2">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-[#1f2a68]">
                        Counterfactual Proof: What if {relocExp.guest_name} stayed at Table{' '}
                        {relocExp.previous_table_id}?
                      </div>
                      <p className="text-slate-700">
                        {relocExp.stay_at_previous_table_counterfactual.summary}
                      </p>
                    </div>
                  )}
                </>
              ) : (
                <div className="rounded-xl border border-slate-200 bg-white p-4 text-slate-600">
                  This guest was not relocated from a previous table assignment.
                </div>
              )}
            </div>
          )}

          {/* TAB 3: WHY NOT ANOTHER TABLE? (COUNTERFACTUAL ENGINE) */}
          {!loading && seatExp && activeTab === 'counterfactual' && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-[#e6cbb8] bg-white p-4 space-y-3">
                <div>
                  <div className="text-[11px] font-bold uppercase tracking-wider text-[#1f2a68]">
                    Counterfactual Seat Simulator
                  </div>
                  <p className="text-[11px] text-slate-600 mt-0.5">
                    Creates an isolated deep copy of the seating problem, pins{' '}
                    <strong>{seatExp.guest_name}</strong> to your chosen table, and re-solves with CP-SAT without altering the committed plan.
                  </p>
                </div>

                <div className="flex items-end gap-2">
                  <div className="flex-1">
                    <label className="block text-[11px] font-medium text-slate-600 mb-1">
                      Alternative Table
                    </label>
                    <select
                      value={targetTableId}
                      onChange={(e) => setTargetTableId(e.target.value)}
                      className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 font-mono text-xs"
                    >
                      {(problem.tables || []).map((t) => (
                        <option key={t.id} value={t.id}>
                          Table {t.id} (cap {t.capacity}
                          {t.accessible ? ', Accessible' : ''}
                          {t.near_heater ? ', Heater' : ''}
                          {!t.available ? ', OFFLINE' : ''})
                          {t.id === seatExp.assigned_table_id ? ' [CURRENT]' : ''}
                        </option>
                      ))}
                    </select>
                  </div>

                  <button
                    type="button"
                    disabled={cfLoading || !targetTableId}
                    onClick={() => handleRunCounterfactual()}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#1f2a68] to-[#3b4cca] px-4 py-2 text-xs font-semibold text-white shadow-xs hover:brightness-105 disabled:opacity-50 transition cursor-pointer"
                  >
                    <Play className="h-3.5 w-3.5" />
                    {cfLoading ? 'Simulating...' : 'Simulate Table'}
                  </button>
                </div>
              </div>

              {cfError && (
                <div className="rounded-xl border border-red-300 bg-red-50 p-3 text-red-800">
                  {cfError}
                </div>
              )}

              {cfResult && (
                <div className="rounded-2xl border border-[#dfbda7] bg-white p-4 space-y-3.5 shadow-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${cfStyle.badge}`}
                    >
                      {cfStyle.label}
                    </span>
                    {cfResult.solve_time_ms != null && (
                      <span className="font-mono text-[10px] text-slate-500">
                        CP-SAT ({cfResult.counterfactual_solver_status}) · {cfResult.solve_time_ms} ms
                      </span>
                    )}
                  </div>

                  <p className="text-slate-900 font-medium leading-relaxed">{cfResult.summary}</p>

                  {cfResult.hard_blockers?.length > 0 && (
                    <div className="rounded-xl border border-red-200 bg-red-50/70 p-3 space-y-1">
                      <div className="font-bold text-red-900 flex items-center gap-1">
                        <XCircle className="h-3.5 w-3.5" /> Hard Constraint Blockers
                      </div>
                      <ul className="list-disc pl-4 text-red-800 space-y-1">
                        {cfResult.hard_blockers.map((b, i) => (
                          <li key={i}>{b}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {cfResult.local_observations?.length > 0 && !cfResult.hard_blockers?.length && (
                    <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 space-y-1 text-amber-950">
                      <div className="font-semibold flex items-center gap-1">
                        <Flame className="h-3.5 w-3.5" /> Local Table Observations
                      </div>
                      <ul className="list-disc pl-4 space-y-1">
                        {cfResult.local_observations.map((obs, i) => (
                          <li key={i}>{obs}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {cfResult.deltas && (
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 font-mono text-[11px]">
                      <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                        <div className="text-slate-500">Total Penalty Δ</div>
                        <div
                          className={`text-sm font-bold ${
                            cfResult.deltas.delta_total_penalty > 0
                              ? 'text-red-700'
                              : cfResult.deltas.delta_total_penalty < 0
                                ? 'text-emerald-700'
                                : 'text-slate-900'
                          }`}
                        >
                          {cfResult.deltas.delta_total_penalty >= 0
                            ? `+${cfResult.deltas.delta_total_penalty}`
                            : cfResult.deltas.delta_total_penalty}
                        </div>
                        <div className="text-[10px] text-slate-500">
                          {cfResult.deltas.baseline_total_penalty} →{' '}
                          {cfResult.deltas.counterfactual_total_penalty}
                        </div>
                      </div>

                      <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                        <div className="text-slate-500">Other Guests Moved</div>
                        <div className="text-sm font-bold text-slate-900">
                          {cfResult.deltas.other_guests_displaced_from_current}
                        </div>
                      </div>

                      <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                        <div className="text-slate-500">Family Splits Δ</div>
                        <div className="text-sm font-bold text-slate-900">
                          {cfResult.deltas.delta_family_splits >= 0
                            ? `+${cfResult.deltas.delta_family_splits}`
                            : cfResult.deltas.delta_family_splits}
                        </div>
                      </div>

                      <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                        <div className="text-slate-500">Social Score Δ</div>
                        <div
                          className={`text-sm font-bold ${
                            cfResult.deltas.delta_relationship_score > 0
                              ? 'text-emerald-700'
                              : cfResult.deltas.delta_relationship_score < 0
                                ? 'text-red-700'
                                : 'text-slate-900'
                          }`}
                        >
                          {cfResult.deltas.delta_relationship_score >= 0
                            ? `+${cfResult.deltas.delta_relationship_score}`
                            : cfResult.deltas.delta_relationship_score}
                        </div>
                      </div>

                      <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                        <div className="text-slate-500">Cold Elderly Δ</div>
                        <div className="text-sm font-bold text-slate-900">
                          {cfResult.deltas.delta_elderly_without_heater >= 0
                            ? `+${cfResult.deltas.delta_elderly_without_heater}`
                            : cfResult.deltas.delta_elderly_without_heater}
                        </div>
                      </div>

                      <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                        <div className="text-slate-500">Direct Move?</div>
                        <div className="text-sm font-bold text-slate-900">
                          {cfResult.can_move_without_relocating_others ? 'Yes (0 swaps)' : 'Needs swaps'}
                        </div>
                      </div>
                    </div>
                  )}

                  {cfResult.displaced_guests?.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="text-[11px] font-bold text-slate-700">
                        Guests Who Would Need to Move ({cfResult.displaced_guests.length})
                      </div>
                      <div className="max-h-36 overflow-y-auto divide-y divide-slate-100 border border-slate-200 rounded-xl px-3">
                        {cfResult.displaced_guests.map((dg) => (
                          <div key={dg.guest_id} className="py-1.5 flex items-center justify-between">
                            <span>
                              <span className="font-mono text-slate-500">#{dg.guest_id}</span>{' '}
                              <strong>{dg.name}</strong>
                              {dg.family_id ? ` (${dg.family_id})` : ''}
                            </span>
                            <span className="font-mono text-[11px] font-semibold text-[#9f1d45]">
                              T{dg.from_table} → T{dg.to_table}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {cfResult.comparison_caveat && (
                    <div className="rounded-xl border border-amber-200 bg-amber-50 p-2.5 flex items-start gap-2 text-[11px] text-amber-900">
                      <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                      <span>{cfResult.comparison_caveat}</span>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
