import { useEffect, useState } from 'react'
import {
  Building2,
  Calendar,
  Clock,
  Crown,
  MapPin,
  Plus,
  Sparkles,
  Trash2,
  UserPlus,
  Users,
} from 'lucide-react'
import {
  fetchOrgCalendar,
  fetchOrgOverview,
  orgAddFunction,
  orgCreateAssignment,
  orgCreateEmployee,
  orgCreateWedding,
  orgDeleteAssignment,
  orgUpdateWedding,
} from './platformApi'

const STATUS_BADGE = {
  ongoing: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  upcoming: 'bg-amber-100 text-amber-800 border-amber-200',
  completed: 'bg-slate-100 text-slate-700 border-slate-200',
}

export default function OrganisationDashboard({
  initialTab = 'weddings',
  onOpenWeddingInStudio,
}) {
  const [tab, setTab] = useState(initialTab) // 'weddings' | 'calendar' | 'employees'
  const [overview, setOverview] = useState(null)
  const [calendarEvents, setCalendarEvents] = useState([])
  const [statusFilter, setStatusFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)

  const [showNewWedding, setShowNewWedding] = useState(false)
  const [newWedding, setNewWedding] = useState({
    title: '',
    couple_names: '',
    city: 'Jaipur',
    venue: 'City Palace Lawns, Jaipur',
    start_date: '2027-02-14',
    end_date: '2027-02-16',
    status: 'upcoming',
    guest_count: 30,
    table_count: 4,
    table_capacity: 10,
  })

  const [newFunc, setNewFunc] = useState({
    wedding_id: '',
    name: '',
    event_date: '2026-12-20',
    start_time: '19:00',
    end_time: '23:00',
    venue: '',
    notes: '',
  })

  const [newEmp, setNewEmp] = useState({ full_name: '', email: '', phone: '', password: 'Emp@123' })
  const [newAssign, setNewAssign] = useState({
    wedding_id: '',
    function_id: '',
    employee_user_id: '',
    assignment_role: 'member',
    responsibility: '',
    schedule_notes: '',
  })

  useEffect(() => {
    setTab(initialTab)
  }, [initialTab])

  const loadAll = async () => {
    setLoading(true)
    setError(null)
    try {
      const [ov, cal] = await Promise.all([fetchOrgOverview(), fetchOrgCalendar()])
      setOverview(ov)
      setCalendarEvents(cal.calendar_events || [])
      if (ov.weddings?.length) {
        setNewFunc((p) => ({ ...p, wedding_id: p.wedding_id || ov.weddings[0].id }))
        setNewAssign((p) => ({ ...p, wedding_id: p.wedding_id || ov.weddings[0].id }))
      }
      if (ov.employees?.length) {
        setNewAssign((p) => ({ ...p, employee_user_id: p.employee_user_id || ov.employees[0].id }))
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAll()
  }, [])

  const handleCreateWedding = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      await orgCreateWedding({
        ...newWedding,
        guest_count: Number(newWedding.guest_count) || 24,
        table_count: Number(newWedding.table_count) || 3,
        table_capacity: Number(newWedding.table_capacity) || 10,
      })
      setShowNewWedding(false)
      setNewWedding((p) => ({ ...p, title: '', couple_names: '' }))
      setNotice('New wedding created and initial CP-SAT seating plan solved!')
      loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleWeddingStatusChange = async (wid, nextStatus) => {
    setError(null)
    try {
      await orgUpdateWedding(wid, {
        status: nextStatus,
        progress_pct: nextStatus === 'completed' ? 100 : nextStatus === 'ongoing' ? 70 : 30,
      })
      setNotice('Updated wedding status.')
      loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleAddFunction = async (e) => {
    e.preventDefault()
    if (!newFunc.wedding_id || !newFunc.name.trim()) return
    setError(null)
    try {
      await orgAddFunction(Number(newFunc.wedding_id), {
        name: newFunc.name,
        event_date: newFunc.event_date,
        start_time: newFunc.start_time,
        end_time: newFunc.end_time,
        venue: newFunc.venue || 'Main Palace Hall',
        notes: newFunc.notes,
      })
      setNewFunc((p) => ({ ...p, name: '', venue: '', notes: '' }))
      setNotice('Added function to central wedding calendar.')
      loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleCreateEmployee = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      await orgCreateEmployee(newEmp)
      setNewEmp({ full_name: '', email: '', phone: '', password: 'Emp@123' })
      setNotice('New employee added to organisation.')
      loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleCreateAssignment = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      await orgCreateAssignment({
        wedding_id: Number(newAssign.wedding_id),
        function_id: newAssign.function_id ? Number(newAssign.function_id) : null,
        employee_user_id: Number(newAssign.employee_user_id),
        assignment_role: newAssign.assignment_role,
        responsibility: newAssign.responsibility,
        schedule_notes: newAssign.schedule_notes,
      })
      setNewAssign((p) => ({ ...p, responsibility: '', schedule_notes: '' }))
      setNotice('Assigned employee and sent notification.')
      loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleDeleteAssignment = async (aid) => {
    setError(null)
    try {
      await orgDeleteAssignment(aid)
      loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading && !overview) {
    return (
      <div className="jaipur-card rounded-2xl p-10 text-center text-xs text-[#7c5647]">
        Loading Organisation Wedding Hub &amp; Central Calendar...
      </div>
    )
  }

  const org = overview?.organisation
  const sum = overview?.summary || {}
  const weddings = (overview?.weddings || []).filter(
    (w) => statusFilter === 'all' || w.status === statusFilter
  )

  return (
    <div className="space-y-6">
      {/* Organisation Hero + Sub-Nav */}
      <section className="jaipur-card rounded-2xl overflow-hidden">
        <div className="jaipur-card-header px-5 py-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#9f1d45] to-[#d97706] text-white flex items-center justify-center shadow-sm">
              <Building2 className="h-5 w-5" />
            </div>
            <div>
              <h2 className="font-royal text-2xl font-bold text-[#7a1837] leading-tight">
                {org?.name || 'Organisation Hub'}
              </h2>
              <p className="text-xs text-[#7c5647]">
                {org?.city} &middot; {org?.plan} &middot; Manage weddings, central calendar &amp; staff responsibilities
              </p>
            </div>
          </div>

          <div className="inline-flex rounded-xl border border-[#dfbda7] bg-[#f7e7da]/80 p-1 text-xs">
            {[
              { id: 'weddings', label: 'Weddings' },
              { id: 'calendar', label: 'Central Calendar' },
              { id: 'employees', label: 'Employees & Assignments' },
            ].map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={`rounded-lg px-3.5 py-1.5 font-semibold transition cursor-pointer ${
                  tab === item.id
                    ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                    : 'text-[#6c4134] hover:text-[#7a1837]'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div className="p-4 sm:p-5 grid grid-cols-2 sm:grid-cols-5 gap-2.5 bg-[#fffaf4]/70">
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-[#8a5a48]">Total Weddings</div>
            <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">{sum.total_weddings ?? 0}</div>
          </div>
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-emerald-800">Ongoing</div>
            <div className="mt-1 font-mono text-lg font-bold text-emerald-900">{sum.ongoing ?? 0}</div>
          </div>
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-amber-800">Upcoming</div>
            <div className="mt-1 font-mono text-lg font-bold text-amber-900">{sum.upcoming ?? 0}</div>
          </div>
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-[#8a5a48]">Completed</div>
            <div className="mt-1 font-mono text-lg font-bold text-[#5c2635]">{sum.completed ?? 0}</div>
          </div>
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-[#8a5a48]">Team Employees</div>
            <div className="mt-1 font-mono text-lg font-bold text-[#0f766e]">{sum.employee_count ?? 0}</div>
          </div>
        </div>
      </section>

      {error && <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-xs text-red-800">{error}</div>}
      {notice && <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">{notice}</div>}

      {/* TAB 1: WEDDINGS */}
      {tab === 'weddings' && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex rounded-xl border border-[#dfbfa8] bg-white/90 p-1 text-xs">
              {['all', 'ongoing', 'upcoming', 'completed'].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStatusFilter(st)}
                  className={`rounded-lg px-3 py-1 font-semibold capitalize cursor-pointer ${
                    statusFilter === st ? 'bg-[#9f1d45] text-white' : 'text-[#6c4134] hover:text-[#9f1d45]'
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => setShowNewWedding((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-4 py-2 text-xs font-bold text-[#fffaf2] shadow-sm cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" /> {showNewWedding ? 'Close' : 'New Wedding'}
            </button>
          </div>

          {showNewWedding && (
            <form onSubmit={handleCreateWedding} className="jaipur-card rounded-2xl p-5 space-y-3 text-xs">
              <h3 className="text-sm font-bold text-[#7a1837]">Create Wedding &amp; Generate Initial CP-SAT Plan</h3>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <input
                  type="text"
                  required
                  placeholder="Wedding Title"
                  value={newWedding.title}
                  onChange={(e) => setNewWedding({ ...newWedding, title: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-3 py-2"
                />
                <input
                  type="text"
                  required
                  placeholder="Couple Names (e.g. Riya & Arjun)"
                  value={newWedding.couple_names}
                  onChange={(e) => setNewWedding({ ...newWedding, couple_names: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-3 py-2"
                />
                <input
                  type="text"
                  required
                  placeholder="Venue"
                  value={newWedding.venue}
                  onChange={(e) => setNewWedding({ ...newWedding, venue: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-3 py-2"
                />
                <input
                  type="date"
                  required
                  value={newWedding.start_date}
                  onChange={(e) => setNewWedding({ ...newWedding, start_date: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-3 py-2 font-mono"
                />
                <input
                  type="date"
                  required
                  value={newWedding.end_date}
                  onChange={(e) => setNewWedding({ ...newWedding, end_date: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-3 py-2 font-mono"
                />
                <div className="grid grid-cols-3 gap-1.5">
                  <input
                    type="number"
                    min="4"
                    max="400"
                    title="Guests"
                    value={newWedding.guest_count}
                    onChange={(e) => setNewWedding({ ...newWedding, guest_count: e.target.value })}
                    className="rounded-lg border border-[#dfbfa8] bg-white px-2 py-2 font-mono"
                  />
                  <input
                    type="number"
                    min="1"
                    max="50"
                    title="Tables"
                    value={newWedding.table_count}
                    onChange={(e) => setNewWedding({ ...newWedding, table_count: e.target.value })}
                    className="rounded-lg border border-[#dfbfa8] bg-white px-2 py-2 font-mono"
                  />
                  <input
                    type="number"
                    min="4"
                    max="20"
                    title="Seats per table"
                    value={newWedding.table_capacity}
                    onChange={(e) => setNewWedding({ ...newWedding, table_capacity: e.target.value })}
                    className="rounded-lg border border-[#dfbfa8] bg-white px-2 py-2 font-mono"
                  />
                </div>
              </div>
              <div className="flex justify-end">
                <button
                  type="submit"
                  className="rounded-lg bg-[#9f1d45] px-4 py-2 font-bold text-white hover:bg-[#7a1837] cursor-pointer"
                >
                  Create Wedding &amp; Solve Seating
                </button>
              </div>
            </form>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {weddings.map((w) => (
              <div key={w.id} className="jaipur-card rounded-2xl p-5 flex flex-col justify-between gap-4">
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold uppercase ${STATUS_BADGE[w.status] || ''}`}>
                      {w.status}
                    </span>
                    <select
                      value={w.status}
                      onChange={(e) => handleWeddingStatusChange(w.id, e.target.value)}
                      className="rounded-lg border border-[#dfbfa8] bg-white px-2 py-0.5 text-[11px] font-semibold"
                    >
                      <option value="upcoming">Upcoming</option>
                      <option value="ongoing">Ongoing</option>
                      <option value="completed">Completed</option>
                    </select>
                  </div>
                  <h3 className="font-royal text-xl font-bold text-[#7a1837]">{w.title}</h3>
                  <p className="text-xs font-medium text-[#5c2635]">{w.couple_names}</p>
                  <div className="text-[11px] text-[#7c5647] flex flex-wrap gap-3">
                    <span className="inline-flex items-center gap-1"><Calendar className="h-3 w-3" /> {w.start_date} → {w.end_date}</span>
                    <span className="inline-flex items-center gap-1"><MapPin className="h-3 w-3" /> {w.venue}</span>
                  </div>
                  <div className="pt-1">
                    <div className="flex justify-between text-[10px] font-bold text-[#7c5647] mb-1">
                      <span>Progress · {w.allocated_count}/{w.guest_count} guests seated ({w.table_count} tables)</span>
                      <span className="font-mono">{w.progress_pct}%</span>
                    </div>
                    <div className="h-2 rounded-full bg-[#f0dfd2] overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-[#9f1d45] to-[#d97706]"
                        style={{ width: `${w.progress_pct}%` }}
                      />
                    </div>
                  </div>
                </div>

                {onOpenWeddingInStudio && (
                  <div className="flex flex-wrap gap-2 pt-2 border-t border-[#efdccb]">
                    <button
                      type="button"
                      onClick={() => onOpenWeddingInStudio(w.id, 'event')}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#e5a3ba] bg-[#fdf0f5] px-3 py-2 text-xs font-semibold text-[#9f1d45] hover:bg-[#9f1d45] hover:text-white transition cursor-pointer"
                    >
                      <Sparkles className="h-3.5 w-3.5" /> Open Seating Studio
                    </button>
                    <button
                      type="button"
                      onClick={() => onOpenWeddingInStudio(w.id, 'live')}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#d97706] px-3 py-2 text-xs font-bold text-white hover:bg-[#b45309] transition cursor-pointer"
                    >
                      Live Reallocation
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 2: CENTRAL FUNCTION CALENDAR */}
      {tab === 'calendar' && (
        <div className="space-y-5">
          <form onSubmit={handleAddFunction} className="jaipur-card rounded-2xl p-5 space-y-3 text-xs">
            <h3 className="text-sm font-bold text-[#7a1837] flex items-center gap-1.5">
              <Calendar className="h-4 w-4 text-[#9f1d45]" /> Add Function to Central Wedding Calendar
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-6 gap-2.5">
              <select
                value={newFunc.wedding_id}
                onChange={(e) => setNewFunc({ ...newFunc, wedding_id: e.target.value })}
                className="sm:col-span-2 rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
              >
                {(overview?.weddings || []).map((w) => (
                  <option key={w.id} value={w.id}>{w.title}</option>
                ))}
              </select>
              <input
                type="text"
                required
                placeholder="Function (e.g., Haldi, Sangeet)"
                value={newFunc.name}
                onChange={(e) => setNewFunc({ ...newFunc, name: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
              />
              <input
                type="date"
                required
                value={newFunc.event_date}
                onChange={(e) => setNewFunc({ ...newFunc, event_date: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2 font-mono"
              />
              <input
                type="text"
                required
                placeholder="Venue"
                value={newFunc.venue}
                onChange={(e) => setNewFunc({ ...newFunc, venue: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
              />
              <button
                type="submit"
                className="rounded-lg bg-[#9f1d45] px-3 py-2 font-bold text-white hover:bg-[#7a1837] cursor-pointer"
              >
                + Schedule
              </button>
            </div>
          </form>

          <section className="jaipur-card rounded-2xl overflow-hidden">
            <div className="jaipur-card-header px-5 py-3.5">
              <h3 className="text-sm font-bold text-[#7a1837]">
                Central Organisation Calendar ({calendarEvents.length} Functions)
              </h3>
            </div>
            <div className="divide-y divide-[#efdccb] bg-white/85">
              {calendarEvents.map((ev) => (
                <div key={ev.id} className="p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4 hover:bg-[#fff8f1]">
                  <div className="flex items-start gap-4">
                    <div className="rounded-xl border border-[#e5a3ba] bg-[#fdf0f5] px-3 py-2 text-center shrink-0 min-w-[92px]">
                      <div className="font-mono text-xs font-bold text-[#9f1d45]">{ev.event_date}</div>
                      <div className="font-mono text-[10px] text-[#7c5647] flex items-center justify-center gap-0.5 mt-0.5">
                        <Clock className="h-2.5 w-2.5" /> {ev.start_time}–{ev.end_time}
                      </div>
                    </div>
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-bold text-[#3b1521]">{ev.name}</span>
                        <span className={`rounded-full border px-2 py-0.5 text-[9px] font-bold uppercase ${STATUS_BADGE[ev.wedding_status] || ''}`}>
                          {ev.wedding_status}
                        </span>
                      </div>
                      <div className="text-xs font-semibold text-[#9f1d45] mt-0.5">
                        {ev.wedding_title} &middot; <span className="text-[#6e525b] font-normal">{ev.couple_names}</span>
                      </div>
                      <div className="text-[11px] text-[#7c5647] mt-0.5 flex items-center gap-1">
                        <MapPin className="h-3 w-3" /> {ev.venue} ({ev.city})
                      </div>
                      {ev.notes && <p className="text-[11px] text-[#6e525b] mt-1 italic">{ev.notes}</p>}
                    </div>
                  </div>

                  {/* Assigned Employees & Responsibilities */}
                  <div className="lg:max-w-md space-y-1.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      Assigned Staff &amp; Responsibilities
                    </div>
                    {(ev.assigned_employees || []).length === 0 ? (
                      <span className="text-[11px] text-amber-700 italic">No employees assigned yet</span>
                    ) : (
                      <div className="space-y-1">
                        {ev.assigned_employees.map((st) => (
                          <div
                            key={st.id}
                            className="rounded-lg border border-[#e6cbb8] bg-[#fffaf4] px-2.5 py-1.5 text-[11px]"
                          >
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.2 text-[9px] font-bold uppercase ${
                                  st.assignment_role === 'head'
                                    ? 'bg-[#d97706] text-white'
                                    : 'bg-[#0d9488]/15 text-[#0f766e]'
                                }`}
                              >
                                {st.assignment_role === 'head' && <Crown className="h-2.5 w-2.5" />}
                                {st.assignment_role}
                              </span>
                              <strong className="text-[#3b1521]">{st.employee_name}</strong>
                            </div>
                            <div className="text-[#6e525b] mt-0.5">{st.responsibility}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* TAB 3: EMPLOYEES & ASSIGNMENTS */}
      {tab === 'employees' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <form onSubmit={handleCreateEmployee} className="jaipur-card rounded-2xl p-5 space-y-3 text-xs">
              <h3 className="text-sm font-bold text-[#7a1837] flex items-center gap-1.5">
                <UserPlus className="h-4 w-4 text-[#9f1d45]" /> Add Organisation Employee
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <input
                  type="text"
                  required
                  placeholder="Employee Full Name"
                  value={newEmp.full_name}
                  onChange={(e) => setNewEmp({ ...newEmp, full_name: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
                />
                <input
                  type="email"
                  required
                  placeholder="Work Email"
                  value={newEmp.email}
                  onChange={(e) => setNewEmp({ ...newEmp, email: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
                />
                <input
                  type="text"
                  placeholder="Phone"
                  value={newEmp.phone}
                  onChange={(e) => setNewEmp({ ...newEmp, phone: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-[#9f1d45] px-3 py-2 font-bold text-white hover:bg-[#7a1837] cursor-pointer"
                >
                  + Add Employee
                </button>
              </div>
            </form>

            <form onSubmit={handleCreateAssignment} className="jaipur-card rounded-2xl p-5 space-y-3 text-xs">
              <h3 className="text-sm font-bold text-[#7a1837] flex items-center gap-1.5">
                <Users className="h-4 w-4 text-[#0d9488]" /> Assign Employee to Wedding / Function
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <select
                  value={newAssign.employee_user_id}
                  onChange={(e) => setNewAssign({ ...newAssign, employee_user_id: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-2 py-2"
                >
                  {(overview?.employees || []).map((emp) => (
                    <option key={emp.id} value={emp.id}>{emp.full_name}</option>
                  ))}
                </select>
                <select
                  value={newAssign.wedding_id}
                  onChange={(e) => setNewAssign({ ...newAssign, wedding_id: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-2 py-2"
                >
                  {(overview?.weddings || []).map((w) => (
                    <option key={w.id} value={w.id}>{w.title}</option>
                  ))}
                </select>
                <select
                  value={newAssign.assignment_role}
                  onChange={(e) => setNewAssign({ ...newAssign, assignment_role: e.target.value })}
                  className="rounded-lg border border-[#dfbfa8] bg-white px-2 py-2"
                >
                  <option value="head">Head (Lead)</option>
                  <option value="member">Team Member</option>
                </select>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <input
                  type="text"
                  required
                  placeholder="Responsibility (e.g., VIP Seating Lead)"
                  value={newAssign.responsibility}
                  onChange={(e) => setNewAssign({ ...newAssign, responsibility: e.target.value })}
                  className="sm:col-span-2 rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-[#0d9488] px-3 py-2 font-bold text-white hover:bg-[#0f766e] cursor-pointer"
                >
                  Assign Staff
                </button>
              </div>
            </form>
          </div>

          {/* Employee Roster Table */}
          <section className="jaipur-card rounded-2xl overflow-hidden">
            <div className="jaipur-card-header px-5 py-3.5">
              <h3 className="text-sm font-bold text-[#7a1837]">Organisation Staff Roster</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#fffaf4] text-[#7c5647] border-b border-[#efdccb]">
                  <tr>
                    <th className="px-4 py-2.5 font-semibold">Employee</th>
                    <th className="px-3 py-2.5 font-semibold">Weddings Handled</th>
                    <th className="px-3 py-2.5 font-semibold">Head Roles</th>
                    <th className="px-3 py-2.5 font-semibold">Team Member Roles</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#f2e2d4] bg-white/85">
                  {(overview?.employees || []).map((emp) => (
                    <tr key={emp.id}>
                      <td className="px-4 py-2.5">
                        <div className="font-bold text-[#3b1521]">{emp.full_name}</div>
                        <div className="font-mono text-[11px] text-[#7c5647]">{emp.email}</div>
                      </td>
                      <td className="px-3 py-2.5 font-mono font-bold text-[#3b1521]">{emp.weddings_handled}</td>
                      <td className="px-3 py-2.5 font-mono font-bold text-[#b45309]">{emp.head_roles}</td>
                      <td className="px-3 py-2.5 font-mono font-bold text-[#0f766e]">{emp.member_roles}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Active Assignments List */}
          <section className="jaipur-card rounded-2xl overflow-hidden">
            <div className="jaipur-card-header px-5 py-3.5">
              <h3 className="text-sm font-bold text-[#7a1837]">Current Wedding Assignments ({overview?.assignments?.length || 0})</h3>
            </div>
            <div className="divide-y divide-[#f2e2d4] bg-white/85">
              {(overview?.assignments || []).map((a) => (
                <div key={a.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                  <div>
                    <span
                      className={`mr-2 rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                        a.assignment_role === 'head' ? 'bg-[#d97706] text-white' : 'bg-[#0d9488]/15 text-[#0f766e]'
                      }`}
                    >
                      {a.assignment_role}
                    </span>
                    <strong className="text-[#3b1521]">{a.employee_name}</strong> →{' '}
                    <span className="font-semibold text-[#9f1d45]">{a.wedding_title}</span>
                    {a.function_name && <span className="text-[#7c5647]"> ({a.function_name})</span>}
                    <div className="text-[11px] text-[#6e525b] mt-0.5">{a.responsibility}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDeleteAssignment(a.id)}
                    className="rounded-lg border border-red-200 bg-red-50 p-1.5 text-red-700 hover:bg-red-100 cursor-pointer"
                    title="Remove assignment"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  )
}
