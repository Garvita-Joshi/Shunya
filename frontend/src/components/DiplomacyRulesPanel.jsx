import React, { useMemo, useState } from 'react'
import {
  ChevronDown,
  ChevronUp,
  Crown,
  Link2,
  MapPin,
  MoveHorizontal,
  Plus,
  Scale,
  ShieldAlert,
  Trash2,
  Users,
  X,
} from 'lucide-react'

const RULE_DEFS = [
  {
    id: 'must_sit_together',
    label: 'Must Sit Together',
    shortDesc: 'Seat two families, a group tag, or specific guests (e.g. businessmen) at the same table.',
    defaultEnforcement: 'hard',
    defaultWeight: 180,
    needsTarget: 'optional',
    icon: Link2,
    badgeClass: 'bg-[#f4eef8] text-[#6d28d9] border-[#e2d4f0]',
  },
  {
    id: 'must_stay_separate',
    label: 'Must Stay Separate',
    shortDesc: 'Two guests or families/groups should never share a table.',
    defaultEnforcement: 'hard',
    defaultWeight: 250,
    needsTarget: 'required',
    icon: ShieldAlert,
    badgeClass: 'bg-red-50 text-red-800 border-red-200',
  },
  {
    id: 'prefer_proximity',
    label: 'Prefer Proximity',
    shortDesc: 'Keep two families/groups at nearby tables in the same venue zone.',
    defaultEnforcement: 'soft',
    defaultWeight: 120,
    needsTarget: 'required',
    icon: MapPin,
    badgeClass: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  },
  {
    id: 'keep_distance',
    label: 'Keep Distance',
    shortDesc: 'Place two sensitive groups in different venue zones away from each other.',
    defaultEnforcement: 'soft',
    defaultWeight: 140,
    needsTarget: 'required',
    icon: MoveHorizontal,
    badgeClass: 'bg-amber-50 text-amber-900 border-amber-200',
  },
  {
    id: 'vip_protocol',
    label: 'VIP / Protocol Priority',
    shortDesc: 'Assign front-row stage seating, a priority venue zone, or a pinned table to dignitaries.',
    defaultEnforcement: 'soft',
    defaultWeight: 160,
    needsTarget: 'none',
    icon: Crown,
    badgeClass: 'bg-[#eff6ff] text-[#1d4ed8] border-[#bfdbfe]',
  },
]

const RULE_MAP = Object.fromEntries(RULE_DEFS.map((r) => [r.id, r]))

function SelectorPicker({
  title,
  mode,
  onModeChange,
  familyId,
  onFamilyChange,
  groupTag,
  onGroupChange,
  guestIds,
  onGuestIdsChange,
  families,
  socialGroups,
  activeGuests,
  optional = false,
}) {
  const [search, setSearch] = useState('')

  const guestMap = useMemo(() => {
    const m = new Map()
    for (const g of activeGuests) m.set(g.id, g)
    return m
  }, [activeGuests])

  const filteredGuests = useMemo(() => {
    const q = search.trim().toLowerCase()
    const out = []
    for (const g of activeGuests) {
      if (guestIds.includes(g.id)) continue
      if (
        !q ||
        (g.name || '').toLowerCase().includes(q) ||
        String(g.id).includes(q) ||
        (g.family_id || '').toLowerCase().includes(q)
      ) {
        out.push(g)
        if (out.length >= 35) break
      }
    }
    return out
  }, [activeGuests, guestIds, search])

  return (
    <div className="rounded-xl border border-[#e6cbb8] bg-white/90 p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px] font-bold uppercase tracking-wider text-[#7a1837]">
          {title} {optional && <span className="font-normal normal-case text-[#8a5a48]">(optional)</span>}
        </span>
        <div className="inline-flex rounded-lg border border-[#e3c6b2] bg-[#fbf2e9] p-0.5 text-[10px] font-semibold">
          {[
            { id: 'family', label: 'Family' },
            { id: 'guests', label: 'Specific Guests' },
            ...(socialGroups.length > 0 ? [{ id: 'group', label: 'Circle / Tag' }] : []),
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => onModeChange(tab.id)}
              className={`px-2 py-0.5 rounded-md transition cursor-pointer ${
                mode === tab.id
                  ? 'bg-[#7a1837] text-white shadow-xs'
                  : 'text-[#6e4b3d] hover:text-[#3b1521]'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {mode === 'family' && (
        <select
          value={familyId}
          onChange={(e) => onFamilyChange(e.target.value)}
          className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3b1521]"
        >
          <option value="">{optional ? '— None (use Group A only) —' : '— Select a family —'}</option>
          {families.map(([fid, count]) => (
            <option key={fid} value={fid}>
              {fid} ({count} guest{count === 1 ? '' : 's'})
            </option>
          ))}
        </select>
      )}

      {mode === 'group' && (
        <select
          value={groupTag}
          onChange={(e) => onGroupChange(e.target.value)}
          className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3b1521]"
        >
          <option value="">{optional ? '— None —' : '— Select a social circle / tag —'}</option>
          {socialGroups.map(([tag, count]) => (
            <option key={tag} value={tag}>
              {tag} ({count} guest{count === 1 ? '' : 's'})
            </option>
          ))}
        </select>
      )}

      {mode === 'guests' && (
        <div className="space-y-2">
          {guestIds.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {guestIds.map((gid) => {
                const g = guestMap.get(gid)
                return (
                  <span
                    key={gid}
                    className="inline-flex items-center gap-1 rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2 py-0.5 text-[11px] font-medium text-[#7a1837]"
                  >
                    {g ? `${g.name} (#${g.id})` : `#${gid}`}
                    <button
                      type="button"
                      onClick={() => onGuestIdsChange(guestIds.filter((id) => id !== gid))}
                      className="text-[#9f1d45] hover:text-red-700 cursor-pointer"
                      aria-label={`Remove guest ${gid}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                )
              })}
            </div>
          )}

          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search guest by name, #ID, or family..."
            className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1.5 text-xs text-[#3b1521] placeholder:text-[#a58476]"
          />

          <div className="max-h-28 overflow-y-auto rounded-lg border border-[#f0dfd2] bg-[#fffaf4] divide-y divide-[#f3e5d9]">
            {filteredGuests.length === 0 ? (
              <div className="px-2.5 py-2 text-[11px] text-[#8a5a48]">
                No matching guests found.
              </div>
            ) : (
              filteredGuests.map((g) => (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => onGuestIdsChange([...guestIds, g.id])}
                  className="w-full px-2.5 py-1.5 text-left text-[11px] hover:bg-[#fcecf1] flex items-center justify-between gap-2 cursor-pointer"
                >
                  <span className="font-medium text-[#3b1521] truncate">
                    {g.name} <span className="font-mono text-[#8a5a48]">#{g.id}</span>
                  </span>
                  <span className="text-[10px] text-[#7c5647] shrink-0">
                    {g.family_id || 'Solo'}
                    {g.vip ? ' · VIP' : ''}
                  </span>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function summarizeSelector(fam, grp, gids, guestById) {
  const parts = []
  if (fam) parts.push(`Family "${fam}"`)
  if (grp) parts.push(`Tag "${grp}"`)
  if (Array.isArray(gids) && gids.length > 0) {
    if (gids.length <= 2) {
      parts.push(
        gids
          .map((id) => {
            const g = guestById.get(id)
            return g ? g.name : `#${id}`
          })
          .join(', ')
      )
    } else {
      parts.push(`${gids.length} selected guests`)
    }
  }
  return parts.join(' + ')
}

export default function DiplomacyRulesPanel({ problem, onChangeProblem }) {
  const rules = Array.isArray(problem?.diplomacy_rules) ? problem.diplomacy_rules : []
  const [expanded, setExpanded] = useState(rules.length > 0)
  const [ruleType, setRuleType] = useState('must_sit_together')
  const [enforcement, setEnforcement] = useState('hard')
  const [weight, setWeight] = useState(180)
  const [customLabel, setCustomLabel] = useState('')

  const [srcMode, setSrcMode] = useState('family')
  const [srcFamily, setSrcFamily] = useState('')
  const [srcGroup, setSrcGroup] = useState('')
  const [srcGuestIds, setSrcGuestIds] = useState([])

  const [tgtMode, setTgtMode] = useState('family')
  const [tgtFamily, setTgtFamily] = useState('')
  const [tgtGroup, setTgtGroup] = useState('')
  const [tgtGuestIds, setTgtGuestIds] = useState([])

  const [vipMode, setVipMode] = useState('front_row')
  const [vipZone, setVipZone] = useState('')
  const [vipTableId, setVipTableId] = useState('')
  const [formError, setFormError] = useState('')

  const activeGuests = useMemo(
    () => (problem?.guests || []).filter((g) => !g.cancelled),
    [problem?.guests]
  )

  const guestById = useMemo(() => {
    const m = new Map()
    for (const g of activeGuests) m.set(g.id, g)
    return m
  }, [activeGuests])

  const families = useMemo(() => {
    const counts = new Map()
    for (const g of activeGuests) {
      if (g.family_id) counts.set(g.family_id, (counts.get(g.family_id) || 0) + 1)
    }
    return Array.from(counts.entries()).sort((a, b) => a[0].localeCompare(b[0]))
  }, [activeGuests])

  const socialGroups = useMemo(() => {
    const counts = new Map()
    for (const g of activeGuests) {
      if (Array.isArray(g.social_groups)) {
        for (const tag of g.social_groups) {
          if (tag) counts.set(tag, (counts.get(tag) || 0) + 1)
        }
      }
    }
    return Array.from(counts.entries()).sort((a, b) => a[0].localeCompare(b[0]))
  }, [activeGuests])

  const availTables = useMemo(
    () => (problem?.tables || []).filter((t) => t.available !== false),
    [problem?.tables]
  )

  const availableZones = useMemo(() => {
    const zSet = new Set()
    for (const t of availTables) {
      if (t.zone && String(t.zone).trim()) zSet.add(String(t.zone).trim())
    }
    return Array.from(zSet).sort()
  }, [availTables])

  const activeRuleDef = RULE_MAP[ruleType] || RULE_DEFS[0]

  const handleSelectRuleType = (nextType) => {
    setRuleType(nextType)
    const def = RULE_MAP[nextType]
    if (def) {
      setEnforcement(def.defaultEnforcement)
      setWeight(def.defaultWeight)
    }
    setFormError('')
  }

  const handleAddRule = () => {
    setFormError('')
    const sFam = srcMode === 'family' && srcFamily ? srcFamily : null
    const sGrp = srcMode === 'group' && srcGroup ? srcGroup : null
    const sIds = srcMode === 'guests' ? srcGuestIds : []

    const hasSrc = Boolean(sFam || sGrp || sIds.length > 0)
    if (!hasSrc) {
      setFormError('Select at least one family, circle/tag, or guest for Group A.')
      return
    }

    let tFam = null
    let tGrp = null
    let tIds = []
    if (activeRuleDef.needsTarget !== 'none') {
      tFam = tgtMode === 'family' && tgtFamily ? tgtFamily : null
      tGrp = tgtMode === 'group' && tgtGroup ? tgtGroup : null
      tIds = tgtMode === 'guests' ? tgtGuestIds : []
      const hasTgt = Boolean(tFam || tGrp || tIds.length > 0)
      if (activeRuleDef.needsTarget === 'required' && !hasTgt) {
        setFormError(`"${activeRuleDef.label}" requires both Group A and Group B.`)
        return
      }
      if (ruleType === 'must_sit_together' && !hasTgt && srcMode === 'guests' && sIds.length < 2) {
        setFormError('Pick at least 2 guests (or select a family/Group B) to sit together.')
        return
      }
    }

    let targetZones = []
    let pinnedTableId = null
    if (ruleType === 'vip_protocol') {
      if (vipMode === 'zone') {
        if (!vipZone) {
          setFormError('Choose a priority venue zone for this VIP rule.')
          return
        }
        targetZones = [vipZone]
      } else if (vipMode === 'table') {
        if (!vipTableId) {
          setFormError('Choose a pinned table for this VIP rule.')
          return
        }
        pinnedTableId = Number(vipTableId)
      }
    }

    const srcSummary = summarizeSelector(sFam, sGrp, sIds, guestById)
    const tgtSummary = summarizeSelector(tFam, tGrp, tIds, guestById)
    const autoLabel =
      customLabel.trim() ||
      (ruleType === 'vip_protocol'
        ? `VIP Priority: ${srcSummary}`
        : tgtSummary
          ? `${activeRuleDef.label}: ${srcSummary} ↔ ${tgtSummary}`
          : `${activeRuleDef.label}: ${srcSummary}`)

    const newRule = {
      id: `dip-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`,
      rule_type: ruleType,
      label: autoLabel,
      enforcement,
      weight: Math.max(0, Number(weight) || activeRuleDef.defaultWeight),
      source_family_id: sFam,
      source_group: sGrp,
      source_guest_ids: sIds,
      target_family_id: tFam,
      target_group: tGrp,
      target_guest_ids: tIds,
      target_zones: targetZones,
      pinned_table_id: pinnedTableId,
      enabled: true,
    }

    onChangeProblem({
      ...problem,
      diplomacy_rules: [...rules, newRule],
    })

    // Clear selections for quick sequential rule entry
    setCustomLabel('')
    setSrcGuestIds([])
    setTgtGuestIds([])
    setSrcFamily('')
    setTgtFamily('')
    setSrcGroup('')
    setTgtGroup('')
  }

  const handleToggleRule = (rid) => {
    const next = rules.map((r) => (r.id === rid ? { ...r, enabled: r.enabled === false } : r))
    onChangeProblem({ ...problem, diplomacy_rules: next })
  }

  const handleDeleteRule = (rid) => {
    const next = rules.filter((r) => r.id !== rid)
    onChangeProblem({ ...problem, diplomacy_rules: next })
  }

  const enabledCount = rules.filter((r) => r.enabled !== false).length

  return (
    <section className="jaipur-card rounded-2xl overflow-hidden">
      <div className="jaipur-card-header px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#7a1837] text-[#fff6ec] shadow-xs shrink-0">
            <Scale className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-royal text-lg font-bold text-[#7a1837] leading-tight">
                Seating Diplomacy &amp; Protocol Rules
              </h2>
              <span className="inline-flex items-center rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2 py-0.5 text-[10px] font-mono font-bold text-[#9f1d45]">
                {enabledCount} active
              </span>
            </div>
            <p className="text-[11px] text-[#7c5647]">
              Sparse, opt-in seating diplomacy — add rules only for specific families, circles, dignitaries, or guests (like businessmen) without tagging everyone.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#dfbfa8] bg-white px-3 py-1.5 text-xs font-semibold text-[#7a1837] hover:bg-[#fdf0f5] transition cursor-pointer"
        >
          {expanded ? (
            <>
              Hide Builder <ChevronUp className="h-3.5 w-3.5" />
            </>
          ) : (
            <>
              <Plus className="h-3.5 w-3.5" /> Add / Manage Rules <ChevronDown className="h-3.5 w-3.5" />
            </>
          )}
        </button>
      </div>

      {/* Always show active rules summary pills even when builder is collapsed */}
      {rules.length > 0 && (
        <div className="px-5 py-3 bg-[#fffaf4]/80 border-b border-[#efdccb] space-y-2">
          <div className="flex flex-wrap gap-2">
            {rules.map((r) => {
              const def = RULE_MAP[r.rule_type] || RULE_DEFS[0]
              const Icon = def.icon
              const isEnabled = r.enabled !== false
              const vipDetail =
                r.rule_type === 'vip_protocol'
                  ? r.pinned_table_id != null
                    ? ` · Pin T${r.pinned_table_id}`
                    : Array.isArray(r.target_zones) && r.target_zones.length > 0
                      ? ` · Zone: ${r.target_zones.join(', ')}`
                      : ' · Front Row'
                  : ''
              return (
                <div
                  key={r.id}
                  className={`inline-flex items-center gap-2 rounded-xl border px-3 py-1.5 text-xs transition ${
                    isEnabled
                      ? 'bg-white border-[#e2c2ad] text-[#3b1521] shadow-2xs'
                      : 'bg-[#f8efe8] border-[#ead7ca] text-[#9b7c6e] opacity-70 line-through'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5 text-[#9f1d45] shrink-0" />
                  <span className="font-semibold max-w-[260px] truncate" title={r.label}>
                    {r.label}
                    {vipDetail}
                  </span>
                  <span
                    className={`rounded-full border px-1.5 py-0.2 text-[9px] font-mono font-bold uppercase ${
                      r.enforcement === 'hard'
                        ? 'bg-red-50 text-red-800 border-red-200'
                        : 'bg-amber-50 text-amber-900 border-amber-200'
                    }`}
                  >
                    {r.enforcement === 'hard' ? 'HARD' : `SOFT · ${r.weight}`}
                  </span>
                  <button
                    type="button"
                    onClick={() => handleToggleRule(r.id)}
                    className="text-[10px] font-semibold text-[#7a1837] hover:underline cursor-pointer"
                    title={isEnabled ? 'Disable rule' : 'Enable rule'}
                  >
                    {isEnabled ? 'Pause' : 'Enable'}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteRule(r.id)}
                    className="text-[#a58476] hover:text-red-700 cursor-pointer"
                    aria-label={`Delete rule ${r.label}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {expanded && (
        <div className="p-5 bg-[#fffdf9] space-y-4">
          {/* Step 1: Rule Type Cards */}
          <div>
            <label className="block text-[10px] font-bold uppercase tracking-wider text-[#7a1837] mb-2">
              1. Choose Diplomacy Rule Type
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
              {RULE_DEFS.map((def) => {
                const Icon = def.icon
                const selected = ruleType === def.id
                return (
                  <button
                    key={def.id}
                    type="button"
                    onClick={() => handleSelectRuleType(def.id)}
                    className={`text-left rounded-xl border p-2.5 transition cursor-pointer ${
                      selected
                        ? 'border-[#9f1d45] bg-[#fdf0f5] ring-1 ring-[#9f1d45]/30'
                        : 'border-[#e6cbb8] bg-white hover:bg-[#fff8f0]'
                    }`}
                  >
                    <div className="flex items-center gap-1.5">
                      <Icon className={`h-3.5 w-3.5 shrink-0 ${selected ? 'text-[#9f1d45]' : 'text-[#8a5a48]'}`} />
                      <span className="text-xs font-bold text-[#3b1521] leading-tight">
                        {def.label}
                      </span>
                    </div>
                    <p className="mt-1 text-[10px] text-[#7c5647] leading-snug">
                      {def.shortDesc}
                    </p>
                  </button>
                )
              })}
            </div>
          </div>

          {/* Step 2: Sparse Selectors */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            <SelectorPicker
              title={ruleType === 'vip_protocol' ? '2. Dignitaries / Priority Guests' : '2. Group A (Source)'}
              mode={srcMode}
              onModeChange={setSrcMode}
              familyId={srcFamily}
              onFamilyChange={setSrcFamily}
              groupTag={srcGroup}
              onGroupChange={setSrcGroup}
              guestIds={srcGuestIds}
              onGuestIdsChange={setSrcGuestIds}
              families={families}
              socialGroups={socialGroups}
              activeGuests={activeGuests}
            />

            {activeRuleDef.needsTarget !== 'none' ? (
              <SelectorPicker
                title="Group B (Target)"
                mode={tgtMode}
                onModeChange={setTgtMode}
                familyId={tgtFamily}
                onFamilyChange={setTgtFamily}
                groupTag={tgtGroup}
                onGroupChange={setTgtGroup}
                guestIds={tgtGuestIds}
                onGuestIdsChange={setTgtGuestIds}
                families={families}
                socialGroups={socialGroups}
                activeGuests={activeGuests}
                optional={activeRuleDef.needsTarget === 'optional'}
              />
            ) : (
              <div className="rounded-xl border border-[#e6cbb8] bg-white/90 p-3 space-y-2.5">
                <span className="block text-[11px] font-bold uppercase tracking-wider text-[#7a1837]">
                  VIP Priority Placement
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {[
                    { id: 'front_row', label: 'Front-Row Stage (Dist 1)' },
                    ...(availableZones.length > 0 ? [{ id: 'zone', label: 'Priority Zone' }] : []),
                    { id: 'table', label: 'Pin to Specific Table' },
                  ].map((opt) => (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => setVipMode(opt.id)}
                      className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition cursor-pointer ${
                        vipMode === opt.id
                          ? 'bg-[#7a1837] text-white border-[#7a1837]'
                          : 'bg-[#fbf2e9] text-[#6e4b3d] border-[#e3c6b2]'
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>

                {vipMode === 'zone' && (
                  <select
                    value={vipZone}
                    onChange={(e) => setVipZone(e.target.value)}
                    className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3b1521]"
                  >
                    <option value="">— Choose priority venue zone —</option>
                    {availableZones.map((z) => (
                      <option key={z} value={z}>
                        {z}
                      </option>
                    ))}
                  </select>
                )}

                {vipMode === 'table' && (
                  <select
                    value={vipTableId}
                    onChange={(e) => setVipTableId(e.target.value)}
                    className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3b1521]"
                  >
                    <option value="">— Choose pinned table —</option>
                    {availTables.slice(0, 120).map((t) => (
                      <option key={t.id} value={t.id}>
                        Table {t.id} — {t.name} ({t.capacity} seats{t.zone ? `, ${t.zone}` : ''})
                      </option>
                    ))}
                  </select>
                )}

                {vipMode === 'front_row' && (
                  <p className="text-[11px] text-[#7c5647]">
                    Prioritises tables closest to the stage/head table (Stage Distance = 1).
                  </p>
                )}
              </div>
            )}
          </div>

          {/* Step 3: Enforcement, Weight, Label & Add Button */}
          <div className="flex flex-wrap items-end gap-3 pt-1">
            <div>
              <label className="block text-[10px] font-bold uppercase tracking-wider text-[#7a1837] mb-1">
                Enforcement
              </label>
              <div className="inline-flex rounded-lg border border-[#dfbfa8] bg-[#fbf2e9] p-0.5 text-xs font-semibold">
                <button
                  type="button"
                  onClick={() => setEnforcement('hard')}
                  className={`px-3 py-1 rounded-md transition cursor-pointer ${
                    enforcement === 'hard'
                      ? 'bg-red-700 text-white'
                      : 'text-[#6e4b3d] hover:text-[#3b1521]'
                  }`}
                >
                  Hard (Strict)
                </button>
                <button
                  type="button"
                  onClick={() => setEnforcement('soft')}
                  className={`px-3 py-1 rounded-md transition cursor-pointer ${
                    enforcement === 'soft'
                      ? 'bg-[#d97706] text-white'
                      : 'text-[#6e4b3d] hover:text-[#3b1521]'
                  }`}
                >
                  Soft (Weighted)
                </button>
              </div>
            </div>

            {enforcement === 'soft' && (
              <div className="w-28">
                <label className="block text-[10px] font-bold uppercase tracking-wider text-[#7a1837] mb-1">
                  Penalty Weight
                </label>
                <input
                  type="number"
                  min={1}
                  max={5000}
                  value={weight}
                  onChange={(e) => setWeight(e.target.value)}
                  className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1.5 font-mono text-xs font-semibold text-[#3b1521]"
                />
              </div>
            )}

            <div className="flex-1 min-w-[200px]">
              <label className="block text-[10px] font-bold uppercase tracking-wider text-[#7a1837] mb-1">
                Rule Label <span className="font-normal normal-case text-[#8a5a48]">(optional)</span>
              </label>
              <input
                type="text"
                value={customLabel}
                onChange={(e) => setCustomLabel(e.target.value)}
                placeholder="e.g. Jaipur Business Circle or Bride & Groom Parents"
                className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1.5 text-xs text-[#3b1521] placeholder:text-[#a58476]"
              />
            </div>

            <button
              type="button"
              onClick={handleAddRule}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#7a1837] px-4 py-2 text-xs font-bold text-[#fffaf2] hover:bg-[#5e1129] transition cursor-pointer shadow-xs"
            >
              <Plus className="h-3.5 w-3.5" /> Add Diplomacy Rule
            </button>
          </div>

          {formError && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
              {formError}
            </div>
          )}

          {availableZones.length < 2 && (ruleType === 'prefer_proximity' || ruleType === 'keep_distance') && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900">
              <Users className="inline h-3.5 w-3.5 mr-1 -mt-0.5" />
              No explicit table zones defined yet — Shunya will automatically group tables by stage distance rows (Row 1, Row 2, …) for proximity/distance rules.
            </div>
          )}
        </div>
      )}
    </section>
  )
}
