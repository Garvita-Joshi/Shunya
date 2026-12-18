import { useEffect, useState } from 'react'
import {
  Calendar,
  CheckCircle2,
  Heart,
  LifeBuoy,
  MapPin,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Users,
} from 'lucide-react'
import SeatingCanvas from '../components/SeatingCanvas'
import ValidationPanel from '../components/ValidationPanel'
import {
  coupleAddGuest,
  coupleDeleteGuest,
  coupleUpdateGuest,
  fetchCoupleWedding,
  solveWeddingSeating,
} from './platformApi'

export default function CoupleDashboard({
  initialSection = 'overview',
  onOpenSupport,
  onWeddingLoaded,
}) {
  const [section, setSection] = useState(initialSection) // 'overview' | 'seating'
  const [data, setData] = useState(null)
  const [greedyResult, setGreedyResult] = useState(null)
  const [cpsatResult, setCpsatResult] = useState(null)
  const [activeView, setActiveView] = useState('cpsat')
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [solving, setSolving] = useState(false)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)

  const [newGuest, setNewGuest] = useState({
    name: '',
    family_id: '',
    grandparent: false,
    elderly: false,
    wheelchair: false,
    prefers_warm: true,
    vip: false,
    conflicts: '',
  })

  useEffect(() => {
    setSection(initialSection)
  }, [initialSection])

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchCoupleWedding()
      setData(res)
      if (onWeddingLoaded && res.wedding) onWeddingLoaded([res.wedding])
      if (res.assignments && Object.keys(res.assignments).length > 0) {
        setCpsatResult({
          solver_name: 'CP-SAT',
          status: res.wedding?.solver_summary?.status || 'OPTIMAL',
          feasible: true,
          assignments: res.assignments,
          allocated_count: Object.keys(res.assignments).length,
          unallocated_guest_ids: [],
          validation: res.validation,
        })
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const parseConflicts = (str) =>
    String(str || '')
      .split(/[,\s;]+/)
      .map((x) => parseInt(x.trim(), 10))
      .filter((n) => !Number.isNaN(n))

  const handleAddGuest = async (e) => {
    e.preventDefault()
    if (!data?.wedding || !newGuest.name.trim()) return
    setError(null)
    try {
      const res = await coupleAddGuest(data.wedding.id, {
        ...newGuest,
        family_id: newGuest.family_id.trim() || null,
        conflicts: parseConflicts(newGuest.conflicts),
      })
      setData((prev) => ({ ...prev, problem: res.problem }))
      setNewGuest({
        name: '',
        family_id: '',
        grandparent: false,
        elderly: false,
        wheelchair: false,
        prefers_warm: true,
        vip: false,
        conflicts: '',
      })
      setNotice('Relative added! Click "Re-Optimise Seating Plan" to seat them with CP-SAT.')
    } catch (err) {
      setError(err.message)
    }
  }

  const handleUpdateGuest = async (guestId, patch) => {
    if (!data?.wedding) return
    setError(null)
    try {
      const res = await coupleUpdateGuest(data.wedding.id, guestId, patch)
      setData((prev) => ({ ...prev, problem: res.problem }))
    } catch (err) {
      setError(err.message)
    }
  }

  const handleDeleteGuest = async (guestId) => {
    if (!data?.wedding) return
    setError(null)
    try {
      const res = await coupleDeleteGuest(data.wedding.id, guestId)
      setData((prev) => ({ ...prev, problem: res.problem }))
      setNotice('Removed guest from roster.')
    } catch (err) {
      setError(err.message)
    }
  }

  const handleSolve = async () => {
    if (!data?.wedding) return
    setSolving(true)
    setError(null)
    try {
      const res = await solveWeddingSeating(data.wedding.id, { mode: 'weighted', timeLimitSeconds: 6.0 })
      setData((prev) => ({
        ...prev,
        problem: res.problem,
        assignments: res.assignments,
        validation: res.cpsat?.validation,
        wedding: {
          ...prev.wedding,
          allocated_count: res.summary?.allocated_count ?? prev.wedding.allocated_count,
          guest_count: res.summary?.total_guests ?? prev.wedding.guest_count,
          solver_summary: res.summary,
        },
      }))
      setGreedyResult(res.greedy)
      setCpsatResult(res.cpsat)
      setActiveView('cpsat')
      setNotice(
        `CP-SAT ${res.summary.status}: ${res.summary.allocated_count}/${res.summary.total_guests} guests seated (${res.summary.family_splits} family splits, ${res.summary.solve_time_ms} ms).`
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setSolving(false)
    }
  }

  if (loading && !data) {
    return (
      <div className="jaipur-card rounded-2xl p-10 text-center text-xs text-[#7c5647]">
        Loading Your Royal Wedding Dashboard...
      </div>
    )
  }

  const wedding = data?.wedding
  const problem = data?.problem
  const guests = (problem?.guests || []).filter((g) => !g.cancelled)
  const filteredGuests = guests.filter((g) => {
    const q = search.trim().toLowerCase()
    if (!q) return true
    return (
      String(g.id).includes(q) ||
      (g.name || '').toLowerCase().includes(q) ||
      (g.family_id || '').toLowerCase().includes(q)
    )
  })

  return (
    <div className="space-y-6">
      {/* Couple Wedding Progress Hero */}
      {wedding && (
        <section className="jaipur-card rounded-2xl overflow-hidden">
          <div className="jaipur-card-header px-5 py-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-[#9f1d45] via-[#db2777] to-[#d97706] text-white flex items-center justify-center shadow-sm">
                <Heart className="h-5 w-5" />
              </div>
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-[#9f1d45]">
                  Personal Bride &amp; Groom Dashboard &middot; {wedding.organisation_name}
                </div>
                <h2 className="font-royal text-2xl font-bold text-[#7a1837] leading-tight">
                  {wedding.title}
                </h2>
                <div className="text-xs text-[#7c5647] flex flex-wrap gap-3 mt-0.5">
                  <span className="font-semibold text-[#3b1521]">{wedding.couple_names}</span>
                  <span className="inline-flex items-center gap-1"><Calendar className="h-3 w-3" /> {wedding.start_date} → {wedding.end_date}</span>
                  <span className="inline-flex items-center gap-1"><MapPin className="h-3 w-3" /> {wedding.venue}</span>
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-xl border border-[#dfbda7] bg-[#f7e7da]/80 p-1 text-xs">
                <button
                  type="button"
                  onClick={() => setSection('overview')}
                  className={`rounded-lg px-3 py-1.5 font-semibold cursor-pointer ${
                    section === 'overview' ? 'bg-[#9f1d45] text-white' : 'text-[#6c4134]'
                  }`}
                >
                  Guests &amp; Preferences
                </button>
                <button
                  type="button"
                  onClick={() => setSection('seating')}
                  className={`rounded-lg px-3 py-1.5 font-semibold cursor-pointer ${
                    section === 'seating' ? 'bg-[#9f1d45] text-white' : 'text-[#6c4134]'
                  }`}
                >
                  Seating Plan
                </button>
              </div>

              <button
                type="button"
                disabled={solving}
                onClick={handleSolve}
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-4 py-2 text-xs font-bold text-[#fffaf2] shadow-sm hover:brightness-105 disabled:opacity-50 cursor-pointer"
              >
                <Sparkles className="h-3.5 w-3.5 text-[#fde68a]" />
                {solving ? 'Optimising...' : 'Re-Optimise Seating Plan'}
              </button>

              {onOpenSupport && (
                <button
                  type="button"
                  onClick={onOpenSupport}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#e5a3ba] bg-[#fdf0f5] px-3.5 py-2 text-xs font-semibold text-[#9f1d45] hover:bg-[#9f1d45] hover:text-white transition cursor-pointer"
                >
                  <LifeBuoy className="h-3.5 w-3.5" /> Request Change
                </button>
              )}
            </div>
          </div>

          {/* Progress & Functions Strip */}
          <div className="p-4 sm:p-5 bg-[#fffaf4]/70 grid grid-cols-1 lg:grid-cols-12 gap-4 items-center">
            <div className="lg:col-span-5 space-y-1.5">
              <div className="flex justify-between text-xs font-bold text-[#5c2635]">
                <span>Wedding Preparation Progress</span>
                <span className="font-mono text-[#9f1d45]">{wedding.progress_pct}%</span>
              </div>
              <div className="h-2.5 rounded-full bg-[#f0dfd2] overflow-hidden">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-[#9f1d45] to-[#d97706]"
                  style={{ width: `${wedding.progress_pct}%` }}
                />
              </div>
              <div className="text-[11px] text-[#7c5647]">
                {wedding.allocated_count}/{guests.length} relatives seated across {wedding.table_count} banquet tables ·{' '}
                <strong className="text-[#047857]">
                  {wedding.solver_summary?.family_splits ?? 0} family splits
                </strong>
              </div>
            </div>

            <div className="lg:col-span-7 flex flex-wrap gap-2">
              {(data?.functions || []).map((fn) => (
                <div key={fn.id} className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3 py-2 text-[11px]">
                  <div className="font-bold text-[#3b1521]">{fn.name}</div>
                  <div className="font-mono text-[10px] text-[#8a5a48]">{fn.event_date} · {fn.start_time}</div>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      {error && <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-xs text-red-800">{error}</div>}
      {notice && (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" /> {notice}
        </div>
      )}

      {section === 'overview' && problem && (
        <div className="space-y-5">
          {/* Add Relative Form */}
          <form onSubmit={handleAddGuest} className="jaipur-card rounded-2xl p-5 space-y-3 text-xs">
            <h3 className="text-sm font-bold text-[#7a1837] flex items-center gap-1.5">
              <Plus className="h-4 w-4 text-[#9f1d45]" /> Add Relative / Guest &amp; Seating Preferences
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-5 gap-2.5">
              <input
                type="text"
                required
                placeholder="Guest Full Name"
                value={newGuest.name}
                onChange={(e) => setNewGuest({ ...newGuest, name: e.target.value })}
                className="sm:col-span-2 rounded-lg border border-[#dfbfa8] bg-white px-3 py-2"
              />
              <input
                type="text"
                placeholder="Family ID (e.g. F01)"
                value={newGuest.family_id}
                onChange={(e) => setNewGuest({ ...newGuest, family_id: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-3 py-2 font-mono"
              />
              <input
                type="text"
                placeholder="Conflict IDs (e.g. 115)"
                value={newGuest.conflicts}
                onChange={(e) => setNewGuest({ ...newGuest, conflicts: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-3 py-2 font-mono"
              />
              <button
                type="submit"
                className="rounded-lg bg-[#9f1d45] px-4 py-2 font-bold text-white hover:bg-[#7a1837] cursor-pointer"
              >
                + Add Guest
              </button>
            </div>
            <div className="flex flex-wrap items-center gap-4 text-[11px] text-[#5c2635]">
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={newGuest.grandparent}
                  onChange={(e) => setNewGuest({ ...newGuest, grandparent: e.target.checked })}
                  className="accent-[#9f1d45]"
                />
                Grandparent (Guaranteed Warm &amp; Draught-Free)
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={newGuest.elderly}
                  onChange={(e) => setNewGuest({ ...newGuest, elderly: e.target.checked })}
                  className="accent-[#d97706]"
                />
                Elderly Comfort
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={newGuest.wheelchair}
                  onChange={(e) => setNewGuest({ ...newGuest, wheelchair: e.target.checked })}
                  className="accent-[#1f2a68]"
                />
                Wheelchair Accessible (2 seat-units)
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={newGuest.prefers_warm}
                  onChange={(e) => setNewGuest({ ...newGuest, prefers_warm: e.target.checked })}
                  className="accent-[#c96228]"
                />
                Prefers Warm Table
              </label>
            </div>
          </form>

          {/* Manage Relatives & Seating Preferences Table */}
          <section className="jaipur-card rounded-2xl overflow-hidden">
            <div className="jaipur-card-header px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Users className="h-4 w-4 text-[#9f1d45]" />
                <h3 className="text-sm font-bold text-[#7a1837]">
                  Guest List &amp; Seating Preferences ({guests.length})
                </h3>
              </div>
              <div className="relative">
                <Search className="h-3.5 w-3.5 text-[#8a5a48] absolute left-2.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  placeholder="Search guest or family..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="rounded-lg border border-[#dfbfa8] bg-white pl-8 pr-3 py-1.5 text-xs"
                />
              </div>
            </div>

            <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-[#fffaf4] text-[#7c5647] border-b border-[#efdccb]">
                  <tr>
                    <th className="px-4 py-2 font-semibold">ID</th>
                    <th className="px-3 py-2 font-semibold">Guest Name</th>
                    <th className="px-3 py-2 font-semibold">Family</th>
                    <th className="px-2 py-2 font-semibold text-center">Table</th>
                    <th className="px-2 py-2 font-semibold text-center">Grandparent</th>
                    <th className="px-2 py-2 font-semibold text-center">Elderly</th>
                    <th className="px-2 py-2 font-semibold text-center">Wheelchair</th>
                    <th className="px-3 py-2 font-semibold">Conflicts (IDs)</th>
                    <th className="px-2 py-2 font-semibold"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#f2e2d4] bg-white/85">
                  {filteredGuests.map((g) => (
                    <tr key={g.id} className="hover:bg-[#fff8f1]">
                      <td className="px-4 py-2 font-mono text-[#8a5a48]">#{g.id}</td>
                      <td className="px-3 py-2 font-semibold text-[#3b1521]">{g.name}</td>
                      <td className="px-3 py-2">
                        <input
                          type="text"
                          defaultValue={g.family_id || ''}
                          key={`${g.id}-${g.family_id || ''}`}
                          onBlur={(e) => handleUpdateGuest(g.id, { family_id: e.target.value })}
                          placeholder="—"
                          className="w-16 rounded border border-transparent hover:border-[#dfbfa8] focus:border-[#9f1d45] px-1.5 py-0.5 font-mono text-[#1f2a68]"
                        />
                      </td>
                      <td className="px-2 py-2 text-center font-mono font-bold text-[#047857]">
                        {data?.assignments?.[String(g.id)] ? `T${data.assignments[String(g.id)]}` : '—'}
                      </td>
                      <td className="px-2 py-2 text-center">
                        <input
                          type="checkbox"
                          checked={Boolean(g.grandparent)}
                          onChange={(e) => handleUpdateGuest(g.id, { grandparent: e.target.checked })}
                          className="accent-[#9f1d45] cursor-pointer"
                        />
                      </td>
                      <td className="px-2 py-2 text-center">
                        <input
                          type="checkbox"
                          checked={Boolean(g.elderly)}
                          onChange={(e) => handleUpdateGuest(g.id, { elderly: e.target.checked })}
                          className="accent-[#d97706] cursor-pointer"
                        />
                      </td>
                      <td className="px-2 py-2 text-center">
                        <input
                          type="checkbox"
                          checked={Boolean(g.wheelchair)}
                          onChange={(e) => handleUpdateGuest(g.id, { wheelchair: e.target.checked })}
                          className="accent-[#1f2a68] cursor-pointer"
                        />
                      </td>
                      <td className="px-3 py-2">
                        <input
                          type="text"
                          defaultValue={(g.conflicts || []).join(', ')}
                          key={`${g.id}-c-${(g.conflicts || []).join(',')}`}
                          onBlur={(e) =>
                            handleUpdateGuest(g.id, { conflicts: parseConflicts(e.target.value) })
                          }
                          placeholder="None"
                          className="w-24 rounded border border-transparent hover:border-[#dfbfa8] focus:border-[#9f1d45] px-1.5 py-0.5 font-mono text-[#b91c1c]"
                        />
                      </td>
                      <td className="px-2 py-2 text-right">
                        <button
                          type="button"
                          onClick={() => handleDeleteGuest(g.id)}
                          className="text-[#8a5a48] hover:text-red-600 p-1 cursor-pointer"
                          title="Remove guest"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {/* Reused SeatingCanvas + ValidationPanel directly for the Couple's wedding */}
      {section === 'seating' && problem && (
        <div className="space-y-6">
          <div className="flex justify-end">
            <button
              type="button"
              disabled={solving}
              onClick={handleSolve}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c96228] px-4 py-2 text-xs font-bold text-white shadow-sm cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${solving ? 'animate-spin' : ''}`} />
              Re-Run OR-Tools CP-SAT &amp; Greedy
            </button>
          </div>
          <SeatingCanvas
            problem={problem}
            greedy={greedyResult}
            cpsat={cpsatResult}
            activeView={activeView}
            onSelectView={setActiveView}
          />
          <ValidationPanel greedy={greedyResult} cpsat={cpsatResult} activeView={activeView} />
        </div>
      )}
    </div>
  )
}
