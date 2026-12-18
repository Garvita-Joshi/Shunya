import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  Building2,
  Calendar,
  CheckSquare,
  Cpu,
  LifeBuoy,
  Megaphone,
  Plus,
  RefreshCw,
  Trash2,
  UserCheck,
  Users,
} from 'lucide-react'
import {
  addOrgFunctionV1,
  assignOrgEmployeeV1,
  createOrgEmployeeV1,
  createOrgTaskV1,
  createOrgWeddingV1,
  deleteOrgFunctionV1,
  deleteOrgWeddingV1,
  fetchOrgCalendarV1,
  fetchOrgDashboardV1,
  fetchOrgEmployeesWorkloadV1,
  fetchOrgInvitationsV1,
  fetchOrgStatusV1,
  fetchOrgWeddingDetailV1,
  issueOrgInvitationV1,
  postWeddingAnnouncementV1,
  regenerateOrgInvitationV1,
  resetOrgEmployeePasswordV1,
  revokeOrgInvitationV1,
  setOrgEmployeeStatusV1,
  solveOrgWeddingSeatingV1,
  updateOrgTaskV1,
  updateOrgWeddingV1,
  updateSeatingPreferenceStatusV1,
} from '../auth/authV1Api'
import {
  ConfirmModal,
  EmptyState,
  FeedbackBanners,
  KpiCard,
  LoadingCard,
  StatusPill,
  SubTabBar,
} from './DashboardUI'
import WeddingOperationsPanel from './WeddingOperationsPanel'

export default function OrganisationDashboardD({
  initialTab = 'weddings',
  onOpenWeddingInStudio,
  onAnnouncementPublished,
}) {
  const [tab, setTab] = useState(initialTab)
  const [statusInfo, setStatusInfo] = useState(null)
  const [dash, setDash] = useState(null)
  const [calendarEvents, setCalendarEvents] = useState([])
  const [workload, setWorkload] = useState([])
  const [selectedWeddingId, setSelectedWeddingId] = useState(null)
  const [weddingDetail, setWeddingDetail] = useState(null)
  const [invitations, setInvitations] = useState([])

  const [loading, setLoading] = useState(true)
  const [solving, setSolving] = useState(false)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [oneTimeSecret, setOneTimeSecret] = useState(null)
  const [confirmState, setConfirmState] = useState(null)
  const [statusFilter, setStatusFilter] = useState('all')

  const [weddingForm, setWeddingForm] = useState({
    title: '',
    couple_names: '',
    city: 'Jaipur',
    venue: 'Rambagh Palace Lawns',
    start_date: '2026-11-20',
    end_date: '2026-11-22',
    status: 'upcoming',
  })
  const [editWedding, setEditWedding] = useState(null)
  const [fnForm, setFnForm] = useState({ name: '', event_date: '2026-11-20', start_time: '19:00', end_time: '23:00', venue: '', notes: '' })
  const [taskForm, setTaskForm] = useState({ title: '', description: '', assigned_to_user_id: '', priority: 'medium', due_date: '' })
  const [empForm, setEmpForm] = useState({ full_name: '', email: '', phone: '', designation: 'Wedding Coordinator', password: '' })
  const [assignForm, setAssignForm] = useState({ employee_user_id: '', assignment_role: 'head', responsibility: 'Seating & hospitality lead' })
  const [invForm, setInvForm] = useState({ invite_type: 'bride', intended_name: '', intended_phone: '', intended_email: '' })
  const [annForm, setAnnForm] = useState({ title: '', body: '', audience: 'all' })

  const loadCore = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const st = await fetchOrgStatusV1()
      setStatusInfo(st.organisation)
      if (st.organisation?.approval_status === 'APPROVED') {
        const [d, cal, wl] = await Promise.all([
          fetchOrgDashboardV1(),
          fetchOrgCalendarV1(),
          fetchOrgEmployeesWorkloadV1(),
        ])
        setDash(d)
        setCalendarEvents(cal.events || [])
        setWorkload(wl.workload || [])
        setSelectedWeddingId((prev) =>
          prev && d.weddings?.some((w) => w.id === prev) ? prev : (d.weddings?.[0]?.id ?? null)
        )
        if (!d.weddings || d.weddings.length === 0) {
          setWeddingDetail(null)
          setInvitations([])
        }
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  const loadSelectedWedding = useCallback(async (wid) => {
    if (!wid) return
    try {
      const [det, invs] = await Promise.all([fetchOrgWeddingDetailV1(wid), fetchOrgInvitationsV1(wid)])
      setWeddingDetail(det)
      setInvitations(invs.invitations || [])
    } catch (err) {
      setError(err.message)
    }
  }, [])

  useEffect(() => {
    loadCore()
  }, [loadCore])

  useEffect(() => {
    if (selectedWeddingId && statusInfo?.approval_status === 'APPROVED') {
      loadSelectedWedding(selectedWeddingId)
    }
  }, [selectedWeddingId, statusInfo, loadSelectedWedding])

  const filteredWeddings = useMemo(() => {
    const list = dash?.weddings || []
    return statusFilter === 'all' ? list : list.filter((w) => w.status === statusFilter)
  }, [dash, statusFilter])

  if (loading && !statusInfo) return <LoadingCard text="Loading Organisation Hub..." />

  if (statusInfo && statusInfo.approval_status !== 'APPROVED') {
    return (
      <div className="jaipur-card rounded-2xl p-8 text-center space-y-3 border-2 border-amber-300">
        <AlertTriangle className="h-10 w-10 text-amber-600 mx-auto" />
        <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
          {statusInfo.name} ({statusInfo.org_code}) — {statusInfo.approval_status}
        </h2>
        <p className="text-xs text-[#7c5647] max-w-lg mx-auto">
          Your organisation registration is currently <strong>{statusInfo.approval_status}</strong>. Admin
          approval is required before creating weddings, issuing Employee IDs, or managing seating.
        </p>
      </div>
    )
  }

  const weddings = dash?.weddings || []
  const employees = dash?.employees || []
  const openTasksCount = (weddingDetail?.tasks || []).filter((t) => t.status !== 'completed').length

  const tabs = [
    { id: 'weddings', label: 'Weddings', icon: Building2 },
    { id: 'wedding_ops', label: 'Venues, Vendors, Budget & CSV', icon: Users },
    { id: 'calendar', label: 'Central Calendar', icon: Calendar },
    { id: 'operations', label: 'Functions & Tasks', icon: CheckSquare, badge: openTasksCount },
    { id: 'employees', label: 'Employees & Workload', icon: UserCheck },
    { id: 'guests_seating', label: 'Guests, Invites & Seating', icon: Users },
    { id: 'announcements', label: 'Announcements', icon: Megaphone },
  ]

  const executeConfirm = async () => {
    if (!confirmState) return
    const action = confirmState
    setConfirmState(null)
    try {
      if (action.kind === 'toggle_employee') {
        await setOrgEmployeeStatusV1(action.userId, action.nextActive)
        setMessage(`Employee ${action.code} ${action.nextActive ? 'activated' : 'deactivated'}.`)
        await loadCore()
      } else if (action.kind === 'delete_function') {
        await deleteOrgFunctionV1(action.weddingId, action.fnId)
        setMessage('Function removed.')
        await Promise.all([loadCore(), loadSelectedWedding(action.weddingId)])
      } else if (action.kind === 'delete_wedding') {
        await deleteOrgWeddingV1(action.weddingId)
        setMessage(`Deleted wedding "${action.title}".`)
        if (editWedding?.id === action.weddingId) setEditWedding(null)
        if (selectedWeddingId === action.weddingId) setSelectedWeddingId(null)
        await loadCore()
      }
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-[#9f1d45] to-[#c96228] text-white flex items-center justify-center shadow-xs">
            <Building2 className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
              {dash?.organisation?.name} · <span className="font-mono">{dash?.organisation?.org_code}</span>
            </h2>
            <p className="text-xs text-[#7c5647]">
              {dash?.organisation?.city} · Approved Wedding Planning Organisation
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {weddings.length > 0 && (
            <select
              value={selectedWeddingId || ''}
              onChange={(e) => setSelectedWeddingId(Number(e.target.value))}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-semibold text-[#5a2b20]"
            >
              {weddings.map((w) => (
                <option key={w.id} value={w.id}>
                  Active Wedding: {w.title}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={() => {
              loadCore()
              if (selectedWeddingId) loadSelectedWedding(selectedWeddingId)
            }}
            className="inline-flex items-center gap-1 rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-semibold text-[#7a1837] cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          {selectedWeddingId && onOpenWeddingInStudio && (
            <button
              type="button"
              onClick={() => onOpenWeddingInStudio(selectedWeddingId, 'event')}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-4 py-2 text-xs font-bold text-[#fff8f0] cursor-pointer"
            >
              <Cpu className="h-3.5 w-3.5" /> Open in Seating Studio
            </button>
          )}
        </div>
      </div>

      <FeedbackBanners
        error={error}
        message={message}
        onClearError={() => setError(null)}
        onClearMessage={() => setMessage(null)}
      />

      {oneTimeSecret && (
        <div className="rounded-xl border-2 border-emerald-400 bg-emerald-50 px-4 py-3 text-xs text-emerald-950 flex flex-wrap items-center justify-between gap-2">
          <span>
            <strong>{oneTimeSecret.label}:</strong>{' '}
            <code className="font-mono font-bold bg-white px-2 py-0.5 rounded border border-emerald-300">
              {oneTimeSecret.value}
            </code>{' '}
            (Shown once — copy now)
          </span>
          <button
            type="button"
            onClick={() => setOneTimeSecret(null)}
            className="text-[11px] font-bold underline cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <KpiCard
          label="Total Weddings"
          value={weddings.length}
          sub={`${weddings.filter((w) => w.status === 'ongoing').length} ongoing · ${weddings.filter((w) => w.status === 'upcoming').length} upcoming`}
        />
        <KpiCard
          label="Calendar Functions"
          value={calendarEvents.length}
          sub="Across all weddings"
          accent="amber"
        />
        <KpiCard
          label="Team Members"
          value={employees.length}
          sub={`${employees.filter((e) => e.is_active).length} active staff`}
          accent="teal"
        />
        <KpiCard
          label="Seated Guests"
          value={weddingDetail?.seating?.assigned_count ?? 0}
          sub={weddingDetail?.wedding?.title || 'Select a wedding'}
          accent="indigo"
        />
      </div>

      <SubTabBar tabs={tabs} active={tab} onChange={setTab} />

      {/* TAB 1: WEDDINGS */}
      {tab === 'weddings' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <section className="lg:col-span-5 jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">
              {editWedding ? `Edit Wedding: ${editWedding.title}` : 'Create New Wedding'}
            </h3>
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                setError(null)
                try {
                  if (editWedding) {
                    const savedId = editWedding.id
                    await updateOrgWeddingV1(savedId, {
                      title: editWedding.title,
                      couple_names: editWedding.couple_names,
                      city: editWedding.city,
                      venue: editWedding.venue,
                      start_date: editWedding.start_date,
                      end_date: editWedding.end_date,
                      status: editWedding.status,
                      progress_pct: Number(editWedding.progress_pct),
                    })
                    setMessage(`Updated wedding "${editWedding.title}".`)
                    setSelectedWeddingId(savedId)
                    setEditWedding(null)
                    await Promise.all([loadCore(), loadSelectedWedding(savedId)])
                  } else {
                    const res = await createOrgWeddingV1(weddingForm)
                    setMessage(`Created wedding "${res.wedding.title}".`)
                    setSelectedWeddingId(res.wedding.id)
                    setWeddingForm({ ...weddingForm, title: '', couple_names: '' })
                    await Promise.all([loadCore(), loadSelectedWedding(res.wedding.id)])
                  }
                } catch (err) {
                  setError(err.message)
                }
              }}
              className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs"
            >
              {(() => {
                const f = editWedding || weddingForm
                const setF = (next) => (editWedding ? setEditWedding(next) : setWeddingForm(next))
                return (
                  <>
                    <input
                      required
                      placeholder="Wedding Title"
                      value={f.title}
                      onChange={(e) => setF({ ...f, title: e.target.value })}
                      className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                    />
                    <input
                      required
                      placeholder="Couple Names"
                      value={f.couple_names}
                      onChange={(e) => setF({ ...f, couple_names: e.target.value })}
                      className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                    />
                    <input
                      placeholder="City"
                      value={f.city}
                      onChange={(e) => setF({ ...f, city: e.target.value })}
                      className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                    />
                    <input
                      placeholder="Primary Venue"
                      value={f.venue}
                      onChange={(e) => setF({ ...f, venue: e.target.value })}
                      className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                    />
                    <input
                      type="date"
                      value={f.start_date}
                      onChange={(e) => setF({ ...f, start_date: e.target.value })}
                      className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                    />
                    <input
                      type="date"
                      value={f.end_date}
                      onChange={(e) => setF({ ...f, end_date: e.target.value })}
                      className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                    />
                    <select
                      value={f.status}
                      onChange={(e) => setF({ ...f, status: e.target.value })}
                      className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                    >
                      <option value="upcoming">Upcoming</option>
                      <option value="ongoing">Ongoing</option>
                      <option value="completed">Completed</option>
                    </select>
                    {editWedding && (
                      <input
                        type="number"
                        min={0}
                        max={100}
                        value={f.progress_pct}
                        onChange={(e) => setF({ ...f, progress_pct: e.target.value })}
                        placeholder="Progress %"
                        className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                      />
                    )}
                    <div className="sm:col-span-2 flex gap-2">
                      <button
                        type="submit"
                        className="flex-1 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-[#fff8f0] cursor-pointer"
                      >
                        <Plus className="h-3.5 w-3.5 inline mr-1" />
                        {editWedding ? 'Save Changes' : 'Create Wedding'}
                      </button>
                      {editWedding && (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              setConfirmState({
                                kind: 'delete_wedding',
                                weddingId: editWedding.id,
                                title: editWedding.title,
                                label: `Delete "${editWedding.title}" and all of its functions, guests, invitations, vendors, and budget records? This cannot be undone.`,
                              })
                            }
                            className="inline-flex items-center gap-1 rounded-xl border border-red-300 bg-red-50 px-3 py-2 font-semibold text-red-700 hover:bg-red-100 cursor-pointer"
                          >
                            <Trash2 className="h-3.5 w-3.5" /> Delete
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditWedding(null)}
                            className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2 cursor-pointer"
                          >
                            Cancel
                          </button>
                        </>
                      )}
                    </div>
                  </>
                )
              })()}
            </form>
          </section>

          <section className="lg:col-span-7 jaipur-card rounded-2xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">Organisation Weddings</h3>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-1.5 text-xs font-semibold"
              >
                <option value="all">All ({weddings.length})</option>
                <option value="upcoming">Upcoming</option>
                <option value="ongoing">Ongoing</option>
                <option value="completed">Completed</option>
              </select>
            </div>
            {filteredWeddings.length === 0 ? (
              <EmptyState title="No weddings found" description="Create your first wedding on the left." />
            ) : (
              <div className="space-y-2.5">
                {filteredWeddings.map((w) => {
                  const isActive = selectedWeddingId === w.id
                  return (
                    <div
                      key={w.id}
                      onClick={() => setSelectedWeddingId(w.id)}
                      className={`rounded-xl border p-4 text-xs transition cursor-pointer ${
                        isActive ? 'border-[#9f1d45] bg-[#fdf0f5]/75 shadow-xs' : 'border-[#e6cab6] bg-white hover:border-[#cfa38a]'
                      }`}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-sm text-[#3b1521]">
                              {w.title}
                            </span>
                            {isActive && (
                              <span className="rounded-full bg-[#9f1d45] px-2 py-0.5 text-[10px] font-bold text-white">
                                Active
                              </span>
                            )}
                          </div>
                          <p className="text-[#7c5647] mt-0.5">
                            {w.couple_names} · {w.venue}, {w.city} · {w.start_date} to {w.end_date}
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
                          <StatusPill value={w.status} />
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedWeddingId(w.id)
                              setEditWedding({ ...w })
                            }}
                            className="rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1 text-[11px] font-semibold hover:bg-[#fff5f8] cursor-pointer"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            title="Delete wedding"
                            onClick={() =>
                              setConfirmState({
                                kind: 'delete_wedding',
                                weddingId: w.id,
                                title: w.title,
                                label: `Delete "${w.title}" and all of its functions, guests, invitations, vendors, and budget records? This cannot be undone.`,
                              })
                            }
                            className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-semibold text-red-700 hover:bg-red-100 cursor-pointer"
                          >
                            <Trash2 className="h-3 w-3" /> Delete
                          </button>
                        </div>
                      </div>
                      <div className="mt-2.5 flex items-center gap-2">
                        <div className="flex-1 bg-[#f5e7dc] rounded-full h-2 overflow-hidden">
                          <div
                            className="bg-gradient-to-r from-[#9f1d45] to-[#d97706] h-2 transition-all"
                            style={{ width: `${w.progress_pct}%` }}
                          />
                        </div>
                        <span className="font-bold text-[#7a1837]">{w.progress_pct}%</span>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 1B: COMPLETE WEDDING OPERATIONS (VENUES, FAMILIES, CSV, VENDORS, BUDGET, REPORTS) */}
      {tab === 'wedding_ops' && (
        <WeddingOperationsPanel weddingId={selectedWeddingId} role="organisation" />
      )}

      {/* TAB 2: CENTRAL WEDDING CALENDAR */}
      {tab === 'calendar' && (
        <section className="jaipur-card rounded-2xl p-5 space-y-3">
          <h3 className="font-royal text-xl font-bold text-[#7a1837]">
            Central Wedding &amp; Function Calendar
          </h3>
          {calendarEvents.length === 0 ? (
            <EmptyState title="No functions scheduled yet" description="Add functions under the Functions & Tasks tab." />
          ) : (
            <div className="space-y-2.5">
              {calendarEvents.map((ev) => (
                <div key={ev.function_id} className="rounded-xl border border-[#e6cab6] bg-white p-4 text-xs flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-[#9f1d45]">{ev.event_date}</span>
                      <span className="text-[#7c5647]">{ev.start_time} – {ev.end_time}</span>
                      <StatusPill value={ev.status} />
                    </div>
                    <p className="font-bold text-sm text-[#3b1521]">
                      {ev.function_name} — <span className="text-[#7a1837]">{ev.wedding_title}</span>
                    </p>
                    <p className="text-[#7c5647]">Venue: {ev.venue} {ev.notes ? `· ${ev.notes}` : ''}</p>
                  </div>
                  <div className="space-y-1 text-right">
                    <p className="text-[10px] font-bold uppercase text-[#7c5647]">Assigned Staff</p>
                    {ev.assigned_employees.length === 0 ? (
                      <p className="text-[11px] text-[#7c5647]">Unassigned</p>
                    ) : (
                      ev.assigned_employees.map((s) => (
                        <div key={`${ev.function_id}-${s.employee_user_id}`} className="text-[11px]">
                          <span className="font-mono font-bold text-[#0f766e]">{s.employee_code}</span> {s.full_name} ({s.assignment_role})
                        </div>
                      ))
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* TAB 3: FUNCTIONS & TASKS */}
      {tab === 'operations' && selectedWeddingId && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <section className="jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">
              Wedding Functions · {weddingDetail?.wedding?.title}
            </h3>
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                setError(null)
                try {
                  await addOrgFunctionV1(selectedWeddingId, fnForm)
                  setMessage(`Added function "${fnForm.name}".`)
                  setFnForm({ ...fnForm, name: '', venue: '', notes: '' })
                  await Promise.all([loadCore(), loadSelectedWedding(selectedWeddingId)])
                } catch (err) {
                  setError(err.message)
                }
              }}
              className="grid grid-cols-2 gap-2 text-xs"
            >
              <input
                required
                placeholder="Function Name (e.g. Haldi)"
                value={fnForm.name}
                onChange={(e) => setFnForm({ ...fnForm, name: e.target.value })}
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <input
                required
                placeholder="Venue"
                value={fnForm.venue}
                onChange={(e) => setFnForm({ ...fnForm, venue: e.target.value })}
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <input
                type="date"
                value={fnForm.event_date}
                onChange={(e) => setFnForm({ ...fnForm, event_date: e.target.value })}
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <div className="flex gap-1.5">
                <input
                  value={fnForm.start_time}
                  onChange={(e) => setFnForm({ ...fnForm, start_time: e.target.value })}
                  placeholder="19:00"
                  className="w-1/2 rounded-xl border border-[#dfbda7] bg-white px-2.5 py-2"
                />
                <input
                  value={fnForm.end_time}
                  onChange={(e) => setFnForm({ ...fnForm, end_time: e.target.value })}
                  placeholder="23:00"
                  className="w-1/2 rounded-xl border border-[#dfbda7] bg-white px-2.5 py-2"
                />
              </div>
              <button
                type="submit"
                className="col-span-2 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-[#fff8f0] cursor-pointer"
              >
                Add Function
              </button>
            </form>

            <div className="space-y-1.5 pt-1">
              {(weddingDetail?.functions || []).map((fn) => (
                <div key={fn.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex items-center justify-between gap-2">
                  <div>
                    <p className="font-bold text-[#3b1521]">{fn.name}</p>
                    <p className="text-[11px] text-[#7c5647]">
                      {fn.event_date} · {fn.start_time}–{fn.end_time} · {fn.venue}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      setConfirmState({
                        kind: 'delete_function',
                        weddingId: selectedWeddingId,
                        fnId: fn.id,
                        title: `Delete "${fn.name}"?`,
                        description: 'This removes the ceremony from the wedding schedule.',
                        confirmLabel: 'Delete Function',
                        danger: true,
                      })
                    }
                    className="rounded-lg border border-red-200 text-red-700 p-1.5 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </section>

          <section className="jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Operational Tasks</h3>
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                setError(null)
                try {
                  await createOrgTaskV1(selectedWeddingId, {
                    title: taskForm.title,
                    description: taskForm.description,
                    assigned_to_user_id: taskForm.assigned_to_user_id ? Number(taskForm.assigned_to_user_id) : null,
                    priority: taskForm.priority,
                    due_date: taskForm.due_date || null,
                  })
                  setMessage(`Task "${taskForm.title}" created.`)
                  setTaskForm({ title: '', description: '', assigned_to_user_id: '', priority: 'medium', due_date: '' })
                  await Promise.all([loadCore(), loadSelectedWedding(selectedWeddingId)])
                } catch (err) {
                  setError(err.message)
                }
              }}
              className="grid grid-cols-2 gap-2 text-xs"
            >
              <input
                required
                placeholder="Task Title"
                value={taskForm.title}
                onChange={(e) => setTaskForm({ ...taskForm, title: e.target.value })}
                className="col-span-2 rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <select
                value={taskForm.assigned_to_user_id}
                onChange={(e) => setTaskForm({ ...taskForm, assigned_to_user_id: e.target.value })}
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              >
                <option value="">Assign Employee...</option>
                {employees.filter((e) => e.is_active).map((e) => (
                  <option key={e.user_id} value={e.user_id}>
                    {e.employee_code} — {e.full_name}
                  </option>
                ))}
              </select>
              <select
                value={taskForm.priority}
                onChange={(e) => setTaskForm({ ...taskForm, priority: e.target.value })}
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              >
                <option value="low">Low Priority</option>
                <option value="medium">Medium Priority</option>
                <option value="high">High Priority</option>
                <option value="urgent">Urgent</option>
              </select>
              <input
                type="date"
                value={taskForm.due_date}
                onChange={(e) => setTaskForm({ ...taskForm, due_date: e.target.value })}
                className="col-span-2 rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <button
                type="submit"
                className="col-span-2 rounded-xl bg-gradient-to-r from-[#0d9488] to-[#1f2a68] py-2 font-bold text-white cursor-pointer"
              >
                Create &amp; Assign Task
              </button>
            </form>

            <div className="space-y-1.5 pt-1">
              {(weddingDetail?.tasks || []).map((t) => (
                <div key={t.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-bold text-[#3b1521]">{t.title}</p>
                    <p className="text-[11px] text-[#7c5647]">
                      {t.assigned_to_name || 'Unassigned'} {t.due_date ? `· Due ${t.due_date}` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <StatusPill value={t.priority} />
                    <select
                      value={t.status}
                      onChange={async (e) => {
                        await updateOrgTaskV1(t.id, { status: e.target.value })
                        await Promise.all([loadCore(), loadSelectedWedding(selectedWeddingId)])
                      }}
                      className="rounded-lg border border-[#dfbda7] bg-white px-2 py-1 text-[11px]"
                    >
                      <option value="pending">Pending</option>
                      <option value="in_progress">In Progress</option>
                      <option value="completed">Completed</option>
                    </select>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* TAB 4: EMPLOYEES & WORKLOAD */}
      {tab === 'employees' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <section className="lg:col-span-5 jaipur-card rounded-2xl p-5 space-y-4">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Create Employee ({dash?.organisation?.org_code}-XXXX)</h3>
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                setError(null)
                try {
                  const res = await createOrgEmployeeV1(empForm)
                  setOneTimeSecret({
                    label: `New Employee ID for ${res.employee.full_name}`,
                    value: res.employee.employee_code,
                  })
                  setEmpForm({ full_name: '', email: '', phone: '', designation: 'Wedding Coordinator', password: '' })
                  await loadCore()
                } catch (err) {
                  setError(err.message)
                }
              }}
              className="grid grid-cols-1 gap-2.5 text-xs"
            >
              <input required placeholder="Full Name" value={empForm.full_name} onChange={(e) => setEmpForm({ ...empForm, full_name: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
              <input required type="email" placeholder="Email" value={empForm.email} onChange={(e) => setEmpForm({ ...empForm, email: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
              <input placeholder="Designation" value={empForm.designation} onChange={(e) => setEmpForm({ ...empForm, designation: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
              <input required type="password" placeholder="Initial Password (8+ chars, Aa1)" value={empForm.password} onChange={(e) => setEmpForm({ ...empForm, password: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
              <button type="submit" className="rounded-xl bg-gradient-to-r from-[#0d9488] to-[#1f2a68] py-2 font-bold text-white cursor-pointer">
                Generate Unique Employee ID
              </button>
            </form>

            {selectedWeddingId && (
              <div className="pt-3 border-t border-[#f0dfd3] space-y-2.5">
                <h4 className="font-bold text-xs text-[#7a1837]">Assign Staff to {weddingDetail?.wedding?.title}</h4>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault()
                    setError(null)
                    try {
                      await assignOrgEmployeeV1(selectedWeddingId, {
                        employee_user_id: Number(assignForm.employee_user_id),
                        assignment_role: assignForm.assignment_role,
                        responsibility: assignForm.responsibility,
                      })
                      setMessage('Employee assigned to wedding.')
                      await loadCore()
                    } catch (err) {
                      setError(err.message)
                    }
                  }}
                  className="space-y-2 text-xs"
                >
                  <select required value={assignForm.employee_user_id} onChange={(e) => setAssignForm({ ...assignForm, employee_user_id: e.target.value })} className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2">
                    <option value="">Select active employee...</option>
                    {employees.filter((e) => e.is_active).map((e) => (
                      <option key={e.user_id} value={e.user_id}>{e.employee_code} — {e.full_name}</option>
                    ))}
                  </select>
                  <div className="grid grid-cols-2 gap-2">
                    <select value={assignForm.assignment_role} onChange={(e) => setAssignForm({ ...assignForm, assignment_role: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2">
                      <option value="head">Head</option>
                      <option value="member">Member</option>
                    </select>
                    <input required value={assignForm.responsibility} onChange={(e) => setAssignForm({ ...assignForm, responsibility: e.target.value })} placeholder="Responsibility" className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  </div>
                  <button type="submit" className="w-full rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">
                    Assign to Wedding
                  </button>
                </form>
              </div>
            )}
          </section>

          <section className="lg:col-span-7 jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Employee Workload &amp; History</h3>
            <div className="space-y-2">
              {workload.map((w) => (
                <div key={w.user_id} className="rounded-xl border border-[#e6cab6] bg-white p-3.5 text-xs flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <span className="font-mono font-bold text-[#9f1d45] mr-2">{w.employee_code}</span>
                    <span className="font-bold text-[#3b1521]">{w.full_name}</span>
                    <span className="text-[#7c5647] ml-1.5">({w.designation})</span>
                    <div className="text-[11px] text-[#7c5647] mt-1">
                      Weddings: <strong>{w.weddings_assigned}</strong> · Tasks: <strong>{w.open_tasks}</strong> open / <strong>{w.completed_tasks}</strong> done · Tickets: <strong>{w.open_tickets}</strong> open / <strong>{w.resolved_tickets}</strong> resolved
                    </div>
                  </div>
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={async () => {
                        const res = await resetOrgEmployeePasswordV1(w.user_id)
                        setOneTimeSecret({ label: `Reset Token for ${w.employee_code}`, value: res.reset_token })
                      }}
                      className="rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                    >
                      Reset Password
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setConfirmState({
                          kind: 'toggle_employee',
                          userId: w.user_id,
                          code: w.employee_code,
                          nextActive: !w.is_active,
                          title: `${w.is_active ? 'Deactivate' : 'Activate'} ${w.employee_code}?`,
                          description: w.is_active
                            ? 'Employee ID will never be reused, and active sessions are immediately revoked.'
                            : 'Restores login access for this employee.',
                          confirmLabel: w.is_active ? 'Deactivate' : 'Activate',
                          danger: w.is_active,
                        })
                      }
                      className="rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                    >
                      {w.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* TAB 5: GUESTS, INVITATIONS & SEATING */}
      {tab === 'guests_seating' && selectedWeddingId && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <section className="jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">
              Issue Individual Invitations
            </h3>
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                setError(null)
                try {
                  const res = await issueOrgInvitationV1(selectedWeddingId, {
                    ...invForm,
                    intended_email: invForm.intended_email || null,
                    intended_phone: invForm.intended_phone || null,
                  })
                  setOneTimeSecret({
                    label: `${invForm.invite_type.toUpperCase()} Access Code (${invForm.intended_name})`,
                    value: res.access_code,
                  })
                  setInvForm({ invite_type: 'guest', intended_name: '', intended_phone: '', intended_email: '' })
                  await loadSelectedWedding(selectedWeddingId)
                } catch (err) {
                  setError(err.message)
                }
              }}
              className="grid grid-cols-2 gap-2 text-xs"
            >
              <select value={invForm.invite_type} onChange={(e) => setInvForm({ ...invForm, invite_type: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2">
                <option value="bride">Bride</option>
                <option value="groom">Groom</option>
                <option value="guest">Individual Guest</option>
              </select>
              <input required placeholder="Intended Name" value={invForm.intended_name} onChange={(e) => setInvForm({ ...invForm, intended_name: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
              <input placeholder="Phone (+91...)" value={invForm.intended_phone} onChange={(e) => setInvForm({ ...invForm, intended_phone: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
              <input type="email" placeholder="Email" value={invForm.intended_email} onChange={(e) => setInvForm({ ...invForm, intended_email: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
              <button type="submit" className="col-span-2 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">
                Generate Single-Use Access Code
              </button>
            </form>

            <div className="space-y-1.5 pt-1 max-h-64 overflow-y-auto">
              {invitations.map((inv) => (
                <div key={inv.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex items-center justify-between gap-2">
                  <div>
                    <StatusPill value={inv.invite_type} /> <strong className="ml-1">{inv.intended_name}</strong>{' '}
                    <span className="text-[11px] text-[#7c5647]">· {inv.status}</span>
                  </div>
                  {inv.status === 'pending' && (
                    <div className="flex gap-1">
                      <button
                        type="button"
                        onClick={async () => {
                          const res = await regenerateOrgInvitationV1(inv.id)
                          setOneTimeSecret({ label: `Regenerated (${inv.intended_name})`, value: res.access_code })
                          await loadSelectedWedding(selectedWeddingId)
                        }}
                        className="rounded-lg border border-[#dfbda7] px-2 py-0.5 text-[10px] font-semibold cursor-pointer"
                      >
                        Regenerate
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          await revokeOrgInvitationV1(inv.id)
                          await loadSelectedWedding(selectedWeddingId)
                        }}
                        className="rounded-lg border border-red-300 text-red-700 px-2 py-0.5 text-[10px] font-semibold cursor-pointer"
                      >
                        Revoke
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>

          <section className="jaipur-card rounded-2xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">Seating Engine &amp; Preferences</h3>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  disabled={solving}
                  onClick={async () => {
                    setSolving(true)
                    setError(null)
                    try {
                      const res = await solveOrgWeddingSeatingV1(selectedWeddingId, 'cpsat')
                      setMessage(`CP-SAT solved: ${res.summary.guest_count} guests seated (penalty ${res.summary.total_penalty}).`)
                      await loadSelectedWedding(selectedWeddingId)
                    } catch (err) {
                      setError(err.message)
                    } finally {
                      setSolving(false)
                    }
                  }}
                  className="rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-3 py-1.5 text-xs font-bold text-white cursor-pointer disabled:opacity-60"
                >
                  {solving ? 'Solving...' : 'Run CP-SAT Solver'}
                </button>
                {onOpenWeddingInStudio && (
                  <button
                    type="button"
                    onClick={() => onOpenWeddingInStudio(selectedWeddingId, 'live')}
                    className="rounded-xl border border-[#dfbda7] bg-white px-3 py-1.5 text-xs font-semibold text-[#7a1837] cursor-pointer"
                  >
                    Phase 2 Live Reallocation
                  </button>
                )}
              </div>
            </div>

            {weddingDetail?.seating?.last_solver_summary?.solver && (
              <div className="rounded-xl bg-[#fffaf4] border border-[#e6cab6] p-3 text-xs flex flex-wrap gap-4">
                <span>Solver: <strong>{weddingDetail.seating.last_solver_summary.solver}</strong></span>
                <span>Feasible: <strong>{String(weddingDetail.seating.last_solver_summary.feasible)}</strong></span>
                <span>Guests Seated: <strong>{weddingDetail.seating.assigned_count}</strong></span>
                <span>Penalty: <strong>{weddingDetail.seating.last_solver_summary.total_penalty}</strong></span>
              </div>
            )}

            <div className="space-y-1.5">
              <p className="text-[11px] font-bold uppercase text-[#7c5647]">
                Couple Seating Preferences ({(weddingDetail?.seating_preferences || []).length})
              </p>
              {(weddingDetail?.seating_preferences || []).map((p) => (
                <div key={p.id} className="rounded-xl border border-[#e6cab6] bg-white p-2.5 text-xs flex items-center justify-between gap-2">
                  <div>
                    <p className="font-bold text-[#3b1521]">{p.guest_name}</p>
                    <p className="text-[11px] text-[#7c5647]">
                      {p.elderly_comfort ? 'Elderly · ' : ''}
                      {p.wheelchair_accessible ? 'Wheelchair · ' : ''}
                      {p.family_grouping_note || p.conflict_note || 'Custom preference'}
                    </p>
                  </div>
                  <select
                    value={p.status}
                    onChange={async (e) => {
                      await updateSeatingPreferenceStatusV1(p.id, e.target.value)
                      await loadSelectedWedding(selectedWeddingId)
                    }}
                    className="rounded-lg border border-[#dfbda7] bg-white px-2 py-1 text-[11px]"
                  >
                    <option value="pending">Pending</option>
                    <option value="reviewed">Reviewed</option>
                    <option value="applied">Applied</option>
                  </select>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* TAB 6: ANNOUNCEMENTS */}
      {tab === 'announcements' && selectedWeddingId && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <section className="jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Publish Wedding Announcement</h3>
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                setError(null)
                try {
                  await postWeddingAnnouncementV1(selectedWeddingId, annForm)
                  setMessage('Announcement published and notifications dispatched to all members.')
                  setAnnForm({ title: '', body: '', audience: 'all' })
                  await loadSelectedWedding(selectedWeddingId)
                  if (onAnnouncementPublished) onAnnouncementPublished()
                } catch (err) {
                  setError(err.message)
                }
              }}
              className="space-y-2.5 text-xs"
            >
              <input required placeholder="Announcement Title" value={annForm.title} onChange={(e) => setAnnForm({ ...annForm, title: e.target.value })} className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
              <textarea required rows={3} placeholder="Message for couple, guests, or staff..." value={annForm.body} onChange={(e) => setAnnForm({ ...annForm, body: e.target.value })} className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
              <div className="flex gap-2">
                <select value={annForm.audience} onChange={(e) => setAnnForm({ ...annForm, audience: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2">
                  <option value="all">All Members (Bride, Groom, Relatives &amp; Staff)</option>
                  <option value="couple">Bride &amp; Groom Only</option>
                  <option value="guests">Relatives / Guests Only</option>
                  <option value="staff">Staff Only</option>
                </select>
                <button type="submit" className="flex-1 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">
                  Publish Announcement
                </button>
              </div>
            </form>
          </section>

          <section className="jaipur-card rounded-2xl p-5 space-y-2.5">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Recent Announcements</h3>
            {(weddingDetail?.announcements || []).length === 0 ? (
              <EmptyState title="No announcements yet" />
            ) : (
              (weddingDetail?.announcements || []).map((a) => (
                <div key={a.id} className="rounded-xl border border-[#e6cab6] bg-white p-3 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[#3b1521]">{a.title}</span>
                    <StatusPill value={a.audience} />
                  </div>
                  <p className="text-[#5a2b20]">{a.body}</p>
                  <p className="text-[10px] text-[#7c5647]">By {a.author_name}</p>
                </div>
              ))
            )}
          </section>
        </div>
      )}

      <ConfirmModal
        open={Boolean(confirmState)}
        title={confirmState?.title}
        description={confirmState?.description}
        confirmLabel={confirmState?.confirmLabel}
        danger={confirmState?.danger}
        onConfirm={executeConfirm}
        onCancel={() => setConfirmState(null)}
      />
    </div>
  )
}
