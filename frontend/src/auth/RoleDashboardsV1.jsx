import { useCallback, useEffect, useState } from 'react'
import {
  AlertTriangle,
  Building2,
  Calendar,
  CheckCircle2,
  Heart,
  KeyRound,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  UserCheck,
  Users,
} from 'lucide-react'
import {
  addCoupleGuestProfileV1,
  assignOrgEmployeeV1,
  changeOwnPassword,
  createOrgEmployeeV1,
  createOrgWeddingV1,
  decideOrganisationV1,
  fetchAdminOverviewV1,
  fetchCoupleDashboardV1,
  fetchCoupleWeddingV1,
  fetchEmployeeDashboardV1,
  fetchGuestDashboardV1,
  fetchOrgDashboardV1,
  fetchOrgInvitationsV1,
  fetchOrgStatusV1,
  issueCoupleGuestInviteV1,
  issueOrgInvitationV1,
  regenerateOrgInvitationV1,
  resetOrgEmployeePasswordV1,
  revokeOrgInvitationV1,
  setOrgEmployeeStatusV1,
  setUserStatusV1,
  updateGuestRsvpV1,
} from './authV1Api'

/* --------------------------------------------------------------------------
 * 1. ADMIN DASHBOARD V1
 * ------------------------------------------------------------------------ */
export function AdminDashboardV1({ onOpenSolver }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [msg, setMsg] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setData(await fetchAdminOverviewV1())
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const handleDecision = async (orgId, decision) => {
    try {
      const res = await decideOrganisationV1(orgId, decision)
      setMsg(res.message)
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleToggleUser = async (userId, nextActive) => {
    try {
      await setUserStatusV1(userId, nextActive)
      setMsg(`User #${userId} ${nextActive ? 'activated' : 'deactivated'}.`)
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading) return <div className="jaipur-card rounded-2xl p-6 text-xs text-[#7c5647]">Loading Admin Console...</div>

  return (
    <div className="space-y-5">
      <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#1f2a68] to-[#5b21b6] text-white flex items-center justify-center">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-royal text-2xl font-bold text-[#7a1837]">Admin &amp; Developer Console</h2>
            <p className="text-xs text-[#7c5647]">Approve organisations, manage accounts, and monitor platform audit logs</p>
          </div>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={load}
            className="inline-flex items-center gap-1 rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-semibold text-[#7a1837] cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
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

      {error && <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-800">{error}</div>}
      {msg && <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2 text-xs text-emerald-900">{msg}</div>}

      {data && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            {[
              ['Organisations', data.metrics.total_organisations],
              ['Pending Approval', data.metrics.pending_organisations],
              ['Approved Orgs', data.metrics.approved_organisations],
              ['Weddings', data.metrics.total_weddings],
              ['Users', data.metrics.total_users],
            ].map(([label, val]) => (
              <div key={label} className="jaipur-card rounded-xl p-4">
                <p className="text-[11px] text-[#7c5647] font-semibold">{label}</p>
                <p className="font-royal text-2xl font-bold text-[#7a1837] mt-1">{val}</p>
              </div>
            ))}
          </div>

          <section className="jaipur-card rounded-2xl overflow-hidden">
            <div className="jaipur-card-header px-5 py-3">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">Organisations &amp; Approvals</h3>
            </div>
            <div className="p-4 overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-[#7c5647] border-b border-[#ebd6c7]">
                    <th className="py-2 pr-3">Organisation</th>
                    <th className="py-2 pr-3">Code</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {data.organisations.map((o) => (
                    <tr key={o.id} className="border-b border-[#f5e7dc]">
                      <td className="py-2.5 pr-3 font-semibold text-[#3b1521]">
                        {o.name} <span className="text-[#7c5647] font-normal">({o.contact_email})</span>
                      </td>
                      <td className="py-2.5 pr-3 font-mono font-bold text-[#9f1d45]">{o.org_code}</td>
                      <td className="py-2.5 pr-3">
                        <span className="rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2 py-0.5 text-[10px] font-bold">
                          {o.approval_status}
                        </span>
                      </td>
                      <td className="py-2.5 text-right space-x-1.5">
                        {o.approval_status !== 'APPROVED' && (
                          <button
                            type="button"
                            onClick={() => handleDecision(o.id, 'APPROVED')}
                            className="rounded-lg bg-emerald-600 text-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                          >
                            Approve
                          </button>
                        )}
                        {o.approval_status !== 'REJECTED' && (
                          <button
                            type="button"
                            onClick={() => handleDecision(o.id, 'REJECTED')}
                            className="rounded-lg bg-red-600 text-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                          >
                            Reject
                          </button>
                        )}
                        {o.approval_status === 'APPROVED' && (
                          <button
                            type="button"
                            onClick={() => handleDecision(o.id, 'SUSPENDED')}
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
          </section>

          <section className="jaipur-card rounded-2xl overflow-hidden">
            <div className="jaipur-card-header px-5 py-3">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">Platform Users</h3>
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
                  {data.users.map((u) => (
                    <tr key={u.id} className="border-b border-[#f5e7dc]">
                      <td className="py-2 pr-3 font-semibold">{u.full_name}</td>
                      <td className="py-2 pr-3 uppercase font-bold text-[#9f1d45]">{u.role}</td>
                      <td className="py-2 pr-3">{u.email || u.phone}</td>
                      <td className="py-2 pr-3">{u.is_active ? 'Active' : 'Deactivated'}</td>
                      <td className="py-2 text-right">
                        <button
                          type="button"
                          onClick={() => handleToggleUser(u.id, !u.is_active)}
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
        </>
      )}
    </div>
  )
}

/* --------------------------------------------------------------------------
 * 2. ORGANISATION DASHBOARD V1
 * ------------------------------------------------------------------------ */
export function OrganisationDashboardV1({ onOpenSolver }) {
  const [statusInfo, setStatusInfo] = useState(null)
  const [dash, setDash] = useState(null)
  const [selectedWeddingId, setSelectedWeddingId] = useState(null)
  const [invitations, setInvitations] = useState([])
  const [oneTimeSecret, setOneTimeSecret] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)

  const [weddingForm, setWeddingForm] = useState({
    title: '',
    couple_names: '',
    city: 'Jaipur',
    venue: 'Rambagh Palace Lawns',
    start_date: '2026-11-20',
    end_date: '2026-11-22',
  })
  const [empForm, setEmpForm] = useState({
    full_name: '',
    email: '',
    designation: 'Lead Coordinator',
    password: '',
  })
  const [invForm, setInvForm] = useState({
    invite_type: 'bride',
    intended_name: '',
    intended_phone: '',
    intended_email: '',
  })
  const [assignForm, setAssignForm] = useState({
    employee_user_id: '',
    assignment_role: 'head',
    responsibility: 'Seating & guest coordination',
  })

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const st = await fetchOrgStatusV1()
      setStatusInfo(st.organisation)
      if (st.organisation?.approval_status === 'APPROVED') {
        const d = await fetchOrgDashboardV1()
        setDash(d)
        if (!selectedWeddingId && d.weddings?.length) {
          setSelectedWeddingId(d.weddings[0].id)
        }
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [selectedWeddingId])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!selectedWeddingId || statusInfo?.approval_status !== 'APPROVED') return
    fetchOrgInvitationsV1(selectedWeddingId)
      .then((res) => setInvitations(res.invitations || []))
      .catch(() => {})
  }, [selectedWeddingId, statusInfo])

  if (loading) return <div className="jaipur-card rounded-2xl p-6 text-xs text-[#7c5647]">Loading Organisation Hub...</div>

  if (statusInfo && statusInfo.approval_status !== 'APPROVED') {
    return (
      <div className="jaipur-card rounded-2xl p-8 text-center space-y-3 border-2 border-amber-300">
        <AlertTriangle className="h-10 w-10 text-amber-600 mx-auto" />
        <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
          {statusInfo.name} ({statusInfo.org_code}) — {statusInfo.approval_status}
        </h2>
        <p className="text-xs text-[#7c5647] max-w-lg mx-auto">
          Your organisation registration is currently <strong>{statusInfo.approval_status}</strong>. Once a
          Shunya Admin approves your account, wedding creation, employee ID provisioning, and invitation
          management will unlock automatically.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#9f1d45] to-[#c96228] text-white flex items-center justify-center">
            <Building2 className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
              {dash?.organisation?.name} ({dash?.organisation?.org_code})
            </h2>
            <p className="text-xs text-[#7c5647]">Approved Organisation · Manage weddings, staff IDs, and invitations</p>
          </div>
        </div>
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

      {error && <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-800">{error}</div>}
      {oneTimeSecret && (
        <div className="rounded-xl border-2 border-emerald-400 bg-emerald-50 px-4 py-3 text-xs text-emerald-950 flex items-center justify-between gap-3">
          <span>
            <strong>{oneTimeSecret.label}:</strong>{' '}
            <code className="font-mono font-bold bg-white px-2 py-0.5 rounded border border-emerald-300">
              {oneTimeSecret.value}
            </code>{' '}
            (Shown once — copy now!)
          </span>
          <button type="button" onClick={() => setOneTimeSecret(null)} className="text-[11px] font-bold underline cursor-pointer">
            Dismiss
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Create Wedding */}
        <section className="jaipur-card rounded-2xl p-5 space-y-3">
          <h3 className="font-royal text-lg font-bold text-[#7a1837] flex items-center gap-2">
            <Calendar className="h-4 w-4 text-[#9f1d45]" /> Create Wedding
          </h3>
          <form
            onSubmit={async (e) => {
              e.preventDefault()
              setError(null)
              try {
                const res = await createOrgWeddingV1(weddingForm)
                setWeddingForm({ ...weddingForm, title: '', couple_names: '' })
                setSelectedWeddingId(res.wedding.id)
                load()
              } catch (err) {
                setError(err.message)
              }
            }}
            className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs"
          >
            <input
              required
              placeholder="Wedding Title"
              value={weddingForm.title}
              onChange={(e) => setWeddingForm({ ...weddingForm, title: e.target.value })}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
            />
            <input
              required
              placeholder="Couple Names (e.g. Ananya & Vikram)"
              value={weddingForm.couple_names}
              onChange={(e) => setWeddingForm({ ...weddingForm, couple_names: e.target.value })}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
            />
            <input
              type="date"
              value={weddingForm.start_date}
              onChange={(e) => setWeddingForm({ ...weddingForm, start_date: e.target.value })}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
            />
            <input
              type="date"
              value={weddingForm.end_date}
              onChange={(e) => setWeddingForm({ ...weddingForm, end_date: e.target.value })}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
            />
            <button
              type="submit"
              className="sm:col-span-2 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-[#fff8f0] cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5 inline mr-1" /> Create Wedding
            </button>
          </form>

          <div className="space-y-1.5 pt-2">
            {(dash?.weddings || []).map((w) => (
              <button
                key={w.id}
                type="button"
                onClick={() => setSelectedWeddingId(w.id)}
                className={`w-full text-left rounded-xl border px-3 py-2 text-xs transition cursor-pointer ${
                  selectedWeddingId === w.id
                    ? 'border-[#9f1d45] bg-[#fdf0f5]'
                    : 'border-[#e6cab6] bg-white'
                }`}
              >
                <div className="font-bold text-[#3b1521]">{w.title}</div>
                <div className="text-[11px] text-[#7c5647]">
                  {w.couple_names} · {w.start_date} to {w.end_date} · {w.status}
                </div>
              </button>
            ))}
          </div>
        </section>

        {/* Create & Manage Employees (ORGCODE-0001) */}
        <section className="jaipur-card rounded-2xl p-5 space-y-3">
          <h3 className="font-royal text-lg font-bold text-[#7a1837] flex items-center gap-2">
            <UserCheck className="h-4 w-4 text-[#0d9488]" /> Organisation Employees
          </h3>
          <form
            onSubmit={async (e) => {
              e.preventDefault()
              setError(null)
              try {
                const res = await createOrgEmployeeV1(empForm)
                setOneTimeSecret({
                  label: `Created Employee ${res.employee.full_name} — Employee ID`,
                  value: res.employee.employee_code,
                })
                setEmpForm({ full_name: '', email: '', designation: 'Coordinator', password: '' })
                load()
              } catch (err) {
                setError(err.message)
              }
            }}
            className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs"
          >
            <input
              required
              placeholder="Employee Full Name"
              value={empForm.full_name}
              onChange={(e) => setEmpForm({ ...empForm, full_name: e.target.value })}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
            />
            <input
              required
              type="email"
              placeholder="Employee Email"
              value={empForm.email}
              onChange={(e) => setEmpForm({ ...empForm, email: e.target.value })}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
            />
            <input
              placeholder="Designation"
              value={empForm.designation}
              onChange={(e) => setEmpForm({ ...empForm, designation: e.target.value })}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
            />
            <input
              required
              type="password"
              placeholder="Initial Password (8+ chars, Aa1)"
              value={empForm.password}
              onChange={(e) => setEmpForm({ ...empForm, password: e.target.value })}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
            />
            <button
              type="submit"
              className="sm:col-span-2 rounded-xl bg-gradient-to-r from-[#0d9488] to-[#1f2a68] py-2 font-bold text-[#fff8f0] cursor-pointer"
            >
              Provision Employee ID
            </button>
          </form>

          <div className="space-y-1.5 pt-2">
            {(dash?.employees || []).map((e) => (
              <div
                key={e.user_id}
                className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex flex-wrap items-center justify-between gap-2"
              >
                <div>
                  <span className="font-mono font-bold text-[#9f1d45] mr-2">{e.employee_code}</span>
                  <span className="font-semibold">{e.full_name}</span> ({e.designation})
                </div>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    onClick={async () => {
                      const res = await resetOrgEmployeePasswordV1(e.user_id)
                      setOneTimeSecret({
                        label: `Password Reset Token for ${e.employee_code}`,
                        value: res.reset_token,
                      })
                    }}
                    className="rounded-lg border border-[#dfbda7] px-2 py-1 text-[10px] font-semibold cursor-pointer"
                  >
                    Reset Password
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await setOrgEmployeeStatusV1(e.user_id, !e.is_active)
                      load()
                    }}
                    className="rounded-lg border border-[#dfbda7] px-2 py-1 text-[10px] font-semibold cursor-pointer"
                  >
                    {e.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Selected Wedding: Issue Invitations & Assign Staff */}
      {selectedWeddingId && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <section className="jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">
              Issue Individual Invitations (Wedding #{selectedWeddingId})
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
                    label: `${invForm.invite_type.toUpperCase()} Access Code for ${invForm.intended_name}`,
                    value: res.access_code,
                  })
                  setInvForm({ invite_type: 'guest', intended_name: '', intended_phone: '', intended_email: '' })
                  const list = await fetchOrgInvitationsV1(selectedWeddingId)
                  setInvitations(list.invitations || [])
                } catch (err) {
                  setError(err.message)
                }
              }}
              className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs"
            >
              <select
                value={invForm.invite_type}
                onChange={(e) => setInvForm({ ...invForm, invite_type: e.target.value })}
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              >
                <option value="bride">Bride (Separate Account)</option>
                <option value="groom">Groom (Separate Account)</option>
                <option value="guest">Individual Guest</option>
              </select>
              <input
                required
                placeholder="Intended Name"
                value={invForm.intended_name}
                onChange={(e) => setInvForm({ ...invForm, intended_name: e.target.value })}
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <input
                placeholder="Phone (+91...)"
                value={invForm.intended_phone}
                onChange={(e) => setInvForm({ ...invForm, intended_phone: e.target.value })}
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <input
                type="email"
                placeholder="Email (optional)"
                value={invForm.intended_email}
                onChange={(e) => setInvForm({ ...invForm, intended_email: e.target.value })}
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <button
                type="submit"
                className="sm:col-span-2 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-[#fff8f0] cursor-pointer"
              >
                Generate Single-Use Access Code
              </button>
            </form>

            <div className="space-y-1.5 pt-1">
              {invitations.map((inv) => (
                <div key={inv.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex items-center justify-between gap-2">
                  <div>
                    <span className="uppercase font-bold text-[#9f1d45] mr-1.5">{inv.invite_type}</span>
                    <span className="font-semibold">{inv.intended_name}</span> ·{' '}
                    <span className="text-[11px] text-[#7c5647]">{inv.status}</span>
                  </div>
                  {inv.status === 'pending' && (
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        onClick={async () => {
                          const res = await regenerateOrgInvitationV1(inv.id)
                          setOneTimeSecret({ label: `Regenerated code for ${inv.intended_name}`, value: res.access_code })
                          const list = await fetchOrgInvitationsV1(selectedWeddingId)
                          setInvitations(list.invitations || [])
                        }}
                        className="rounded-lg border border-[#dfbda7] px-2 py-0.5 text-[10px] font-semibold cursor-pointer"
                      >
                        Regenerate
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          await revokeOrgInvitationV1(inv.id)
                          const list = await fetchOrgInvitationsV1(selectedWeddingId)
                          setInvitations(list.invitations || [])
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
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">
              Assign Employee to Wedding #{selectedWeddingId}
            </h3>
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
                  load()
                } catch (err) {
                  setError(err.message)
                }
              }}
              className="space-y-2.5 text-xs"
            >
              <select
                required
                value={assignForm.employee_user_id}
                onChange={(e) => setAssignForm({ ...assignForm, employee_user_id: e.target.value })}
                className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              >
                <option value="">Select Employee...</option>
                {(dash?.employees || [])
                  .filter((e) => e.is_active)
                  .map((e) => (
                    <option key={e.user_id} value={e.user_id}>
                      {e.employee_code} — {e.full_name}
                    </option>
                  ))}
              </select>
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={assignForm.assignment_role}
                  onChange={(e) => setAssignForm({ ...assignForm, assignment_role: e.target.value })}
                  className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                >
                  <option value="head">Employee Head</option>
                  <option value="member">Team Member</option>
                </select>
                <input
                  required
                  placeholder="Responsibility"
                  value={assignForm.responsibility}
                  onChange={(e) => setAssignForm({ ...assignForm, responsibility: e.target.value })}
                  className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                />
              </div>
              <button
                type="submit"
                className="w-full rounded-xl bg-gradient-to-r from-[#0d9488] to-[#1f2a68] py-2 font-bold text-[#fff8f0] cursor-pointer"
              >
                Assign to Wedding
              </button>
            </form>
          </section>
        </div>
      )}
    </div>
  )
}

/* --------------------------------------------------------------------------
 * 3. EMPLOYEE DASHBOARD V1
 * ------------------------------------------------------------------------ */
export function EmployeeDashboardV1({ onOpenSolver, onUserUpdated }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [msg, setMsg] = useState(null)
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')

  const load = useCallback(async () => {
    try {
      setData(await fetchEmployeeDashboardV1())
    } catch (err) {
      setError(err.message)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const handlePasswordChange = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      const res = await changeOwnPassword(currentPassword, newPassword)
      setMsg('Password updated successfully.')
      setCurrentPassword('')
      setNewPassword('')
      if (onUserUpdated && res.user) onUserUpdated(res.user)
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="space-y-5">
      <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#0d9488] to-[#1f2a68] text-white flex items-center justify-center">
            <UserCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
              Employee Workspace · <span className="font-mono">{data?.employee?.employee_code}</span>
            </h2>
            <p className="text-xs text-[#7c5647]">
              {data?.employee?.organisation_name} · {data?.employee?.designation} ·{' '}
              {data?.weddings_handled_count ?? 0} assigned wedding(s)
            </p>
          </div>
        </div>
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

      {error && <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-800">{error}</div>}
      {msg && <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2 text-xs text-emerald-900">{msg}</div>}

      {data?.employee?.must_change_password && (
        <section className="jaipur-card rounded-2xl p-5 border-2 border-amber-300 space-y-3">
          <h3 className="font-royal text-lg font-bold text-[#7a1837] flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-amber-600" /> Password Update Required
          </h3>
          <p className="text-xs text-[#7c5647]">
            Please replace your initial or temporary password before continuing.
          </p>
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
              className="rounded-xl bg-gradient-to-r from-[#0d9488] to-[#1f2a68] py-2 font-bold text-[#fff8f0] cursor-pointer"
            >
              Update Password
            </button>
          </form>
        </section>
      )}

      <section className="jaipur-card rounded-2xl p-5 space-y-3">
        <h3 className="font-royal text-lg font-bold text-[#7a1837]">Assigned Weddings &amp; Responsibilities</h3>
        {(data?.assignments || []).length === 0 ? (
          <p className="text-xs text-[#7c5647]">No weddings have been assigned to you yet.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {data.assignments.map((a) => (
              <div key={a.id} className="rounded-xl border border-[#e6cab6] bg-white p-4 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[#3b1521]">{a.wedding_title}</span>
                  <span className="rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2 py-0.5 text-[10px] font-bold uppercase text-[#9f1d45]">
                    {a.assignment_role}
                  </span>
                </div>
                <p className="text-[#7c5647]">{a.responsibility}</p>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

/* --------------------------------------------------------------------------
 * 4. BRIDE / GROOM DASHBOARD V1
 * ------------------------------------------------------------------------ */
export function CoupleDashboardV1({ user }) {
  const [dash, setDash] = useState(null)
  const [detail, setDetail] = useState(null)
  const [guestForm, setGuestForm] = useState({ solver_guest_id: 1, full_name: '', phone: '', family_id: 'FAM-01' })
  const [inviteForm, setInviteForm] = useState({ intended_name: '', intended_phone: '', intended_email: '' })
  const [issuedCode, setIssuedCode] = useState(null)
  const [error, setError] = useState(null)

  const load = useCallback(async () => {
    try {
      const d = await fetchCoupleDashboardV1()
      setDash(d)
      if (d.weddings?.[0]) {
        setDetail(await fetchCoupleWeddingV1(d.weddings[0].id))
      }
    } catch (err) {
      setError(err.message)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const activeWedding = detail?.wedding

  return (
    <div className="space-y-5">
      <div className="jaipur-card rounded-2xl p-5 flex items-center gap-3">
        <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#9f1d45] to-[#d97706] text-white flex items-center justify-center">
          <Heart className="h-5 w-5" />
        </div>
        <div>
          <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
            {activeWedding?.title || 'Personal Wedding Dashboard'}
          </h2>
          <p className="text-xs text-[#7c5647]">
            Signed in as <strong className="uppercase">{user?.role}</strong> ({user?.full_name}) · Independent couple account
          </p>
        </div>
      </div>

      {error && <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-800">{error}</div>}
      {issuedCode && (
        <div className="rounded-xl border-2 border-emerald-400 bg-emerald-50 px-4 py-3 text-xs text-emerald-950">
          Individual Guest Access Code: <code className="font-mono font-bold bg-white px-2 py-0.5 rounded">{issuedCode}</code>
        </div>
      )}

      {activeWedding && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <section className="jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Add Relative / Guest</h3>
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                setError(null)
                try {
                  await addCoupleGuestProfileV1(activeWedding.id, {
                    ...guestForm,
                    solver_guest_id: Number(guestForm.solver_guest_id),
                  })
                  setGuestForm({ ...guestForm, solver_guest_id: Number(guestForm.solver_guest_id) + 1, full_name: '', phone: '' })
                  load()
                } catch (err) {
                  setError(err.message)
                }
              }}
              className="grid grid-cols-2 gap-2.5 text-xs"
            >
              <input
                type="number"
                min={1}
                required
                value={guestForm.solver_guest_id}
                onChange={(e) => setGuestForm({ ...guestForm, solver_guest_id: e.target.value })}
                placeholder="Guest ID"
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <input
                required
                value={guestForm.full_name}
                onChange={(e) => setGuestForm({ ...guestForm, full_name: e.target.value })}
                placeholder="Full Name"
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <input
                value={guestForm.phone}
                onChange={(e) => setGuestForm({ ...guestForm, phone: e.target.value })}
                placeholder="Phone"
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <input
                value={guestForm.family_id}
                onChange={(e) => setGuestForm({ ...guestForm, family_id: e.target.value })}
                placeholder="Family ID"
                className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <button type="submit" className="col-span-2 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-[#fff8f0] cursor-pointer">
                Add to Guest List
              </button>
            </form>
            <div className="space-y-1 pt-2">
              {(detail?.guests || []).map((g) => (
                <div key={g.id} className="rounded-lg border border-[#e6cab6] bg-white px-3 py-1.5 text-xs flex justify-between">
                  <span>#{g.solver_guest_id} · <strong>{g.full_name}</strong> ({g.family_id || 'Solo'})</span>
                  <span className="text-[#7c5647]">{g.phone || g.email || '—'}</span>
                </div>
              ))}
            </div>
          </section>

          <section className="jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Invite Individual Guest</h3>
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                setError(null)
                try {
                  const res = await issueCoupleGuestInviteV1(activeWedding.id, {
                    intended_name: inviteForm.intended_name,
                    intended_phone: inviteForm.intended_phone || null,
                    intended_email: inviteForm.intended_email || null,
                  })
                  setIssuedCode(res.access_code)
                  setInviteForm({ intended_name: '', intended_phone: '', intended_email: '' })
                  load()
                } catch (err) {
                  setError(err.message)
                }
              }}
              className="space-y-2.5 text-xs"
            >
              <input
                required
                placeholder="Guest Full Name"
                value={inviteForm.intended_name}
                onChange={(e) => setInviteForm({ ...inviteForm, intended_name: e.target.value })}
                className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  placeholder="Guest Phone (+91...)"
                  value={inviteForm.intended_phone}
                  onChange={(e) => setInviteForm({ ...inviteForm, intended_phone: e.target.value })}
                  className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                />
                <input
                  type="email"
                  placeholder="Guest Email (optional)"
                  value={inviteForm.intended_email}
                  onChange={(e) => setInviteForm({ ...inviteForm, intended_email: e.target.value })}
                  className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                />
              </div>
              <button type="submit" className="w-full rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-[#fff8f0] cursor-pointer">
                Issue Individual Guest Invitation
              </button>
            </form>
          </section>
        </div>
      )}
    </div>
  )
}

/* --------------------------------------------------------------------------
 * 5. GUEST DASHBOARD V1 (Multi-Wedding Support)
 * ------------------------------------------------------------------------ */
export function GuestDashboardV1({ user }) {
  const [weddings, setWeddings] = useState([])
  const [msg, setMsg] = useState(null)
  const [error, setError] = useState(null)

  const load = useCallback(async () => {
    try {
      const res = await fetchGuestDashboardV1()
      setWeddings(res.weddings || [])
    } catch (err) {
      setError(err.message)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const handleRsvp = async (weddingId, nextStatus) => {
    try {
      await updateGuestRsvpV1(weddingId, nextStatus)
      setMsg(`Updated RSVP to ${nextStatus}.`)
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="space-y-5">
      <div className="jaipur-card rounded-2xl p-5 flex items-center gap-3">
        <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#9f1d45] to-[#db2777] text-white flex items-center justify-center">
          <Sparkles className="h-5 w-5" />
        </div>
        <div>
          <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
            Namaste, {user?.full_name} — My Wedding Invitations
          </h2>
          <p className="text-xs text-[#7c5647]">
            View your invited weddings, assigned table, and RSVP status
          </p>
        </div>
      </div>

      {error && <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-800">{error}</div>}
      {msg && <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2 text-xs text-emerald-900">{msg}</div>}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {weddings.map((item) => (
          <div key={item.wedding.id} className="jaipur-card rounded-2xl p-5 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="font-royal text-xl font-bold text-[#7a1837]">{item.wedding.title}</h3>
                <p className="text-xs text-[#7c5647]">
                  {item.wedding.couple_names} · {item.wedding.venue}, {item.wedding.city}
                </p>
                <p className="text-[11px] text-[#7c5647]">
                  {item.wedding.start_date} to {item.wedding.end_date}
                </p>
              </div>
              <span className="rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2.5 py-0.5 text-[10px] font-bold uppercase text-[#9f1d45]">
                RSVP: {item.rsvp_status}
              </span>
            </div>

            <div className="rounded-xl bg-[#fffaf4] border border-[#e6cab6] px-3.5 py-2.5 text-xs flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-[#5a2b20] font-semibold">
                <Users className="h-3.5 w-3.5 text-[#9f1d45]" /> Assigned Table:
              </span>
              <span className="font-bold text-[#7a1837]">
                {item.assigned_table_id ? `Table #${item.assigned_table_id}` : 'Pending seating allocation'}
              </span>
            </div>

            <div className="flex gap-2">
              {['confirmed', 'pending', 'declined'].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => handleRsvp(item.wedding.id, st)}
                  className={`flex-1 rounded-xl py-1.5 text-xs font-semibold capitalize transition cursor-pointer ${
                    item.rsvp_status === st
                      ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0]'
                      : 'border border-[#dfbda7] bg-white text-[#6c4134]'
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
