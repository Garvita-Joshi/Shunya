import { useCallback, useEffect, useState } from 'react'
import {
  Briefcase,
  Calendar,
  CheckCircle2,
  CheckSquare,
  Cpu,
  History,
  KeyRound,
  Megaphone,
  RefreshCw,
  UserCheck,
} from 'lucide-react'
import {
  changeOwnPassword,
  fetchEmployeeDashboardV1,
  fetchEmployeeTasksV1,
  fetchEmployeeWeddingV1,
  updateEmployeeTaskStatusV1,
} from '../auth/authV1Api'
import { updateOpsTaskV1 } from '../auth/operationsV1Api'
import {
  EmptyState,
  FeedbackBanners,
  KpiCard,
  LoadingCard,
  StatusPill,
  SubTabBar,
} from './DashboardUI'
import WeddingOperationsPanel from './WeddingOperationsPanel'

export default function EmployeeDashboardD({ onOpenWeddingInStudio, onUserUpdated }) {
  const [tab, setTab] = useState('weddings')
  const [dash, setDash] = useState(null)
  const [tasksData, setTasksData] = useState({ tasks: [], summary: {} })
  const [selectedWeddingId, setSelectedWeddingId] = useState(null)
  const [weddingSchedule, setWeddingSchedule] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [blockerNotes, setBlockerNotes] = useState({})

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [d, t] = await Promise.all([fetchEmployeeDashboardV1(), fetchEmployeeTasksV1()])
      setDash(d)
      setTasksData(t)
      setSelectedWeddingId((prev) => prev || d.assigned_weddings?.[0]?.id || null)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!selectedWeddingId) return
    fetchEmployeeWeddingV1(selectedWeddingId)
      .then(setWeddingSchedule)
      .catch(() => {})
  }, [selectedWeddingId])

  const handlePasswordChange = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      const res = await changeOwnPassword(currentPassword, newPassword)
      setMessage('Password updated successfully.')
      setCurrentPassword('')
      setNewPassword('')
      if (onUserUpdated && res.user) onUserUpdated(res.user)
      await load()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleTaskStatus = async (taskId, nextStatus, extraPayload = {}) => {
    setError(null)
    try {
      if (Object.keys(extraPayload).length > 0 || nextStatus === 'blocked' || nextStatus === 'not_started') {
        await updateOpsTaskV1(taskId, { status: nextStatus, ...extraPayload })
      } else {
        await updateEmployeeTaskStatusV1(taskId, nextStatus)
      }
      setMessage(`Task status updated to ${nextStatus.replace('_', ' ')}.`)
      await load()
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading && !dash) return <LoadingCard text="Loading Employee Workspace..." />

  const emp = dash?.employee || {}
  const activeTasks = (tasksData.tasks || []).filter((t) => !['completed', 'cancelled'].includes(t.status))
  const completedTasks = (tasksData.tasks || []).filter((t) => t.status === 'completed')
  const employeeAnnouncements =
    weddingSchedule?.announcements?.length > 0
      ? weddingSchedule.announcements
      : dash?.announcements || []

  const tabs = [
    { id: 'weddings', label: 'Assigned Weddings & Schedule', icon: Calendar },
    { id: 'ops', label: 'Operations & Progress', icon: Briefcase },
    { id: 'tasks', label: 'My Tasks', icon: CheckSquare, badge: activeTasks.length },
    { id: 'announcements', label: 'Announcements', icon: Megaphone, badge: employeeAnnouncements.length },
    { id: 'history', label: 'Work History', icon: History },
  ]

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-[#0d9488] to-[#1f2a68] text-white flex items-center justify-center shadow-xs">
            <UserCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
              {emp.full_name || 'Employee Workspace'} ·{' '}
              <span className="font-mono text-[#0f766e]">{emp.employee_code}</span>
            </h2>
            <p className="text-xs text-[#7c5647]">
              {emp.organisation_name} · {emp.designation}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={load}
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
              <Cpu className="h-3.5 w-3.5" /> Open Seating Studio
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

      {emp.must_change_password && (
        <section className="jaipur-card rounded-2xl p-5 border-2 border-amber-300 space-y-3">
          <h3 className="font-royal text-lg font-bold text-[#7a1837] flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-amber-600" /> Password Update Required
          </h3>
          <form onSubmit={handlePasswordChange} className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
            <input
              type="password"
              required
              placeholder="Current Password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
            />
            <input
              type="password"
              required
              placeholder="New Password (8+ chars, Aa1)"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
            />
            <button
              type="submit"
              className="rounded-xl bg-gradient-to-r from-[#0d9488] to-[#1f2a68] py-2 font-bold text-white cursor-pointer"
            >
              Update Password
            </button>
          </form>
        </section>
      )}

      {/* KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <KpiCard label="Weddings Handled" value={dash?.weddings_handled_count ?? 0} sub="Assigned in org" accent="teal" />
        <KpiCard label="Open Tasks" value={activeTasks.length} sub={`${tasksData.summary?.in_progress ?? 0} in progress`} accent="amber" />
        <KpiCard label="Completed Tasks" value={completedTasks.length} sub="Work history" />
        <KpiCard
          label="Role Assignments"
          value={(dash?.assignments || []).length}
          sub={`${(dash?.assignments || []).filter((a) => a.assignment_role === 'head').length} as Head`}
          accent="indigo"
        />
      </div>

      <SubTabBar tabs={tabs} active={tab} onChange={setTab} />

      {employeeAnnouncements.length > 0 && tab !== 'announcements' && (
        <div className="jaipur-card rounded-2xl px-4 py-3 border border-[#e5a3ba] bg-[#fdf4f8] flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <Megaphone className="h-4 w-4 text-[#9f1d45] shrink-0" />
            <span className="font-bold text-[#7a1837] shrink-0">Latest Announcement:</span>
            <span className="font-semibold text-[#3b1521] truncate">{employeeAnnouncements[0].title}</span>
            <span className="hidden sm:inline text-[#6e525b] truncate">— {employeeAnnouncements[0].body}</span>
          </div>
          <button
            type="button"
            onClick={() => setTab('announcements')}
            className="text-[11px] font-bold text-[#9f1d45] hover:underline shrink-0 cursor-pointer"
          >
            View all ({employeeAnnouncements.length})
          </button>
        </div>
      )}

      {/* TAB 1: ASSIGNED WEDDINGS & SCHEDULE */}
      {tab === 'weddings' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <section className="lg:col-span-5 jaipur-card rounded-2xl p-5 space-y-2.5">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">My Assigned Weddings</h3>
            {(dash?.assigned_weddings || []).length === 0 ? (
              <EmptyState title="No weddings assigned yet" description="Your organisation admin will assign weddings to you." />
            ) : (
              (dash?.assigned_weddings || []).map((w) => (
                <button
                  key={w.id}
                  type="button"
                  onClick={() => setSelectedWeddingId(w.id)}
                  className={`w-full text-left rounded-xl border p-3.5 text-xs transition cursor-pointer ${
                    selectedWeddingId === w.id ? 'border-[#0d9488] bg-[#f0fdfa]' : 'border-[#e6cab6] bg-white'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-sm text-[#3b1521]">{w.title}</span>
                    <StatusPill value={w.status} />
                  </div>
                  <p className="text-[#7c5647] mt-0.5">
                    {w.couple_names} · {w.venue}, {w.city}
                  </p>
                  <p className="text-[11px] text-[#7c5647] mt-0.5">
                    {w.start_date} to {w.end_date}
                  </p>
                </button>
              ))
            )}
          </section>

          <section className="lg:col-span-7 jaipur-card rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">
                {weddingSchedule?.wedding?.title || 'Wedding Schedule & Responsibilities'}
              </h3>
              {selectedWeddingId && onOpenWeddingInStudio && (
                <button
                  type="button"
                  onClick={() => onOpenWeddingInStudio(selectedWeddingId, 'live')}
                  className="rounded-xl border border-[#dfbda7] bg-white px-3 py-1.5 text-xs font-semibold text-[#7a1837] cursor-pointer"
                >
                  Live Reallocation
                </button>
              )}
            </div>

            <div className="space-y-2">
              <p className="text-[11px] font-bold uppercase text-[#7c5647]">My Responsibilities</p>
              {(dash?.assignments || [])
                .filter((a) => !selectedWeddingId || a.wedding_id === selectedWeddingId)
                .map((a) => (
                  <div key={a.id} className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-3 text-xs flex items-center justify-between gap-2">
                    <div>
                      <p className="font-bold text-[#3b1521]">{a.responsibility}</p>
                      <p className="text-[11px] text-[#7c5647]">{a.schedule_notes || a.wedding_title}</p>
                    </div>
                    <StatusPill value={a.assignment_role} />
                  </div>
                ))}
            </div>

            <div className="space-y-2">
              <p className="text-[11px] font-bold uppercase text-[#7c5647]">Ceremony Schedule</p>
              {(weddingSchedule?.functions || []).length === 0 ? (
                <EmptyState title="No ceremonies listed yet" />
              ) : (
                (weddingSchedule?.functions || []).map((fn) => (
                  <div key={fn.id} className="rounded-xl border border-[#e6cab6] bg-white p-3 text-xs flex items-center justify-between gap-2">
                    <div>
                      <p className="font-bold text-[#3b1521]">{fn.name}</p>
                      <p className="text-[11px] text-[#7c5647]">
                        {fn.event_date} · {fn.start_time}–{fn.end_time} · {fn.venue}
                      </p>
                    </div>
                    <StatusPill value={fn.status} />
                  </div>
                ))
              )}
            </div>
          </section>
        </div>
      )}

      {/* TAB 2: MY TASKS */}
      {tab === 'tasks' && (
        <section className="jaipur-card rounded-2xl p-5 space-y-3">
          <h3 className="font-royal text-lg font-bold text-[#7a1837]">Active Tasks ({activeTasks.length})</h3>
          {activeTasks.length === 0 ? (
            <EmptyState title="All caught up!" description="You have no pending or in-progress tasks." />
          ) : (
            <div className="space-y-2.5">
              {activeTasks.map((t) => (
                <div key={t.id} className="rounded-xl border border-[#e6cab6] bg-white p-4 text-xs flex flex-wrap items-center justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-sm text-[#3b1521]">{t.title}</span>
                      <StatusPill value={t.priority} />
                      <StatusPill value={t.status} />
                    </div>
                    <p className="text-[#7c5647]">
                      {t.wedding_title} {t.due_date ? `· Due ${t.due_date}` : ''}
                    </p>
                    {t.description && <p className="text-[#5a2b20]">{t.description}</p>}
                    {t.blocker_note && (
                      <p className="text-rose-700 font-semibold">Blocker: {t.blocker_note}</p>
                    )}
                    {t.progress_notes && (
                      <p className="text-[#7c5647]">Notes: {t.progress_notes}</p>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <input
                      type="text"
                      value={blockerNotes[t.id] || ''}
                      onChange={(e) => setBlockerNotes((prev) => ({ ...prev, [t.id]: e.target.value }))}
                      placeholder="Progress or blocker note..."
                      className="rounded-xl border border-[#dfbda7] bg-white px-2.5 py-1 text-xs w-44"
                    />
                    {(t.status === 'pending' || t.status === 'not_started' || t.status === 'blocked') && (
                      <button
                        type="button"
                        onClick={() =>
                          handleTaskStatus(
                            t.id,
                            'in_progress',
                            blockerNotes[t.id] ? { progress_notes: blockerNotes[t.id] } : {}
                          )
                        }
                        className="rounded-xl border border-amber-300 bg-amber-50 px-3 py-1.5 font-bold text-amber-900 cursor-pointer"
                      >
                        Start Task
                      </button>
                    )}
                    {t.status !== 'blocked' && (
                      <button
                        type="button"
                        onClick={() =>
                          handleTaskStatus(t.id, 'blocked', {
                            blocker_note: blockerNotes[t.id] || 'Waiting for coordination confirmation',
                          })
                        }
                        className="rounded-xl border border-rose-300 bg-rose-50 px-3 py-1.5 font-bold text-rose-800 cursor-pointer"
                      >
                        Report Blocker
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        handleTaskStatus(
                          t.id,
                          'completed',
                          blockerNotes[t.id] ? { progress_notes: blockerNotes[t.id] } : {}
                        )
                      }
                      className="rounded-xl bg-emerald-600 px-3 py-1.5 font-bold text-white cursor-pointer"
                    >
                      Mark Completed
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* TAB 2: OPERATIONS & PROGRESS (non-financial) */}
      {tab === 'ops' && (
        selectedWeddingId ? (
          <WeddingOperationsPanel weddingId={selectedWeddingId} role="employee" />
        ) : (
          <EmptyState title="No assigned wedding selected" description="Select an assigned wedding to view venues, calendar, and non-financial progress." />
        )
      )}

      {/* TAB 3: WEDDING ANNOUNCEMENTS */}
      {tab === 'announcements' && (
        <section className="jaipur-card rounded-2xl p-5 space-y-2.5">
          <h3 className="font-royal text-lg font-bold text-[#7a1837]">Wedding Announcements</h3>
          {employeeAnnouncements.length === 0 ? (
            <EmptyState
              title="No announcements yet"
              description="Broadcasts from the wedding organiser for all members or staff will appear here automatically."
            />
          ) : (
            employeeAnnouncements.map((a) => (
              <div key={a.id} className="rounded-xl border border-[#e6cab6] bg-white p-4 text-xs space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-sm text-[#3b1521]">{a.title}</span>
                  <div className="flex items-center gap-1.5">
                    {a.wedding_title && (
                      <span className="rounded-full bg-[#fff6ed] border border-[#e6cbb8] px-2 py-0.5 text-[10px] font-semibold text-[#7c5647]">
                        {a.wedding_title}
                      </span>
                    )}
                    <StatusPill value={a.audience} />
                  </div>
                </div>
                <p className="text-[#5a2b20]">{a.body}</p>
                <p className="text-[10px] text-[#7c5647]">Posted by {a.author_name}</p>
              </div>
            ))
          )}
        </section>
      )}

      {/* TAB 4: WORK HISTORY */}
      {tab === 'history' && (
        <section className="jaipur-card rounded-2xl p-5 space-y-3">
          <h3 className="font-royal text-lg font-bold text-[#7a1837]">
            Completed Tasks &amp; Work History ({completedTasks.length})
          </h3>
          {completedTasks.length === 0 ? (
            <EmptyState title="No completed tasks yet" description="Completed tasks appear here automatically." />
          ) : (
            <div className="space-y-2">
              {completedTasks.map((t) => (
                <div key={t.id} className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-3 text-xs flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                    <div>
                      <p className="font-bold text-[#3b1521]">{t.title}</p>
                      <p className="text-[11px] text-[#7c5647]">
                        {t.wedding_title} · Completed{' '}
                        {t.completed_at ? new Date(t.completed_at).toLocaleString() : ''}
                      </p>
                    </div>
                  </div>
                  <StatusPill value="completed" />
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  )
}
