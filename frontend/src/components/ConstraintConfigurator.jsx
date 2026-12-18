import React, { useState } from 'react'
import { Sliders, ShieldCheck, Lock, Sparkles, ChevronDown, ChevronUp } from 'lucide-react'

const HARD_CORE_ITEMS = [
  { id: 'unique_allocation', label: 'Every active guest assigned exactly once' },
  { id: 'table_capacity', label: 'Allocatable table capacity respected' },
  { id: 'wheelchair_accessibility', label: 'Wheelchair accessibility & bay limits' },
  { id: 'mandatory_separation', label: 'Conflicting guests strictly separated' },
  { id: 'locked_assignments', label: 'Locked guests fixed to previous table' },
  { id: 'table_availability', label: 'Unavailable tables blocked from allocation' },
]

const CONFIGURABLE_HARD_ITEMS = [
  {
    id: 'mandatory_grouping',
    label: 'Mandatory sit-together (must_sit_with)',
    hint: 'Requires companions, minors, or interpreters to share one table',
  },
  {
    id: 'reserved_seats',
    label: 'Hold reserved_seats buffer out of capacity',
    hint: 'Subtracts host/VIP buffer seats before allocating guests',
  },
  {
    id: 'grandparent_comfort',
    label: 'Grandparents warm & draught-free',
    hint: 'Enforces near_heater and draught_free tables for grandparents',
  },
]

const SOFT_WEIGHT_FIELDS = [
  {
    ruleId: 'family_grouping',
    weightKey: 'family_split',
    label: 'Family grouping (per split)',
    defaultVal: 100,
    badgeClass: 'bg-[#f4eef8] text-[#6d28d9] border-[#e2d4f0]',
  },
  {
    ruleId: 'social_groups_grouping',
    weightKey: 'social_group_split',
    label: 'Overlapping social groups',
    defaultVal: 60,
    badgeClass: 'bg-[#ecfdf5] text-[#047857] border-[#bbf7d0]',
  },
  {
    ruleId: 'comfort_preferences',
    weightKey: 'elderly_no_heater',
    label: 'Elderly without heater',
    defaultVal: 50,
    badgeClass: 'bg-[#fef7e6] text-[#a16207] border-[#f4dfaa]',
  },
  {
    ruleId: 'comfort_preferences',
    weightKey: 'comfort_facility',
    label: 'Comfort preference (fan/shade/quiet)',
    defaultVal: 35,
    badgeClass: 'bg-[#fdf2f4] text-[#9b2c3b] border-[#f0ccd2]',
  },
  {
    ruleId: 'vip_stage_proximity',
    weightKey: 'vip_distance',
    label: 'VIP focal / stage distance',
    defaultVal: 10,
    badgeClass: 'bg-[#eff6ff] text-[#1d4ed8] border-[#bfdbfe]',
  },
  {
    ruleId: 'minimum_movement',
    weightKey: 'guest_movement',
    label: 'Existing guest movement',
    defaultVal: 200,
    badgeClass: 'bg-[#fffbeb] text-[#b45309] border-[#fde68a]',
  },
]

const OPTIMISATION_MODES = [
  { value: 'weighted', label: 'Balanced Weighted' },
  { value: 'lexicographic', label: 'Min-Disruption Lexicographic' },
]

export default function ConstraintConfigurator({
  problem,
  summary,
  schema,
  onChangeConstraints,
  onChangeWeights,
  onChangeMode,
}) {
  const [expanded, setExpanded] = useState(false)

  const constraints = problem?.constraints || {}
  const weights = problem?.weights || {}
  const mode = problem?.event_config?.optimisation_mode || 'weighted'

  const toggleRule = (ruleId) => {
    if (!onChangeConstraints) return
    const current = constraints[ruleId] !== undefined ? Boolean(constraints[ruleId]) : true
    onChangeConstraints({ ...constraints, [ruleId]: !current })
  }

  const updateWeight = (weightKey, val) => {
    if (!onChangeWeights) return
    const num = Math.max(0, Number(val) || 0)
    onChangeWeights({ ...weights, [weightKey]: num })
  }

  return (
    <section className="jaipur-card overflow-hidden p-4 sm:p-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-stretch">
        <div className="hidden shrink-0 lg:block lg:w-36 xl:w-40">
          <div className="h-full overflow-hidden rounded-xl border border-[#8e2948]/25 bg-[#122645] shadow-md">
            <img
              src="/jaipur/11-tabla-lotus.jpg"
              alt="Shahi Rules — Constraint Configuration"
              className="h-full max-h-[250px] w-full object-cover object-center"
            />
          </div>
        </div>

        <div className="min-w-0 flex-1 space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-display text-base font-bold tracking-tight text-[#431523]">
                  Constraint Rules &amp; Objective Engine
                </h2>
                <span className="inline-flex items-center gap-1 rounded-full border border-[#c8922d]/30 bg-[#fbf4e4] px-2.5 py-0.5 text-[11px] font-semibold text-[#6e1f3a]">
                  Shared by Greedy &amp; CP-SAT
                </span>
              </div>
              <p className="mt-0.5 text-xs text-[#6e525b]">
                Typed mandatory hard rules (never silently relaxed) and configurable preference weights.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="rounded-full border border-[#d64e7a]/25 bg-[#fff8fa] px-3 py-1 font-mono text-[11px] font-semibold text-[#6e1f3a]">
                {summary.guestCount} guests &middot; {summary.availableTables} tables &middot; {summary.allocatableSeats} open seats
              </div>

              <div className="flex items-center gap-1.5 rounded-full border border-[#8e2948]/20 bg-[#fffaf6] px-2.5 py-1">
                <Sliders className="h-3.5 w-3.5 text-[#8e2948]" />
                <label className="text-[11px] font-semibold text-[#5b3b44]">Mode:</label>
                <select
                  value={mode}
                  onChange={(e) => onChangeMode && onChangeMode(e.target.value)}
                  className="bg-transparent text-[11px] font-bold text-[#431523] focus:outline-none"
                >
                  {OPTIMISATION_MODES.map((m) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {/* Hard Constraints */}
            <div className="rounded-xl border border-[#8e2948]/15 bg-[#fffdfb] px-3.5 py-3">
              <div className="mb-2 flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#8e2948]">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Hard Constraints (Compulsory)
                </span>
                <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-[#7d5f68]">
                  <Lock className="h-3 w-3" />
                  Strictly validated
                </span>
              </div>

              <ul className="grid grid-cols-1 gap-1.5 text-xs text-[#3b1c26] sm:grid-cols-2">
                {HARD_CORE_ITEMS.map((item) => (
                  <li key={item.id} className="flex items-start gap-1.5">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#b91c47]" />
                    <span>{item.label}</span>
                  </li>
                ))}
              </ul>

              <div className="mt-2.5 flex flex-wrap gap-2 border-t border-[#f1dce3] pt-2.5">
                {CONFIGURABLE_HARD_ITEMS.map((item) => {
                  const enabled =
                    constraints[item.id] !== undefined ? Boolean(constraints[item.id]) : true
                  return (
                    <label
                      key={item.id}
                      title={item.hint}
                      className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                        enabled
                          ? 'border-[#8e2948]/30 bg-[#fdf2f6] text-[#5c1630]'
                          : 'border-slate-200 bg-slate-50 text-slate-500'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={enabled}
                        onChange={() => toggleRule(item.id)}
                        className="h-3.5 w-3.5 accent-[#8e2948]"
                      />
                      <span>{item.label}</span>
                    </label>
                  )
                })}
              </div>
            </div>

            {/* Soft Preferences & Configurable Weights */}
            <div className="rounded-xl border border-[#8e2948]/15 bg-[#fffdfb] px-3.5 py-3">
              <div className="mb-2 flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#1e3a5f]">
                  <Sparkles className="h-3.5 w-3.5" />
                  Soft Preferences &amp; Weights
                </span>
                <button
                  type="button"
                  onClick={() => setExpanded((prev) => !prev)}
                  className="inline-flex items-center gap-1 rounded-md border border-[#8e2948]/20 bg-white px-2 py-0.5 text-[11px] font-semibold text-[#6e1f3a] hover:bg-[#fff5f8]"
                >
                  {expanded ? (
                    <>
                      <span>Compact</span>
                      <ChevronUp className="h-3 w-3" />
                    </>
                  ) : (
                    <>
                      <span>Tune Weights</span>
                      <ChevronDown className="h-3 w-3" />
                    </>
                  )}
                </button>
              </div>

              <div className="grid grid-cols-1 gap-1.5 text-xs text-[#3b1c26] sm:grid-cols-2">
                {SOFT_WEIGHT_FIELDS.map((field) => {
                  const enabled =
                    constraints[field.ruleId] !== undefined ? Boolean(constraints[field.ruleId]) : true
                  const currentWeight =
                    weights[field.weightKey] !== undefined
                      ? weights[field.weightKey]
                      : field.defaultVal
                  return (
                    <div
                      key={field.weightKey}
                      className={`flex items-center justify-between gap-2 rounded-lg border px-2 py-1 ${
                        enabled
                          ? 'border-[#f1e1e7] bg-[#fffaf8]'
                          : 'border-slate-200 bg-slate-50 opacity-60'
                      }`}
                    >
                      <label className="flex min-w-0 cursor-pointer items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={enabled}
                          onChange={() => toggleRule(field.ruleId)}
                          className="h-3 w-3 accent-[#1e3a5f]"
                        />
                        <span className="truncate text-[11px] font-medium">{field.label}</span>
                      </label>

                      {expanded ? (
                        <input
                          type="number"
                          min={0}
                          max={5000}
                          step={5}
                          value={currentWeight}
                          disabled={!enabled}
                          onChange={(e) => updateWeight(field.weightKey, e.target.value)}
                          className="w-16 rounded border border-[#8e2948]/25 bg-white px-1.5 py-0.5 text-right font-mono text-[11px] font-semibold text-[#431523]"
                        />
                      ) : (
                        <span
                          className={`shrink-0 rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold ${field.badgeClass}`}
                        >
                          +{currentWeight}
                        </span>
                      )}
                    </div>
                  )
                })}
              </div>

              {schema?.constraint_catalog && expanded && (
                <p className="mt-2 text-[10px] text-[#7a5d66]">
                  Catalog loaded: {schema.constraint_catalog.length} typed constraint rules with independent validation.
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
