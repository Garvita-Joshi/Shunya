import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  BarChart3,
  Building2,
  Calendar,
  Cpu,
  Database,
  LifeBuoy,
  Search,
  Settings,
  ShieldCheck,
  Users,
} from 'lucide-react'
import {
  clearRuntimeCache,
  fetchRuntimeStatus,
} from '../api'
import {
  decideOrganisationV1,
  fetchAdminOverviewV1,
  setUserStatusV1,
  updateAdminOrgV1,
  updateAdminSettingsV1,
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

export default function AdminDashboardD({ onOpenSolver, onOpenComparison }) {
  const [data, setData] = useState(null)
  const [runtime, setRuntime] = useState(null)
  const [tab, setTab] = useState('organisations')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)

  const [orgFilter, setOrgFilter] = useState('ALL')
  const [weddingFilter, setWeddingFilter] = useState('all')
  const [userRoleFilter, setUserRoleFilter] = useState('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [confirmState, setConfirmState] = useState(null)
  const [settingsDraft, setSettingsDraft] = useState({})
  const [savingSettings, setSavingSettings] = useState(false)
  const [editingOrg, setEditingOrg] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [res, rt] = await Promise.all([
        fetchAdminOverviewV1(),
        fetchRuntimeStatus().catch(() => null),
      ])
      setData(res)
      if (rt) setRuntime(rt)
      const map = {}
      ;(res.settings || []).forEach((s) => {
        map[s.key] = s.value
      })
      setSettingsDraft(map)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const filteredOrgs = useMemo(() => {
    const list = data?.organisations || []
    return list.filter((o) => {
      if (orgFilter !== 'ALL' && o.approval_status !== orgFilter) return false
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase()
        return (
          o.name.toLowerCase().includes(q) ||
          o.org_code.toLowerCase().includes(q) ||
          o.contact_email.toLowerCase().includes(q)
        )
      }
      return true
    })
  }, [data, orgFilter, searchQuery])

  const filteredWeddings = useMemo(() => {
    const list = data?.weddings || []
    return list.filter((w) => {
      if (weddingFilter !== 'all' && w.status !== weddingFilter) return false
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase()
        return (
          w.title.toLowerCase().includes(q) ||
          w.couple_names.toLowerCase().includes(q) ||
          (w.organisation_name || '').toLowerCase().includes(q)
        )
      }
      return true
    })
  }, [data, weddingFilter, searchQuery])

  const filteredUsers = useMemo(() => {
    const list = data?.users || []
    return list.filter((u) => {
      if (userRoleFilter !== 'all' && u.role !== userRoleFilter) return false
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase()
        return (
          u.full_name.toLowerCase().includes(q) ||
          (u.email || '').toLowerCase().includes(q) ||
          (u.phone || '').toLowerCase().includes(q)
        )
      }
      return true
    })
  }, [data, userRoleFilter, searchQuery])

  const executeConfirm = async () => {
    if (!confirmState) return
    const action = confirmState
    setConfirmState(null)
    setError(null)
    try {
      if (action.kind === 'org_decision') {
        const res = await decideOrganisationV1(action.orgId, action.decision, action.reason || '')
        setMessage(res.message)
      } else if (action.kind === 'user_status') {
        await setUserStatusV1(action.userId, action.nextActive)
        setMessage(`Updated user status for ${action.label}.`)
      }
      await load()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleSaveOrgEdit = async (e) => {
    e.preventDefault()
    if (!editingOrg) return
    setError(null)
    try {
      await updateAdminOrgV1(editingOrg.id, {
        name: editingOrg.name,
        city: editingOrg.city,
        plan: editingOrg.plan,
      })
      setMessage(`Updated organisation ${editingOrg.org_code}.`)
      setEditingOrg(null)
      await load()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleSaveSettings = async (e) => {
    e.preventDefault()
    setSavingSettings(true)
    setError(null)
    try {
      const items = (data?.settings || []).map((s) => ({
        key: s.key,
        value: settingsDraft[s.key] ?? s.value,
        description: s.description,
      }))
      await updateAdminSettingsV1(items)
      setMessage('Platform settings saved.')
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setSavingSettings(false)
    }
  }

  if (loading && !data) return <LoadingCard text="Loading Admin Console..." />

  const m = data?.metrics || {}
  const tabs = [
    { id: 'organisations', label: 'Organisations', icon: Building2, badge: m.pending_organisations || 0 },
    { id: 'weddings', label: 'All Weddings', icon: Calendar },
    { id: 'users', label: 'Users & Staff', icon: Users },
    { id: 'analytics', label: 'Analytics & Activity', icon: BarChart3 },
    { id: 'settings', label: 'Platform Settings', icon: Settings },
  ]

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-[#1f2a68] to-[#5b21b6] text-white flex items-center justify-center shadow-xs">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-royal text-2xl font-bold text-[#7a1837]">Admin &amp; Developer Console</h2>
            <p className="text-xs text-[#7c5647]">
              Platform-wide governance across organisations, weddings, staff, solver benchmarks, and settings
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {onOpenComparison && (
            <button
              type="button"
              onClick={onOpenComparison}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#1f2a68]/30 bg-[#eef2ff] px-3.5 py-2 text-xs font-bold text-[#1f2a68] hover:bg-indigo-100 cursor-pointer"
            >
              <BarChart3 className="h-3.5 w-3.5" /> Algorithm Comparison
            </button>
          )}
          {onOpenSolver && (
            <button
              type="button"
              onClick={onOpenSolver}
              className="rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-4 py-2 text-xs font-bold text-[#fff8f0] cursor-pointer"
            >
              Open Seating Solver Studio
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

      {/* Platform KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <KpiCard label="Organisations" value={m.total_organisations ?? 0} sub={`${m.approved_organisations ?? 0} approved`} />
        <KpiCard label="Pending Orgs" value={m.pending_organisations ?? 0} sub={`${m.suspended_organisations ?? 0} suspended`} accent="amber" />
        <KpiCard label="Weddings" value={m.total_weddings ?? 0} sub={`${m.ongoing_weddings ?? 0} ongoing · ${m.upcoming_weddings ?? 0} upcoming`} />
        <KpiCard label="Platform Users" value={m.total_users ?? 0} sub={`${m.active_users ?? 0} active`} accent="indigo" />
        <KpiCard label="Employees" value={m.total_employees ?? 0} sub={`${m.active_employees ?? 0} active`} accent="teal" />
        <KpiCard label="Completed Weddings" value={m.completed_weddings ?? 0} sub={`${m.ongoing_weddings ?? 0} currently live`} accent="amber" />
      </div>

      <SubTabBar tabs={tabs} active={tab} onChange={setTab} />

      {/* Search bar for filterable lists */}
      {['organisations', 'weddings', 'users'].includes(tab) && (
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[220px] max-w-md">
            <Search className="h-3.5 w-3.5 text-[#7c5647] absolute left-3 top-2.5" />
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={`Search ${tab}...`}
              className="w-full rounded-xl border border-[#dfbda7] bg-white pl-8 pr-3 py-2 text-xs"
            />
          </div>
          {tab === 'organisations' && (
            <select
              value={orgFilter}
              onChange={(e) => setOrgFilter(e.target.value)}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-semibold"
            >
              <option value="ALL">All Statuses</option>
              <option value="PENDING_APPROVAL">Pending Approval</option>
              <option value="APPROVED">Approved</option>
              <option value="REJECTED">Rejected</option>
              <option value="SUSPENDED">Suspended</option>
            </select>
          )}
          {tab === 'weddings' && (
            <select
              value={weddingFilter}
              onChange={(e) => setWeddingFilter(e.target.value)}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-semibold"
            >
              <option value="all">All Statuses</option>
              <option value="upcoming">Upcoming</option>
              <option value="ongoing">Ongoing</option>
              <option value="completed">Completed</option>
            </select>
          )}
          {tab === 'users' && (
            <select
              value={userRoleFilter}
              onChange={(e) => setUserRoleFilter(e.target.value)}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-semibold"
            >
              <option value="all">All Roles</option>
              <option value="admin">Admin</option>
              <option value="organisation">Organisation</option>
              <option value="employee">Employee</option>
              <option value="bride">Bride</option>
              <option value="groom">Groom</option>
              <option value="guest">Guest</option>
            </select>
          )}
        </div>
      )}

      {/* TAB 1: ORGANISATIONS */}
      {tab === 'organisations' && (
        <section className="jaipur-card rounded-2xl overflow-hidden">
          <div className="jaipur-card-header px-5 py-3 flex items-center justify-between">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">
              Registered Organisations ({filteredOrgs.length})
            </h3>
          </div>
          <div className="p-4 space-y-4">
            {editingOrg && (
              <form
                onSubmit={handleSaveOrgEdit}
                className="rounded-xl border border-[#c96228] bg-[#fffaf4] p-4 grid grid-cols-1 sm:grid-cols-4 gap-2.5 text-xs"
              >
                <input
                  required
                  value={editingOrg.name}
                  onChange={(e) => setEditingOrg({ ...editingOrg, name: e.target.value })}
                  placeholder="Org Name"
                  className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                />
                <input
                  required
                  value={editingOrg.city}
                  onChange={(e) => setEditingOrg({ ...editingOrg, city: e.target.value })}
                  placeholder="City"
                  className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                />
                <input
                  required
                  value={editingOrg.plan}
                  onChange={(e) => setEditingOrg({ ...editingOrg, plan: e.target.value })}
                  placeholder="Plan (Standard / Royal)"
                  className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                />
                <div className="flex gap-2">
                  <button
                    type="submit"
                    className="flex-1 rounded-xl bg-[#9f1d45] text-white font-bold py-2 cursor-pointer"
                  >
                    Save
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditingOrg(null)}
                    className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2 cursor-pointer"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            )}

            {filteredOrgs.length === 0 ? (
              <EmptyState title="No organisations match this filter" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-[#7c5647] border-b border-[#ebd6c7]">
                      <th className="py-2 pr-3">Organisation</th>
                      <th className="py-2 pr-3">Code</th>
                      <th className="py-2 pr-3">City / Plan</th>
                      <th className="py-2 pr-3">Staff Seq</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredOrgs.map((o) => (
                      <tr key={o.id} className="border-b border-[#f5e7dc]">
                        <td className="py-2.5 pr-3">
                          <div className="font-bold text-[#3b1521]">{o.name}</div>
                          <div className="text-[11px] text-[#7c5647]">{o.contact_email}</div>
                        </td>
                        <td className="py-2.5 pr-3 font-mono font-bold text-[#9f1d45]">{o.org_code}</td>
                        <td className="py-2.5 pr-3">
                          {o.city} · <span className="text-[#7c5647]">{o.plan || 'Standard'}</span>
                        </td>
                        <td className="py-2.5 pr-3 font-mono">{o.employee_seq}</td>
                        <td className="py-2.5 pr-3">
                          <StatusPill value={o.approval_status} />
                        </td>
                        <td className="py-2.5 text-right space-x-1.5 whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => setEditingOrg({ ...o })}
                            className="rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                          >
                            Edit
                          </button>
                          {o.approval_status !== 'APPROVED' && (
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmState({
                                  kind: 'org_decision',
                                  orgId: o.id,
                                  decision: 'APPROVED',
                                  title: `Approve ${o.name}?`,
                                  description: `Organisation ${o.org_code} will gain access to wedding management, staff IDs, and invitations.`,
                                  confirmLabel: 'Approve Organisation',
                                })
                              }
                              className="rounded-lg bg-emerald-600 text-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                            >
                              Approve
                            </button>
                          )}
                          {o.approval_status !== 'REJECTED' && (
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmState({
                                  kind: 'org_decision',
                                  orgId: o.id,
                                  decision: 'REJECTED',
                                  reason: 'Rejected by platform admin',
                                  title: `Reject ${o.name}?`,
                                  description: 'This blocks the organisation and invalidates all active staff sessions.',
                                  confirmLabel: 'Reject',
                                  danger: true,
                                })
                              }
                              className="rounded-lg bg-red-600 text-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                            >
                              Reject
                            </button>
                          )}
                          {o.approval_status === 'APPROVED' && (
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmState({
                                  kind: 'org_decision',
                                  orgId: o.id,
                                  decision: 'SUSPENDED',
                                  reason: 'Suspended for review',
                                  title: `Suspend ${o.name}?`,
                                  description: 'Suspending immediately revokes all active tokens for this organisation.',
                                  confirmLabel: 'Suspend',
                                  danger: true,
                                })
                              }
                              className="rounded-lg bg-amber-600 text-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                            >
                              Suspend
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      )}

      {/* TAB 2: ALL WEDDINGS */}
      {tab === 'weddings' && (
        <section className="jaipur-card rounded-2xl overflow-hidden">
          <div className="jaipur-card-header px-5 py-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">
              Platform Weddings ({filteredWeddings.length})
            </h3>
          </div>
          <div className="p-4">
            {filteredWeddings.length === 0 ? (
              <EmptyState title="No weddings match this filter" />
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {filteredWeddings.map((w) => (
                  <div key={w.id} className="rounded-xl border border-[#e6cab6] bg-white p-4 text-xs space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="font-bold text-[#3b1521] text-sm">{w.title}</p>
                        <p className="text-[#7c5647]">
                          {w.couple_names} · <span className="font-mono font-semibold">{w.org_code}</span> ({w.organisation_name})
                        </p>
                      </div>
                      <StatusPill value={w.status} />
                    </div>
                    <p className="text-[11px] text-[#7c5647]">
                      {w.venue}, {w.city} · {w.start_date} to {w.end_date}
                    </p>
                    <div className="w-full bg-[#f5e7dc] rounded-full h-2 overflow-hidden">
                      <div
                        className="bg-gradient-to-r from-[#9f1d45] to-[#d97706] h-2"
                        style={{ width: `${w.progress_pct}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      )}

      {/* TAB 3: USERS */}
      {tab === 'users' && (
        <section className="jaipur-card rounded-2xl overflow-hidden">
          <div className="jaipur-card-header px-5 py-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">
              Platform Users ({filteredUsers.length})
            </h3>
          </div>
          <div className="p-4 overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-[#7c5647] border-b border-[#ebd6c7]">
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-3">Contact</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredUsers.map((u) => (
                  <tr key={u.id} className="border-b border-[#f5e7dc]">
                    <td className="py-2 pr-3 font-semibold text-[#3b1521]">{u.full_name}</td>
                    <td className="py-2 pr-3">
                      <StatusPill value={u.role} />
                    </td>
                    <td className="py-2 pr-3">{u.email || u.phone}</td>
                    <td className="py-2 pr-3">{u.is_active ? 'Active' : 'Deactivated'}</td>
                    <td className="py-2 text-right">
                      <button
                        type="button"
                        onClick={() =>
                          setConfirmState({
                            kind: 'user_status',
                            userId: u.id,
                            nextActive: !u.is_active,
                            label: u.full_name,
                            title: `${u.is_active ? 'Deactivate' : 'Activate'} ${u.full_name}?`,
                            description: u.is_active
                              ? 'Deactivating immediately revokes all active sessions for this user.'
                              : 'This will restore sign-in access for this account.',
                            confirmLabel: u.is_active ? 'Deactivate' : 'Activate',
                            danger: u.is_active,
                          })
                        }
                        className="rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                      >
                        {u.is_active ? 'Deactivate' : 'Activate'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 4: ANALYTICS & AUDIT ACTIVITY */}
      {tab === 'analytics' && (
        <div className="space-y-5">
          {runtime && (
            <section className="jaipur-card rounded-2xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="font-royal text-lg font-bold text-[#7a1837] flex items-center gap-2">
                    <Database className="h-4 w-4 text-[#9f1d45]" />
                    Redis Caching, Optimistic Concurrency, Idempotency &amp; Job Queue
                  </h3>
                  <p className="text-[11px] text-[#7c5647]">
                    Store Mode: <strong className="font-mono text-[#7a1837]">{runtime.cache?.backend_mode}</strong> · Solver:{' '}
                    <span className="font-mono">{runtime.cache?.solver_version}</span>
                  </p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    await clearRuntimeCache()
                    const rt = await fetchRuntimeStatus().catch(() => null)
                    if (rt) setRuntime(rt)
                    setMessage('Cleared distributed solver result cache.')
                  }}
                  className="rounded-xl border border-[#dfbda7] bg-white px-3 py-1.5 text-xs font-semibold text-[#9f1d45] hover:bg-[#fdf0f5] cursor-pointer"
                >
                  Clear Result Cache
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                <div className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-3">
                  <div className="text-[10px] font-bold uppercase text-[#7c5647]">Distributed Cache</div>
                  <div className="mt-1 font-mono text-lg font-bold text-[#7a1837]">
                    {runtime.cache?.hit_rate_pct ?? 0}% hit
                  </div>
                  <div className="text-[11px] text-[#7c5647]">
                    Hits: {runtime.cache?.hits ?? 0} · Misses: {runtime.cache?.misses ?? 0} · Keys: {runtime.cache?.cached_entries ?? 0}
                  </div>
                </div>
                <div className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-3">
                  <div className="text-[10px] font-bold uppercase text-[#7c5647]">Idempotent APIs</div>
                  <div className="mt-1 font-mono text-lg font-bold text-indigo-800">
                    {runtime.idempotency?.tracked_keys ?? 0} keys
                  </div>
                  <div className="text-[11px] text-[#7c5647]">
                    Replays: {runtime.idempotency?.replays_served ?? 0} · Mismatches: {runtime.idempotency?.payload_mismatch_rejections ?? 0}
                  </div>
                </div>
                <div className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-3">
                  <div className="text-[10px] font-bold uppercase text-[#7c5647]">Fault-Tolerant Jobs</div>
                  <div className="mt-1 font-mono text-lg font-bold text-teal-800">
                    {runtime.jobs?.total_jobs ?? 0} jobs
                  </div>
                  <div className="text-[11px] text-[#7c5647]">
                    Completed: {runtime.jobs?.by_status?.COMPLETED ?? 0} · DLQ: {runtime.jobs?.dead_letter_count ?? 0}
                  </div>
                </div>
                <div className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-3">
                  <div className="text-[10px] font-bold uppercase text-[#7c5647]">Real-Time WebSocket</div>
                  <div className="mt-1 font-mono text-lg font-bold text-emerald-800">
                    {runtime.websocket?.active_connections ?? 0} live
                  </div>
                  <div className="text-[11px] text-[#7c5647]">
                    Channels: {runtime.websocket?.active_channels ?? 0} · Pushed: {runtime.websocket?.messages_broadcast ?? 0}
                  </div>
                </div>
              </div>
            </section>
          )}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <section className="jaipur-card rounded-2xl p-5 space-y-4">
            <h3 className="font-royal text-lg font-bold text-[#7a1837] flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-[#9f1d45]" /> System Breakdown
            </h3>
            <div className="space-y-2.5 text-xs">
              <p className="font-bold text-[#5a2b20]">Users by Role</p>
              {Object.entries(data?.analytics?.users_by_role || {}).map(([role, count]) => (
                <div key={role} className="flex items-center justify-between gap-3">
                  <span className="uppercase font-semibold text-[#7c5647] w-28">{role}</span>
                  <div className="flex-1 bg-[#f5e7dc] rounded-full h-2.5 overflow-hidden">
                    <div
                      className="bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] h-2.5"
                      style={{ width: `${Math.min(100, Math.round((count / Math.max(1, m.total_users)) * 100))}%` }}
                    />
                  </div>
                  <span className="font-bold w-8 text-right">{count}</span>
                </div>
              ))}
            </div>
          </section>

          <section className="jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837] flex items-center gap-2">
              <Activity className="h-4 w-4 text-[#9f1d45]" /> Recent Security &amp; Platform Activity
            </h3>
            <div className="space-y-1.5 max-h-[380px] overflow-y-auto pr-1">
              {(data?.recent_audit_logs || []).map((log) => (
                <div key={log.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-bold text-[#9f1d45]">{log.event_type}</span>
                    <span className="text-[10px] text-[#7c5647]">
                      {log.created_at ? new Date(log.created_at).toLocaleString() : ''}
                    </span>
                  </div>
                  <p className="text-[11px] text-[#7c5647] mt-0.5">
                    Role: <strong>{log.actor_role}</strong> · Target: {log.target_type || '—'} #{log.target_id || '—'}
                  </p>
                </div>
              ))}
            </div>
          </section>
          </div>
        </div>
      )}

      {/* TAB 6: PLATFORM SETTINGS */}
      {tab === 'settings' && (
        <section className="jaipur-card rounded-2xl p-5 space-y-4">
          <h3 className="font-royal text-lg font-bold text-[#7a1837]">Persisted Platform Settings</h3>
          <form onSubmit={handleSaveSettings} className="space-y-3 max-w-2xl">
            {(data?.settings || []).map((s) => (
              <label key={s.key} className="block text-xs">
                <span className="font-bold text-[#5a2b20] font-mono">{s.key}</span>
                <span className="block text-[11px] text-[#7c5647] mb-1">{s.description}</span>
                <input
                  value={settingsDraft[s.key] ?? ''}
                  onChange={(e) => setSettingsDraft({ ...settingsDraft, [s.key]: e.target.value })}
                  className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                />
              </label>
            ))}
            <button
              type="submit"
              disabled={savingSettings}
              className="rounded-xl bg-gradient-to-r from-[#1f2a68] to-[#5b21b6] px-5 py-2.5 text-xs font-bold text-white cursor-pointer"
            >
              {savingSettings ? 'Saving...' : 'Save Platform Settings'}
            </button>
          </form>
        </section>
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
