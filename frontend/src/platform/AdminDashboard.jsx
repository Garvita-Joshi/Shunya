import { useEffect, useState } from 'react'
import {
  Activity,
  Building2,
  Cpu,
  Plus,
  Settings,
  ShieldCheck,
  Sparkles,
  UserPlus,
  Users,
} from 'lucide-react'
import {
  adminCreateOrg,
  adminCreateUser,
  adminUpdateSettings,
  adminUpdateUser,
  fetchAdminOverview,
} from './platformApi'

const STATUS_BADGE = {
  ongoing: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  upcoming: 'bg-amber-100 text-amber-800 border-amber-200',
  completed: 'bg-slate-100 text-slate-700 border-slate-200',
}

export default function AdminDashboard({ onOpenWeddingInStudio }) {
  const [data, setData] = useState(null)
  const [section, setSection] = useState('weddings') // 'weddings' | 'users' | 'orgs' | 'settings' | 'activity'
  const [statusFilter, setStatusFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)

  const [newUser, setNewUser] = useState({
    full_name: '',
    email: '',
    password: 'User@123',
    role: 'employee',
    organisation_id: 1,
  })
  const [newOrg, setNewOrg] = useState({ name: '', city: 'Jaipur', contact_email: '', plan: 'Pro' })
  const [settingsDraft, setSettingsDraft] = useState({})

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchAdminOverview()
      setData(res)
      setSettingsDraft(res.settings || {})
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const handleCreateUser = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      await adminCreateUser({
        ...newUser,
        organisation_id: newUser.role === 'admin' ? null : Number(newUser.organisation_id) || null,
      })
      setNewUser({ full_name: '', email: '', password: 'User@123', role: 'employee', organisation_id: 1 })
      setNotice('Created new platform user successfully.')
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleUpdateUser = async (uid, patch) => {
    setError(null)
    try {
      await adminUpdateUser(uid, patch)
      setNotice('Updated user permissions / status.')
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleCreateOrg = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      await adminCreateOrg(newOrg)
      setNewOrg({ name: '', city: 'Jaipur', contact_email: '', plan: 'Pro' })
      setNotice('Organisation created.')
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleSaveSettings = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      await adminUpdateSettings(settingsDraft)
      setNotice('Platform settings saved.')
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading && !data) {
    return (
      <div className="jaipur-card rounded-2xl p-10 text-center text-xs text-[#7c5647]">
        Loading Admin / Developer Platform Telemetry...
      </div>
    )
  }

  const m = data?.metrics || {}
  const filteredWeddings = (data?.weddings || []).filter(
    (w) => statusFilter === 'all' || w.status === statusFilter
  )

  return (
    <div className="space-y-6">
      {/* Admin Hero & Telemetry KPIs */}
      <section className="jaipur-card rounded-2xl overflow-hidden">
        <div className="jaipur-card-header px-5 py-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#1f2a68] to-[#5b21b6] text-white flex items-center justify-center shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h2 className="font-royal text-2xl font-bold text-[#7a1837] leading-tight">
                Admin &amp; Developer Command Center
              </h2>
              <p className="text-xs text-[#7c5647]">
                Platform-wide monitoring of weddings, users, organisations, roles, solver performance &amp; audit trails
              </p>
            </div>
          </div>

          <div className="inline-flex flex-wrap rounded-xl border border-[#dfbda7] bg-[#f7e7da]/80 p-1 text-xs">
            {[
              { id: 'weddings', label: 'All Weddings' },
              { id: 'users', label: 'Users & Roles' },
              { id: 'orgs', label: 'Organisations' },
              { id: 'settings', label: 'Settings' },
              { id: 'activity', label: 'Activity Log' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setSection(tab.id)}
                className={`rounded-lg px-3 py-1.5 font-semibold transition cursor-pointer ${
                  section === tab.id
                    ? 'bg-gradient-to-r from-[#1f2a68] to-[#5b21b6] text-white shadow-xs'
                    : 'text-[#6c4134] hover:text-[#1f2a68]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="p-4 sm:p-5 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 bg-[#fffaf4]/70">
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">Weddings</div>
            <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">{m.total_weddings ?? 0}</div>
            <div className="text-[10px] text-[#7c5647]">
              {m.ongoing_weddings} live · {m.upcoming_weddings} up · {m.completed_weddings} done
            </div>
          </div>
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48] flex items-center gap-1">
              <Users className="h-3 w-3 text-[#9f1d45]" /> Total Users
            </div>
            <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">{m.total_users ?? 0}</div>
            <div className="text-[10px] text-[#7c5647]">{m.total_employees ?? 0} staff employees</div>
          </div>
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48] flex items-center gap-1">
              <Building2 className="h-3 w-3 text-[#d97706]" /> Organisations
            </div>
            <div className="mt-1 font-mono text-lg font-bold text-[#1f2a68]">{m.total_organisations ?? 0}</div>
            <div className="text-[10px] text-[#7c5647]">Active event firms</div>
          </div>
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">Guests Managed</div>
            <div className="mt-1 font-mono text-lg font-bold text-[#047857]">{m.total_guests_managed ?? 0}</div>
            <div className="text-[10px] text-[#7c5647]">Across all rosters</div>
          </div>
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48] flex items-center gap-1">
              <Cpu className="h-3 w-3 text-[#1f2a68]" /> Avg CP-SAT
            </div>
            <div className="mt-1 font-mono text-lg font-bold text-[#1f2a68]">{m.avg_cpsat_solve_ms ?? 0} ms</div>
            <div className="text-[10px] text-[#7c5647]">Engine latency</div>
          </div>
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">Open Support</div>
            <div className="mt-1 font-mono text-lg font-bold text-[#b45309]">
              {(m.tickets_by_status?.open || 0) + (m.tickets_by_status?.in_progress || 0)}
            </div>
            <div className="text-[10px] text-[#7c5647]">{m.tickets_by_status?.resolved || 0} resolved</div>
          </div>
        </div>
      </section>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-xs text-red-800">{error}</div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
          {notice}
        </div>
      )}

      {/* TAB 1: ALL WEDDINGS */}
      {section === 'weddings' && (
        <section className="jaipur-card rounded-2xl overflow-hidden">
          <div className="jaipur-card-header px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
            <h3 className="text-sm font-bold text-[#7a1837]">
              Platform-Wide Weddings ({filteredWeddings.length})
            </h3>
            <div className="inline-flex rounded-lg border border-[#dfbfa8] bg-white p-0.5 text-[11px]">
              {['all', 'ongoing', 'upcoming', 'completed'].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStatusFilter(st)}
                  className={`rounded-md px-2.5 py-1 font-semibold capitalize cursor-pointer ${
                    statusFilter === st ? 'bg-[#9f1d45] text-white' : 'text-[#6c4134] hover:text-[#9f1d45]'
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#fffaf4] text-[#7c5647] border-b border-[#efdccb]">
                <tr>
                  <th className="px-4 py-2.5 font-semibold">Wedding &amp; Couple</th>
                  <th className="px-3 py-2.5 font-semibold">Organisation</th>
                  <th className="px-3 py-2.5 font-semibold">Dates &amp; Venue</th>
                  <th className="px-3 py-2.5 font-semibold">Status</th>
                  <th className="px-3 py-2.5 font-semibold">CP-SAT Allocation</th>
                  <th className="px-4 py-2.5 font-semibold text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#f2e2d4] bg-white/80">
                {filteredWeddings.map((w) => (
                  <tr key={w.id} className="hover:bg-[#fff8f1]">
                    <td className="px-4 py-3">
                      <div className="font-bold text-[#3b1521]">{w.title}</div>
                      <div className="text-[11px] text-[#7c5647]">{w.couple_names}</div>
                    </td>
                    <td className="px-3 py-3 text-[#5c2635] font-medium">{w.organisation_name}</td>
                    <td className="px-3 py-3">
                      <div className="font-mono text-[11px] text-[#3b1521]">{w.start_date} → {w.end_date}</div>
                      <div className="text-[11px] text-[#7c5647]">{w.venue}</div>
                    </td>
                    <td className="px-3 py-3">
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase ${STATUS_BADGE[w.status] || ''}`}>
                        {w.status}
                      </span>
                    </td>
                    <td className="px-3 py-3 font-mono text-[11px]">
                      <strong className="text-[#047857]">{w.allocated_count}/{w.guest_count}</strong> seated · {w.table_count} tables
                    </td>
                    <td className="px-4 py-3 text-right">
                      {onOpenWeddingInStudio && (
                        <button
                          type="button"
                          onClick={() => onOpenWeddingInStudio(w.id, 'event')}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#e5a3ba] bg-[#fdf0f5] px-2.5 py-1 text-[11px] font-semibold text-[#9f1d45] hover:bg-[#9f1d45] hover:text-white transition cursor-pointer"
                        >
                          <Sparkles className="h-3 w-3" /> Open in Solver
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 2: USERS, ROLES & PERMISSIONS */}
      {section === 'users' && (
        <div className="space-y-5">
          <form onSubmit={handleCreateUser} className="jaipur-card rounded-2xl p-5 space-y-3 text-xs">
            <h3 className="text-sm font-bold text-[#7a1837] flex items-center gap-1.5">
              <UserPlus className="h-4 w-4 text-[#9f1d45]" /> Create Platform User
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-5 gap-2.5">
              <input
                type="text"
                required
                placeholder="Full Name"
                value={newUser.full_name}
                onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
              />
              <input
                type="email"
                required
                placeholder="Email"
                value={newUser.email}
                onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
              />
              <input
                type="text"
                required
                placeholder="Initial Password"
                value={newUser.password}
                onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2 font-mono"
              />
              <select
                value={newUser.role}
                onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
              >
                <option value="admin">Admin / Developer</option>
                <option value="organisation">Organisation</option>
                <option value="employee">Employee</option>
                <option value="couple">Bride / Groom</option>
                <option value="guest">Relative / Guest</option>
              </select>
              <button
                type="submit"
                className="rounded-lg bg-[#9f1d45] px-3 py-2 font-bold text-white hover:bg-[#7a1837] cursor-pointer"
              >
                + Add User
              </button>
            </div>
          </form>

          <section className="jaipur-card rounded-2xl overflow-hidden">
            <div className="jaipur-card-header px-5 py-3.5">
              <h3 className="text-sm font-bold text-[#7a1837]">User Directory &amp; Role Control ({data?.users?.length || 0})</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#fffaf4] text-[#7c5647] border-b border-[#efdccb]">
                  <tr>
                    <th className="px-4 py-2.5 font-semibold">User</th>
                    <th className="px-3 py-2.5 font-semibold">Organisation</th>
                    <th className="px-3 py-2.5 font-semibold">Role</th>
                    <th className="px-3 py-2.5 font-semibold">Status</th>
                    <th className="px-4 py-2.5 font-semibold text-right">Toggle Access</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#f2e2d4] bg-white/80">
                  {(data?.users || []).map((u) => (
                    <tr key={u.id} className="hover:bg-[#fff8f1]">
                      <td className="px-4 py-2.5">
                        <div className="font-bold text-[#3b1521]">{u.full_name}</div>
                        <div className="font-mono text-[11px] text-[#7c5647]">{u.email}</div>
                      </td>
                      <td className="px-3 py-2.5 text-[#5c2635]">{u.organisation_name || 'Platform Global'}</td>
                      <td className="px-3 py-2.5">
                        <select
                          value={u.role}
                          onChange={(e) => handleUpdateUser(u.id, { role: e.target.value })}
                          className="rounded-lg border border-[#dfbfa8] bg-white px-2 py-1 text-xs font-semibold text-[#3b1521]"
                        >
                          <option value="admin">admin</option>
                          <option value="organisation">organisation</option>
                          <option value="employee">employee</option>
                          <option value="couple">couple</option>
                          <option value="guest">guest</option>
                        </select>
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            u.active ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-800'
                          }`}
                        >
                          {u.active ? 'ACTIVE' : 'DISABLED'}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => handleUpdateUser(u.id, { active: !u.active })}
                          className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#5c2635] hover:bg-[#fdf0f5] cursor-pointer"
                        >
                          {u.active ? 'Deactivate' : 'Activate'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Role Permission Matrix */}
          <section className="jaipur-card rounded-2xl p-5">
            <h3 className="text-sm font-bold text-[#7a1837] mb-3">RBAC Permission Matrix</h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
              {Object.entries(data?.role_permissions || {}).map(([role, perms]) => (
                <div key={role} className="rounded-xl border border-[#e6cbb8] bg-white/90 p-3">
                  <div className="font-mono text-xs font-bold uppercase text-[#9f1d45] mb-2">{role}</div>
                  <ul className="space-y-1 font-mono text-[10px] text-[#5c2635]">
                    {perms.map((p) => (
                      <li key={p}>✓ {p}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* TAB 3: ORGANISATIONS */}
      {section === 'orgs' && (
        <div className="space-y-5">
          <form onSubmit={handleCreateOrg} className="jaipur-card rounded-2xl p-5 space-y-3 text-xs">
            <h3 className="text-sm font-bold text-[#7a1837] flex items-center gap-1.5">
              <Plus className="h-4 w-4 text-[#9f1d45]" /> Register New Wedding Organisation
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
              <input
                type="text"
                required
                placeholder="Organisation Name"
                value={newOrg.name}
                onChange={(e) => setNewOrg({ ...newOrg, name: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
              />
              <input
                type="text"
                required
                placeholder="City"
                value={newOrg.city}
                onChange={(e) => setNewOrg({ ...newOrg, city: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
              />
              <input
                type="email"
                required
                placeholder="Contact Email"
                value={newOrg.contact_email}
                onChange={(e) => setNewOrg({ ...newOrg, contact_email: e.target.value })}
                className="rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2"
              />
              <button
                type="submit"
                className="rounded-lg bg-[#9f1d45] px-3 py-2 font-bold text-white hover:bg-[#7a1837] cursor-pointer"
              >
                + Add Organisation
              </button>
            </div>
          </form>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(data?.organisations || []).map((org) => (
              <div key={org.id} className="jaipur-card rounded-2xl p-5 flex items-center justify-between gap-4">
                <div>
                  <span className="rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2.5 py-0.5 text-[10px] font-bold text-[#9f1d45]">
                    {org.plan}
                  </span>
                  <h4 className="mt-1.5 text-base font-bold text-[#3b1521]">{org.name}</h4>
                  <p className="text-xs text-[#7c5647]">{org.city} &middot; {org.contact_email}</p>
                </div>
                <div className="text-right font-mono text-xs">
                  <div className="font-bold text-[#7a1837]">{org.wedding_count} weddings</div>
                  <div className="text-[#0f766e]">{org.employee_count} employees</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: PLATFORM SETTINGS */}
      {section === 'settings' && (
        <form onSubmit={handleSaveSettings} className="jaipur-card rounded-2xl p-5 space-y-4 text-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#7a1837] flex items-center gap-1.5">
              <Settings className="h-4 w-4 text-[#9f1d45]" /> Platform Configuration Settings
            </h3>
            <button
              type="submit"
              className="rounded-lg bg-[#9f1d45] px-4 py-1.5 text-xs font-bold text-white hover:bg-[#7a1837] cursor-pointer"
            >
              Save Settings
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {Object.entries(settingsDraft).map(([k, v]) => (
              <div key={k} className="rounded-xl border border-[#e6cbb8] bg-white/90 p-3">
                <label className="block font-mono text-[10px] font-bold uppercase text-[#8a5a48] mb-1">
                  {k}
                </label>
                <input
                  type="text"
                  value={v}
                  onChange={(e) => setSettingsDraft((p) => ({ ...p, [k]: e.target.value }))}
                  className="w-full rounded-lg border border-[#dfbfa8] bg-[#fffaf4] px-2.5 py-1.5 text-xs text-[#3b1521]"
                />
              </div>
            ))}
          </div>
        </form>
      )}

      {/* TAB 5: ACTIVITY AUDIT LOG */}
      {section === 'activity' && (
        <section className="jaipur-card rounded-2xl overflow-hidden">
          <div className="jaipur-card-header px-5 py-3.5 flex items-center gap-2">
            <Activity className="h-4 w-4 text-[#9f1d45]" />
            <h3 className="text-sm font-bold text-[#7a1837]">Live Platform Activity Log</h3>
          </div>
          <div className="divide-y divide-[#f2e2d4] bg-white/85 max-h-[460px] overflow-y-auto">
            {(data?.activities || []).map((a) => (
              <div key={a.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div>
                  <span className="font-mono text-[10px] font-bold rounded bg-[#fdf0f5] text-[#9f1d45] px-1.5 py-0.5 mr-2">
                    {a.action}
                  </span>
                  <strong className="text-[#3b1521]">{a.actor_name}</strong>{' '}
                  <span className="text-[#7c5647]">({a.actor_role})</span>
                  {a.details && <span className="text-[#5c2635]"> — {a.details}</span>}
                </div>
                <span className="font-mono text-[10px] text-[#8a5a48]">{a.created_at}</span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
