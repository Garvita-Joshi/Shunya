import { useMemo, useState } from 'react'
import {
  ChevronDown,
  ChevronRight,
  Download,
  Plus,
  Search,
  SlidersHorizontal,
  Trash2,
  Upload,
} from 'lucide-react'
import { downloadTextFile } from '../utils/datasetUtils'

function parseConflictInput(value) {
  return value
    .split(',')
    .map((s) => parseInt(s.trim(), 10))
    .filter((n) => !Number.isNaN(n))
}

function parseTagInput(val) {
  return String(val || '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
}

export default function InputEditor({
  problem,
  onChangeProblem,
  onResizeProblem,
  onOpenDatasetModal,
}) {
  const [activeTab, setActiveTab] = useState('guests')
  const [collapsed, setCollapsed] = useState(false)
  const [showJson, setShowJson] = useState(false)
  const [guestSearch, setGuestSearch] = useState('')
  const [guestFilter, setGuestFilter] = useState('all') // 'all' | 'elderly' | 'wheelchair' | 'conflicts'
  const [guestPage, setGuestPage] = useState(0)
  const [tablePage, setTablePage] = useState(0)
  const PAGE_SIZE = 50

  const [quickGuestCount, setQuickGuestCount] = useState(problem.guests.length)
  const [quickTableCount, setQuickTableCount] = useState(problem.tables.length)
  const [quickTableCap, setQuickTableCap] = useState(problem.tables[0]?.capacity ?? 5)

  // Keep quick inputs aligned when a scenario is loaded
  const syncKey = `${problem.name}-${problem.guests.length}-${problem.tables.length}`
  const [lastSyncKey, setLastSyncKey] = useState(syncKey)
  if (syncKey !== lastSyncKey) {
    setLastSyncKey(syncKey)
    setQuickGuestCount(problem.guests.length)
    setQuickTableCount(problem.tables.length)
    setQuickTableCap(problem.tables[0]?.capacity ?? 5)
    setGuestSearch('')
    setGuestFilter('all')
    setGuestPage(0)
    setTablePage(0)
  }

  const updateGuestById = (guestId, patch) => {
    const nextGuests = problem.guests.map((g) => (g.id === guestId ? { ...g, ...patch } : g))
    onChangeProblem({ ...problem, guests: nextGuests })
  }

  const addGuest = () => {
    const nextId = problem.guests.reduce((max, g) => (g.id > max ? g.id : max), 100) + 1
    onChangeProblem({
      ...problem,
      guests: [
        ...problem.guests,
        {
          id: nextId,
          name: `Guest ${problem.guests.length + 1}`,
          family_id: null,
          social_groups: [],
          elderly: false,
          wheelchair: false,
          vip_priority: 0,
          comfort_preferences: [],
          must_sit_with: [],
          conflicts: [],
        },
      ],
    })
  }

  const removeGuestById = (targetId) => {
    const nextGuests = problem.guests
      .filter((g) => g.id !== targetId)
      .map((g) => ({
        ...g,
        conflicts: (g.conflicts || []).filter((c) => c !== targetId),
      }))
    onChangeProblem({ ...problem, guests: nextGuests })
  }

  const updateTable = (index, patch) => {
    const nextTables = problem.tables.map((t, i) => (i === index ? { ...t, ...patch } : t))
    onChangeProblem({ ...problem, tables: nextTables })
  }

  const addTable = () => {
    const nextId = problem.tables.reduce((max, t) => (t.id > max ? t.id : max), 0) + 1
    onChangeProblem({
      ...problem,
      tables: [
        ...problem.tables,
        {
          id: nextId,
          name: `Table ${nextId}`,
          capacity: Number(quickTableCap) || 8,
          reserved_seats: 0,
          near_heater: false,
          draught_free: true,
          accessible: false,
          zone: 'Main Hall',
          facilities: [],
          distance_from_stage: 1,
          available: true,
        },
      ],
    })
  }

  const removeTable = (index) => {
    onChangeProblem({
      ...problem,
      tables: problem.tables.filter((_, i) => i !== index),
    })
  }

  const handleApplyDimensions = (e) => {
    e.preventDefault()
    onResizeProblem({
      guestCount: Math.max(1, Number(quickGuestCount) || 1),
      tableCount: Math.max(1, Number(quickTableCount) || 1),
      tableCapacity: Math.max(1, Number(quickTableCap) || 1),
    })
  }

  const handleExportJson = () => {
    const safeName = (problem.name || 'shaadi_dataset')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_|_$/g, '')
    downloadTextFile(`${safeName || 'dataset'}.json`, JSON.stringify(problem, null, 2), 'application/json')
  }

  const filteredGuests = useMemo(() => {
    const q = guestSearch.trim().toLowerCase()
    return problem.guests.filter((g) => {
      if (guestFilter === 'elderly' && !g.elderly) return false
      if (guestFilter === 'wheelchair' && !g.wheelchair) return false
      if (guestFilter === 'conflicts' && !(g.conflicts && g.conflicts.length > 0)) return false
      if (!q) return true
      return (
        String(g.id).includes(q) ||
        (g.name || '').toLowerCase().includes(q) ||
        (g.family_id || '').toLowerCase().includes(q)
      )
    })
  }, [problem.guests, guestSearch, guestFilter])

  const totalSeats = problem.tables.reduce((sum, t) => sum + Number(t.capacity || 0), 0)

  return (
    <section className="jaipur-card rounded-2xl overflow-hidden">
      {/* Header featuring Image 3: Royal Jaipur Elephant */}
      <div className="jaipur-card-header px-5 py-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            className="h-8 w-8 rounded-lg bg-white/90 border border-[#e0c0aa] text-[#6e4b3d] hover:bg-[#fdf2e9] flex items-center justify-center transition cursor-pointer"
            title={collapsed ? 'Expand dataset editor' : 'Collapse dataset editor'}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
          </button>
          <div className="h-10 w-9 jharokha-frame overflow-hidden border border-[#e39ab2] shadow-xs shrink-0 bg-[#f6b8c4]">
            <img
              src="/jaipur/03-royal-elephant.jpg"
              alt="Royal Jaipur Baraat Elephant"
              className="h-full w-full object-cover object-top scale-110"
            />
          </div>
          <div>
            <h2 className="font-royal text-lg font-bold text-[#7a1837] leading-tight">
              Baraat Guest &amp; Table Editor
            </h2>
            <p className="text-[11px] text-[#7c5647]">
              Edit guests, tables, and dimensions live — or upload/export JSON &amp; CSV datasets.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="hidden sm:flex items-center gap-3 mr-2 text-xs text-[#6e4b3d] font-mono bg-white/90 border border-[#e2c2ad] rounded-lg px-3 py-1.5">
            <span>
              Guests: <strong className="text-[#3b1521]">{problem.guests.length}</strong>
            </span>
            <span className="text-[#dfc2ae]">|</span>
            <span>
              Tables: <strong className="text-[#3b1521]">{problem.tables.length}</strong>
            </span>
            <span className="text-[#dfc2ae]">|</span>
            <span>
              Seats:{' '}
              <strong className={totalSeats < problem.guests.length ? 'text-red-600' : 'text-emerald-700'}>
                {totalSeats}
              </strong>
            </span>
          </div>

          {onOpenDatasetModal && (
            <button
              type="button"
              onClick={onOpenDatasetModal}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#e5a3ba] bg-[#fdf0f5] px-3 py-1.5 text-xs font-semibold text-[#9f1d45] hover:bg-[#fae0ea] transition cursor-pointer"
            >
              <Upload className="h-3.5 w-3.5" /> Upload / Load Dataset
            </button>
          )}

          <button
            type="button"
            onClick={handleExportJson}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e0c0aa] bg-white/90 px-3 py-1.5 text-xs font-medium text-[#5e382b] hover:bg-[#fdf2e9] transition cursor-pointer"
            title="Download current dataset as JSON"
          >
            <Download className="h-3.5 w-3.5" /> Export JSON
          </button>
        </div>
      </div>

      {!collapsed && (
        <>
          {/* Quick Dimension Controls */}
          <form
            onSubmit={handleApplyDimensions}
            className="border-b border-slate-200/80 bg-slate-50/40 px-5 py-3 flex flex-wrap items-end gap-3"
          >
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-500 mr-1 pb-1.5">
              <SlidersHorizontal className="h-3.5 w-3.5" /> Quick Resize:
            </div>
            <div>
              <label className="block text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-1">
                Guests
              </label>
              <input
                type="number"
                min="1"
                value={quickGuestCount}
                onChange={(e) => setQuickGuestCount(e.target.value)}
                className="w-24 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-mono text-slate-900 focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-1">
                Tables
              </label>
              <input
                type="number"
                min="1"
                value={quickTableCount}
                onChange={(e) => setQuickTableCount(e.target.value)}
                className="w-24 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-mono text-slate-900 focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-1">
                Seats / Table
              </label>
              <input
                type="number"
                min="1"
                value={quickTableCap}
                onChange={(e) => setQuickTableCap(e.target.value)}
                className="w-24 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-mono text-slate-900 focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 hover:text-slate-900 transition"
            >
              Apply
            </button>
          </form>

          {/* Tabs: Guests / Tables + Search & Filter */}
          <div className="border-b border-slate-200/80 px-5 py-2 flex flex-wrap items-center justify-between gap-3">
            <div className="flex gap-4">
              <button
                type="button"
                onClick={() => setActiveTab('guests')}
                className={`py-2 text-xs font-semibold border-b-2 transition ${
                  activeTab === 'guests'
                    ? 'border-indigo-600 text-indigo-700'
                    : 'border-transparent text-slate-500 hover:text-slate-900'
                }`}
              >
                Guest List ({problem.guests.length})
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('tables')}
                className={`py-2 text-xs font-semibold border-b-2 transition ${
                  activeTab === 'tables'
                    ? 'border-indigo-600 text-indigo-700'
                    : 'border-transparent text-slate-500 hover:text-slate-900'
                }`}
              >
                Table List ({problem.tables.length})
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {activeTab === 'guests' && (
                <>
                  <div className="relative">
                    <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      placeholder="Search name, ID, family..."
                      value={guestSearch}
                      onChange={(e) => {
                        setGuestSearch(e.target.value)
                        setGuestPage(0)
                      }}
                      className="w-44 sm:w-52 rounded-lg border border-slate-200 bg-slate-50 pl-8 pr-2.5 py-1 text-xs text-slate-800 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none"
                    />
                  </div>
                  <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-[11px]">
                    {[
                      { id: 'all', label: 'All' },
                      { id: 'elderly', label: 'Elderly' },
                      { id: 'wheelchair', label: 'Wheelchair' },
                      { id: 'conflicts', label: 'Conflicts' },
                    ].map((f) => (
                      <button
                        key={f.id}
                        type="button"
                        onClick={() => {
                          setGuestFilter(f.id)
                          setGuestPage(0)
                        }}
                        className={`rounded-md px-2 py-0.5 font-medium transition ${
                          guestFilter === f.id
                            ? 'bg-white text-indigo-700 shadow-2xs'
                            : 'text-slate-500 hover:text-slate-800'
                        }`}
                      >
                        {f.label}
                      </button>
                    ))}
                  </div>
                </>
              )}

              <button
                type="button"
                onClick={activeTab === 'guests' ? addGuest : addTable}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:border-indigo-300 hover:text-indigo-700 transition"
              >
                <Plus className="h-3.5 w-3.5" />
                {activeTab === 'guests' ? 'Add guest' : 'Add table'}
              </button>
            </div>
          </div>

          {/* Editable Guest Table */}
          {activeTab === 'guests' && (
            <div className="overflow-x-auto max-h-72 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 z-10 bg-slate-50 text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-2.5 font-semibold w-16">ID</th>
                    <th className="px-3 py-2.5 font-semibold">Name</th>
                    <th className="px-3 py-2.5 font-semibold w-24">Family ID</th>
                    <th className="px-3 py-2.5 font-semibold w-28">Social Circles</th>
                    <th className="px-2 py-2.5 font-semibold text-center w-20">Grandparent</th>
                    <th className="px-2 py-2.5 font-semibold text-center w-16">Elderly</th>
                    <th className="px-2 py-2.5 font-semibold text-center w-20">Wheelchair</th>
                    <th className="px-2 py-2.5 font-semibold text-center w-16">Space</th>
                    <th className="px-2 py-2.5 font-semibold text-center w-16">Warm</th>
                    <th className="px-2 py-2.5 font-semibold text-center w-16">VIP</th>
                    <th className="px-3 py-2.5 font-semibold w-28">Comfort</th>
                    <th className="px-3 py-2.5 font-semibold w-24">Sit With</th>
                    <th className="px-3 py-2.5 font-semibold w-28">Conflicts</th>
                    <th className="px-2 py-2.5 font-semibold w-10"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredGuests
                    .slice(guestPage * PAGE_SIZE, (guestPage + 1) * PAGE_SIZE)
                    .map((g) => (
                    <tr key={g.id} className="hover:bg-indigo-50/25 transition">
                      <td className="px-4 py-1.5 font-mono text-slate-500">#{g.id}</td>
                      <td className="px-3 py-1.5">
                        <input
                          type="text"
                          value={g.name}
                          onChange={(e) => updateGuestById(g.id, { name: e.target.value })}
                          className="w-full rounded-md border border-transparent hover:border-slate-200 focus:border-indigo-500 bg-transparent focus:bg-white px-2 py-1 text-slate-900 font-medium focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5">
                        <input
                          type="text"
                          placeholder="—"
                          value={g.family_id || ''}
                          onChange={(e) =>
                            updateGuestById(g.id, { family_id: e.target.value.trim() || null })
                          }
                          className="w-full rounded-md border border-transparent hover:border-slate-200 focus:border-indigo-500 bg-transparent focus:bg-white px-2 py-1 font-mono text-indigo-700 focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5">
                        <input
                          type="text"
                          placeholder="e.g. College"
                          defaultValue={(g.social_groups || []).join(', ')}
                          key={`sg-${g.id}-${(g.social_groups || []).join(',')}`}
                          onBlur={(e) =>
                            updateGuestById(g.id, { social_groups: parseTagInput(e.target.value) })
                          }
                          className="w-full rounded-md border border-transparent hover:border-slate-200 focus:border-indigo-500 bg-transparent focus:bg-white px-2 py-1 text-emerald-700 focus:outline-none"
                        />
                      </td>
                      <td className="px-2 py-1.5 text-center">
                        <input
                          type="checkbox"
                          checked={Boolean(g.grandparent)}
                          onChange={(e) => updateGuestById(g.id, { grandparent: e.target.checked })}
                          className="h-3.5 w-3.5 accent-rose-600 rounded cursor-pointer"
                        />
                      </td>
                      <td className="px-2 py-1.5 text-center">
                        <input
                          type="checkbox"
                          checked={Boolean(g.elderly)}
                          onChange={(e) => updateGuestById(g.id, { elderly: e.target.checked })}
                          className="h-3.5 w-3.5 accent-indigo-600 rounded cursor-pointer"
                        />
                      </td>
                      <td className="px-2 py-1.5 text-center">
                        <input
                          type="checkbox"
                          checked={Boolean(g.wheelchair)}
                          onChange={(e) =>
                            updateGuestById(g.id, {
                              wheelchair: e.target.checked,
                              space_required: e.target.checked ? Math.max(2, g.space_required || 1) : 1,
                            })
                          }
                          className="h-3.5 w-3.5 accent-indigo-600 rounded cursor-pointer"
                        />
                      </td>
                      <td className="px-2 py-1.5 text-center">
                        <input
                          type="number"
                          min="1"
                          max="4"
                          value={g.space_required || 1}
                          onChange={(e) =>
                            updateGuestById(g.id, {
                              space_required: Math.max(1, Number(e.target.value) || 1),
                            })
                          }
                          className="w-12 rounded border border-slate-200 bg-white px-1.5 py-0.5 text-center font-mono text-slate-800"
                        />
                      </td>
                      <td className="px-2 py-1.5 text-center">
                        <input
                          type="checkbox"
                          checked={Boolean(g.prefers_warm)}
                          onChange={(e) => updateGuestById(g.id, { prefers_warm: e.target.checked })}
                          className="h-3.5 w-3.5 accent-amber-500 rounded cursor-pointer"
                        />
                      </td>
                      <td className="px-2 py-1.5 text-center">
                        <select
                          value={Number(g.vip_priority ?? (g.vip ? 1 : 0))}
                          onChange={(e) => {
                            const tier = Number(e.target.value) || 0
                            updateGuestById(g.id, { vip_priority: tier, vip: tier > 0 })
                          }}
                          className="rounded border border-slate-200 bg-white px-1 py-0.5 font-mono text-[11px] text-slate-800"
                        >
                          <option value={0}>0</option>
                          <option value={1}>T1</option>
                          <option value={2}>T2</option>
                          <option value={3}>T3</option>
                        </select>
                      </td>
                      <td className="px-3 py-1.5">
                        <input
                          type="text"
                          placeholder="fan, shade"
                          defaultValue={(g.comfort_preferences || []).join(', ')}
                          key={`cp-${g.id}-${(g.comfort_preferences || []).join(',')}`}
                          onBlur={(e) =>
                            updateGuestById(g.id, { comfort_preferences: parseTagInput(e.target.value) })
                          }
                          className="w-full rounded-md border border-transparent hover:border-slate-200 focus:border-indigo-500 bg-transparent focus:bg-white px-2 py-1 text-slate-700 focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5">
                        <input
                          type="text"
                          placeholder="e.g. 102"
                          defaultValue={(g.must_sit_with || []).join(', ')}
                          key={`msw-${g.id}-${(g.must_sit_with || []).join(',')}`}
                          onBlur={(e) =>
                            updateGuestById(g.id, { must_sit_with: parseConflictInput(e.target.value) })
                          }
                          className="w-full rounded-md border border-transparent hover:border-slate-200 focus:border-indigo-500 bg-transparent focus:bg-white px-2 py-1 font-mono text-indigo-700 focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5">
                        <input
                          type="text"
                          placeholder="e.g. 102, 105"
                          defaultValue={(g.conflicts || []).join(', ')}
                          key={`${g.id}-${(g.conflicts || []).join(',')}`}
                          onBlur={(e) =>
                            updateGuestById(g.id, { conflicts: parseConflictInput(e.target.value) })
                          }
                          className="w-full rounded-md border border-transparent hover:border-slate-200 focus:border-indigo-500 bg-transparent focus:bg-white px-2 py-1 font-mono text-slate-700 focus:outline-none"
                        />
                      </td>
                      <td className="px-2 py-1.5 text-right">
                        <button
                          type="button"
                          onClick={() => removeGuestById(g.id)}
                          title="Remove guest"
                          className="text-slate-400 hover:text-red-600 p-1 rounded hover:bg-red-50 transition"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                  {filteredGuests.length === 0 && (
                    <tr>
                      <td colSpan={14} className="px-5 py-6 text-center text-slate-400">
                        No guests match the current search or filter.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
              {filteredGuests.length > PAGE_SIZE && (
                <div className="sticky bottom-0 border-t border-slate-200 bg-slate-50 px-4 py-2 flex items-center justify-between text-[11px] text-slate-600">
                  <span className="font-mono">
                    Showing {guestPage * PAGE_SIZE + 1}–
                    {Math.min((guestPage + 1) * PAGE_SIZE, filteredGuests.length)} of{' '}
                    {filteredGuests.length} guests
                  </span>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={guestPage === 0}
                      onClick={() => setGuestPage((p) => Math.max(0, p - 1))}
                      className="rounded border border-slate-300 bg-white px-2 py-0.5 font-semibold disabled:opacity-40"
                    >
                      Prev
                    </button>
                    <span className="font-mono px-1">
                      {guestPage + 1}/{Math.ceil(filteredGuests.length / PAGE_SIZE)}
                    </span>
                    <button
                      type="button"
                      disabled={(guestPage + 1) * PAGE_SIZE >= filteredGuests.length}
                      onClick={() => setGuestPage((p) => p + 1)}
                      className="rounded border border-slate-300 bg-white px-2 py-0.5 font-semibold disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Editable Table List */}
          {activeTab === 'tables' && (
            <div className="overflow-x-auto max-h-72 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 z-10 bg-slate-50 text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-2.5 font-semibold w-16">ID</th>
                    <th className="px-3 py-2.5 font-semibold w-28">Label</th>
                    <th className="px-3 py-2.5 font-semibold w-24">Zone</th>
                    <th className="px-3 py-2.5 font-semibold w-20">Capacity</th>
                    <th className="px-3 py-2.5 font-semibold w-20">Reserved</th>
                    <th className="px-3 py-2.5 font-semibold text-center w-20">Stage Dist</th>
                    <th className="px-3 py-2.5 font-semibold text-center w-20">Heater</th>
                    <th className="px-3 py-2.5 font-semibold text-center w-24">Draught-Free</th>
                    <th className="px-3 py-2.5 font-semibold text-center w-20">Accessible</th>
                    <th className="px-3 py-2.5 font-semibold text-center w-20">WC Bays</th>
                    <th className="px-3 py-2.5 font-semibold w-32">Facilities</th>
                    <th className="px-3 py-2.5 font-semibold"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {problem.tables
                    .slice(tablePage * PAGE_SIZE, (tablePage + 1) * PAGE_SIZE)
                    .map((t, pageIdx) => {
                      const idx = tablePage * PAGE_SIZE + pageIdx
                      return (
                    <tr key={t.id} className="hover:bg-indigo-50/25 transition">
                      <td className="px-4 py-2 font-mono font-semibold text-slate-800">T{t.id}</td>
                      <td className="px-3 py-1.5">
                        <input
                          type="text"
                          value={t.name || `Table ${t.id}`}
                          onChange={(e) => updateTable(idx, { name: e.target.value })}
                          className="w-full rounded-md border border-transparent hover:border-slate-200 focus:border-indigo-500 bg-transparent focus:bg-white px-2 py-1 text-slate-900 focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5">
                        <input
                          type="text"
                          value={t.zone || 'Main Hall'}
                          onChange={(e) => updateTable(idx, { zone: e.target.value })}
                          className="w-full rounded-md border border-transparent hover:border-slate-200 focus:border-indigo-500 bg-transparent focus:bg-white px-2 py-1 text-slate-700 focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5">
                        <input
                          type="number"
                          min="0"
                          value={t.capacity}
                          onChange={(e) =>
                            updateTable(idx, { capacity: Math.max(0, Number(e.target.value) || 0) })
                          }
                          className="w-16 rounded-md border border-slate-200 bg-white px-2 py-1 font-mono text-slate-900 focus:border-indigo-500 focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5">
                        <input
                          type="number"
                          min="0"
                          value={t.reserved_seats || 0}
                          onChange={(e) =>
                            updateTable(idx, {
                              reserved_seats: Math.max(0, Number(e.target.value) || 0),
                            })
                          }
                          className="w-16 rounded-md border border-slate-200 bg-white px-2 py-1 font-mono text-slate-800 focus:border-indigo-500 focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5 text-center">
                        <input
                          type="number"
                          min="1"
                          value={t.distance_from_stage || 1}
                          onChange={(e) =>
                            updateTable(idx, {
                              distance_from_stage: Math.max(1, Number(e.target.value) || 1),
                            })
                          }
                          className="w-14 rounded-md border border-slate-200 bg-white px-2 py-1 text-center font-mono text-slate-800 focus:border-indigo-500 focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5 text-center">
                        <input
                          type="checkbox"
                          checked={Boolean(t.near_heater)}
                          onChange={(e) => updateTable(idx, { near_heater: e.target.checked })}
                          className="h-3.5 w-3.5 accent-amber-500 rounded cursor-pointer"
                        />
                      </td>
                      <td className="px-3 py-1.5 text-center">
                        <input
                          type="checkbox"
                          checked={t.draught_free !== false}
                          onChange={(e) => updateTable(idx, { draught_free: e.target.checked })}
                          className="h-3.5 w-3.5 accent-emerald-600 rounded cursor-pointer"
                        />
                      </td>
                      <td className="px-3 py-1.5 text-center">
                        <input
                          type="checkbox"
                          checked={Boolean(t.accessible)}
                          onChange={(e) => updateTable(idx, { accessible: e.target.checked })}
                          className="h-3.5 w-3.5 accent-indigo-600 rounded cursor-pointer"
                        />
                      </td>
                      <td className="px-3 py-1.5 text-center">
                        <input
                          type="number"
                          min="0"
                          placeholder="auto"
                          value={t.wheelchair_spots ?? ''}
                          onChange={(e) =>
                            updateTable(idx, {
                              wheelchair_spots:
                                e.target.value === '' ? null : Math.max(0, Number(e.target.value) || 0),
                            })
                          }
                          className="w-16 rounded-md border border-slate-200 bg-white px-2 py-1 text-center font-mono text-slate-800 focus:border-indigo-500 focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5">
                        <input
                          type="text"
                          placeholder="fan, shade"
                          defaultValue={(t.facilities || []).join(', ')}
                          key={`fac-${t.id}-${(t.facilities || []).join(',')}`}
                          onBlur={(e) =>
                            updateTable(idx, { facilities: parseTagInput(e.target.value) })
                          }
                          className="w-full rounded-md border border-transparent hover:border-slate-200 focus:border-indigo-500 bg-transparent focus:bg-white px-2 py-1 text-slate-700 focus:outline-none"
                        />
                      </td>
                      <td className="px-3 py-1.5 text-right">
                        <button
                          type="button"
                          onClick={() => removeTable(idx)}
                          title="Remove table"
                          className="text-slate-400 hover:text-red-600 p-1 rounded hover:bg-red-50 transition"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                      )
                    })}
                </tbody>
              </table>
              {problem.tables.length > PAGE_SIZE && (
                <div className="sticky bottom-0 border-t border-slate-200 bg-slate-50 px-4 py-2 flex items-center justify-between text-[11px] text-slate-600">
                  <span className="font-mono">
                    Showing {tablePage * PAGE_SIZE + 1}–
                    {Math.min((tablePage + 1) * PAGE_SIZE, problem.tables.length)} of{' '}
                    {problem.tables.length} tables
                  </span>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={tablePage === 0}
                      onClick={() => setTablePage((p) => Math.max(0, p - 1))}
                      className="rounded border border-slate-300 bg-white px-2 py-0.5 font-semibold disabled:opacity-40"
                    >
                      Prev
                    </button>
                    <span className="font-mono px-1">
                      {tablePage + 1}/{Math.ceil(problem.tables.length / PAGE_SIZE)}
                    </span>
                    <button
                      type="button"
                      disabled={(tablePage + 1) * PAGE_SIZE >= problem.tables.length}
                      onClick={() => setTablePage((p) => p + 1)}
                      className="rounded border border-slate-300 bg-white px-2 py-0.5 font-semibold disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Collapsible JSON Inspector */}
          <div className="border-t border-slate-200/80">
            <button
              type="button"
              onClick={() => setShowJson((v) => !v)}
              className="w-full px-5 py-2.5 flex items-center justify-between text-xs font-medium text-slate-600 hover:bg-slate-50 transition"
            >
              <span className="inline-flex items-center gap-1.5">
                {showJson ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                Inspect Underlying Guest &amp; Table JSON
              </span>
              <span className="font-mono text-[11px] text-slate-400">
                {showJson ? 'Hide' : 'Expand'}
              </span>
            </button>

            {showJson && (
              <div className="border-t border-slate-200 bg-slate-950 p-4 overflow-x-auto max-h-80 overflow-y-auto">
                {problem.guests.length > 100 && (
                  <div className="mb-2 text-[11px] text-amber-300 font-mono">
                    Preview truncated to first 100 guests &amp; 50 tables (use Export JSON for all {problem.guests.length} guests).
                  </div>
                )}
                <pre className="text-[11px] leading-relaxed font-mono text-slate-200">
                  {JSON.stringify(
                    {
                      name: problem.name,
                      event_config: problem.event_config,
                      constraints: problem.constraints,
                      weights: problem.weights,
                      guests: problem.guests.slice(0, 100),
                      tables: problem.tables.slice(0, 50),
                      relationships: (problem.relationships || []).slice(0, 100),
                    },
                    null,
                    2
                  )}
                </pre>
              </div>
            )}
          </div>
        </>
      )}
    </section>
  )
}
