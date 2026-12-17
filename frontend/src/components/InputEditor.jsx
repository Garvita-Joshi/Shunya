import { useState } from 'react'
import { ChevronDown, ChevronRight, Plus, Trash2 } from 'lucide-react'

function parseConflictInput(value) {
  return value
    .split(',')
    .map((s) => parseInt(s.trim(), 10))
    .filter((n) => !Number.isNaN(n))
}

export default function InputEditor({
  problem,
  onChangeProblem,
  onResizeProblem,
}) {
  const [activeTab, setActiveTab] = useState('guests')
  const [showJson, setShowJson] = useState(false)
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
  }

  const updateGuest = (index, patch) => {
    const nextGuests = problem.guests.map((g, i) => (i === index ? { ...g, ...patch } : g))
    onChangeProblem({ ...problem, guests: nextGuests })
  }

  const addGuest = () => {
    const nextId = Math.max(100, ...problem.guests.map((g) => g.id)) + 1
    onChangeProblem({
      ...problem,
      guests: [
        ...problem.guests,
        {
          id: nextId,
          name: `Guest ${problem.guests.length + 1}`,
          family_id: null,
          elderly: false,
          wheelchair: false,
          conflicts: [],
        },
      ],
    })
  }

  const removeGuest = (index) => {
    const targetId = problem.guests[index]?.id
    const nextGuests = problem.guests
      .filter((_, i) => i !== index)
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
    const nextId = Math.max(0, ...problem.tables.map((t) => t.id)) + 1
    onChangeProblem({
      ...problem,
      tables: [
        ...problem.tables,
        {
          id: nextId,
          capacity: quickTableCap || 5,
          near_heater: false,
          accessible: false,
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
      guestCount: Math.max(1, Math.min(60, Number(quickGuestCount) || 1)),
      tableCount: Math.max(1, Math.min(20, Number(quickTableCount) || 1)),
      tableCapacity: Math.max(1, Math.min(20, Number(quickTableCap) || 1)),
    })
  }

  const totalSeats = problem.tables.reduce((sum, t) => sum + Number(t.capacity || 0), 0)

  return (
    <section className="rounded-lg border border-zinc-200 bg-white">
      <div className="border-b border-zinc-200 px-5 py-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900">Input Configuration</h2>
          <p className="text-xs text-zinc-500 mt-0.5">
            Configure dimensions, edit individual guests or tables, or inspect the raw JSON payload.
          </p>
        </div>
        <div className="flex items-center gap-4 text-xs text-zinc-600 font-mono">
          <span>Guests: <strong className="text-zinc-900">{problem.guests.length}</strong></span>
          <span>Tables: <strong className="text-zinc-900">{problem.tables.length}</strong></span>
          <span>
            Seats:{' '}
            <strong className={totalSeats < problem.guests.length ? 'text-red-600' : 'text-zinc-900'}>
              {totalSeats}
            </strong>
          </span>
        </div>
      </div>

      {/* Quick Dimension Controls */}
      <form
        onSubmit={handleApplyDimensions}
        className="border-b border-zinc-200 bg-zinc-50/70 px-5 py-3 flex flex-wrap items-end gap-4"
      >
        <div>
          <label className="block text-[11px] font-medium text-zinc-600 mb-1">
            Number of guests
          </label>
          <input
            type="number"
            min="1"
            max="60"
            value={quickGuestCount}
            onChange={(e) => setQuickGuestCount(e.target.value)}
            className="w-28 rounded-md border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-mono text-zinc-900 focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-[11px] font-medium text-zinc-600 mb-1">
            Number of tables
          </label>
          <input
            type="number"
            min="1"
            max="20"
            value={quickTableCount}
            onChange={(e) => setQuickTableCount(e.target.value)}
            className="w-28 rounded-md border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-mono text-zinc-900 focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-[11px] font-medium text-zinc-600 mb-1">
            Capacity per table
          </label>
          <input
            type="number"
            min="1"
            max="20"
            value={quickTableCap}
            onChange={(e) => setQuickTableCap(e.target.value)}
            className="w-28 rounded-md border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-mono text-zinc-900 focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <button
          type="submit"
          className="rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900 transition"
        >
          Apply dimensions
        </button>
      </form>

      {/* Tabs: Guests / Tables */}
      <div className="border-b border-zinc-200 px-5 flex items-center justify-between">
        <div className="flex gap-5">
          <button
            type="button"
            onClick={() => setActiveTab('guests')}
            className={`py-2.5 text-xs font-medium border-b-2 transition ${
              activeTab === 'guests'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-zinc-500 hover:text-zinc-900'
            }`}
          >
            Guest List ({problem.guests.length})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('tables')}
            className={`py-2.5 text-xs font-medium border-b-2 transition ${
              activeTab === 'tables'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-zinc-500 hover:text-zinc-900'
            }`}
          >
            Table List ({problem.tables.length})
          </button>
        </div>

        <button
          type="button"
          onClick={activeTab === 'guests' ? addGuest : addTable}
          className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
        >
          <Plus className="h-3.5 w-3.5" />
          {activeTab === 'guests' ? 'Add guest' : 'Add table'}
        </button>
      </div>

      {/* Editable Guest Table */}
      {activeTab === 'guests' && (
        <div className="overflow-x-auto max-h-72 overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-zinc-50 text-zinc-500 border-b border-zinc-200">
              <tr>
                <th className="px-4 py-2 font-medium w-20">ID</th>
                <th className="px-3 py-2 font-medium">Name</th>
                <th className="px-3 py-2 font-medium w-24">Family ID</th>
                <th className="px-3 py-2 font-medium text-center w-20">Elderly</th>
                <th className="px-3 py-2 font-medium text-center w-24">Wheelchair</th>
                <th className="px-3 py-2 font-medium w-36">Conflicts (IDs)</th>
                <th className="px-3 py-2 font-medium w-10"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {problem.guests.map((g, idx) => (
                <tr key={g.id} className="hover:bg-zinc-50/70">
                  <td className="px-4 py-1.5 font-mono text-zinc-600">{g.id}</td>
                  <td className="px-3 py-1.5">
                    <input
                      type="text"
                      value={g.name}
                      onChange={(e) => updateGuest(idx, { name: e.target.value })}
                      className="w-full rounded border border-transparent hover:border-zinc-200 focus:border-indigo-500 bg-transparent focus:bg-white px-1.5 py-1 text-zinc-900 focus:outline-none"
                    />
                  </td>
                  <td className="px-3 py-1.5">
                    <input
                      type="text"
                      placeholder="—"
                      value={g.family_id || ''}
                      onChange={(e) =>
                        updateGuest(idx, { family_id: e.target.value.trim() || null })
                      }
                      className="w-full rounded border border-transparent hover:border-zinc-200 focus:border-indigo-500 bg-transparent focus:bg-white px-1.5 py-1 font-mono text-zinc-700 focus:outline-none"
                    />
                  </td>
                  <td className="px-3 py-1.5 text-center">
                    <input
                      type="checkbox"
                      checked={Boolean(g.elderly)}
                      onChange={(e) => updateGuest(idx, { elderly: e.target.checked })}
                      className="h-3.5 w-3.5 accent-indigo-600 rounded"
                    />
                  </td>
                  <td className="px-3 py-1.5 text-center">
                    <input
                      type="checkbox"
                      checked={Boolean(g.wheelchair)}
                      onChange={(e) => updateGuest(idx, { wheelchair: e.target.checked })}
                      className="h-3.5 w-3.5 accent-indigo-600 rounded"
                    />
                  </td>
                  <td className="px-3 py-1.5">
                    <input
                      type="text"
                      placeholder="e.g. 102, 105"
                      defaultValue={(g.conflicts || []).join(', ')}
                      key={`${g.id}-${(g.conflicts || []).join(',')}`}
                      onBlur={(e) =>
                        updateGuest(idx, { conflicts: parseConflictInput(e.target.value) })
                      }
                      className="w-full rounded border border-transparent hover:border-zinc-200 focus:border-indigo-500 bg-transparent focus:bg-white px-1.5 py-1 font-mono text-zinc-700 focus:outline-none"
                    />
                  </td>
                  <td className="px-3 py-1.5 text-right">
                    <button
                      type="button"
                      onClick={() => removeGuest(idx)}
                      title="Remove guest"
                      className="text-zinc-400 hover:text-red-600 p-1"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Editable Table List */}
      {activeTab === 'tables' && (
        <div className="overflow-x-auto max-h-72 overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-zinc-50 text-zinc-500 border-b border-zinc-200">
              <tr>
                <th className="px-4 py-2 font-medium w-24">Table ID</th>
                <th className="px-3 py-2 font-medium w-32">Capacity</th>
                <th className="px-3 py-2 font-medium text-center w-36">Near Heater</th>
                <th className="px-3 py-2 font-medium text-center w-36">Accessible</th>
                <th className="px-3 py-2 font-medium"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {problem.tables.map((t, idx) => (
                <tr key={t.id} className="hover:bg-zinc-50/70">
                  <td className="px-4 py-2 font-mono font-medium text-zinc-800">T{t.id}</td>
                  <td className="px-3 py-1.5">
                    <input
                      type="number"
                      min="0"
                      max="30"
                      value={t.capacity}
                      onChange={(e) =>
                        updateTable(idx, { capacity: Math.max(0, Number(e.target.value) || 0) })
                      }
                      className="w-20 rounded border border-zinc-200 bg-white px-2 py-1 font-mono text-zinc-900 focus:border-indigo-500 focus:outline-none"
                    />
                  </td>
                  <td className="px-3 py-1.5 text-center">
                    <input
                      type="checkbox"
                      checked={Boolean(t.near_heater)}
                      onChange={(e) => updateTable(idx, { near_heater: e.target.checked })}
                      className="h-3.5 w-3.5 accent-indigo-600 rounded"
                    />
                  </td>
                  <td className="px-3 py-1.5 text-center">
                    <input
                      type="checkbox"
                      checked={Boolean(t.accessible)}
                      onChange={(e) => updateTable(idx, { accessible: e.target.checked })}
                      className="h-3.5 w-3.5 accent-indigo-600 rounded"
                    />
                  </td>
                  <td className="px-3 py-1.5 text-right">
                    <button
                      type="button"
                      onClick={() => removeTable(idx)}
                      title="Remove table"
                      className="text-zinc-400 hover:text-red-600 p-1"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Collapsible JSON Inspector */}
      <div className="border-t border-zinc-200">
        <button
          type="button"
          onClick={() => setShowJson((v) => !v)}
          className="w-full px-5 py-2.5 flex items-center justify-between text-xs font-medium text-zinc-600 hover:bg-zinc-50 transition"
        >
          <span className="inline-flex items-center gap-1.5">
            {showJson ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
            Inspect Underlying Guest &amp; Table JSON
          </span>
          <span className="font-mono text-[11px] text-zinc-400">
            {showJson ? 'Hide' : 'Expand'}
          </span>
        </button>

        {showJson && (
          <div className="border-t border-zinc-200 bg-zinc-950 p-4 overflow-x-auto max-h-80 overflow-y-auto">
            <pre className="text-[11px] leading-relaxed font-mono text-zinc-200">
              {JSON.stringify(
                {
                  guests: problem.guests,
                  tables: problem.tables,
                },
                null,
                2
              )}
            </pre>
          </div>
        )}
      </div>
    </section>
  )
}
