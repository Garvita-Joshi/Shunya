import { useEffect, useState } from 'react'
import {
  Briefcase,
  Calendar,
  CheckCircle2,
  Clock,
  Crown,
  LifeBuoy,
  MapPin,
  Sparkles,
  Users,
} from 'lucide-react'
import { employeeUpdateAssignment, fetchEmployeeDashboard } from './platformApi'

export default function EmployeeDashboard({ user, onOpenWeddingInStudio, onOpenSupport }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchEmployeeDashboard()
      setData(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const handleStatusChange = async (aid, nextStatus) => {
    try {
      await employeeUpdateAssignment(aid, nextStatus)
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading && !data) {
    return (
      <div className="jaipur-card rounded-2xl p-10 text-center text-xs text-[#7c5647]">
        Loading Employee Schedule &amp; Assigned Weddings...
      </div>
    )
  }

  const s = data?.stats || {}

  return (
    <div className="space-y-6">
      {/* Employee Header & Track Record KPIs */}
      <section className="jaipur-card rounded-2xl overflow-hidden">
        <div className="jaipur-card-header px-5 py-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#0d9488] to-[#1f2a68] text-white flex items-center justify-center shadow-sm">
              <Briefcase className="h-5 w-5" />
            </div>
            <div>
              <h2 className="font-royal text-2xl font-bold text-[#7a1837] leading-tight">
                Employee Operations Workspace — {user?.full_name}
              </h2>
              <p className="text-xs text-[#7c5647]">
                {user?.organisation_name} &middot; Assigned weddings, schedules, leadership roles &amp; guest care
              </p>
            </div>
          </div>

          {onOpenSupport && (
            <button
              type="button"
              onClick={onOpenSupport}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-4 py-2 text-xs font-bold text-[#fffaf2] shadow-sm cursor-pointer"
            >
              <LifeBuoy className="h-3.5 w-3.5" />
              Guest Support Desk ({s.open_assigned_tickets ?? 0} Open)
            </button>
          )}
        </div>

        <div className="p-4 sm:p-5 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 bg-[#fffaf4]/70">
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-[#8a5a48]">Weddings Handled</div>
            <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">{s.total_weddings_handled ?? 0}</div>
          </div>
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-amber-800 flex items-center gap-1">
              <Crown className="h-3 w-3" /> As Head
            </div>
            <div className="mt-1 font-mono text-lg font-bold text-amber-900">{s.as_head_count ?? 0}</div>
          </div>
          <div className="rounded-xl border border-teal-200 bg-teal-50/70 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-teal-800 flex items-center gap-1">
              <Users className="h-3 w-3" /> Team Member
            </div>
            <div className="mt-1 font-mono text-lg font-bold text-teal-900">{s.as_member_count ?? 0}</div>
          </div>
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-emerald-800">Active / Upcoming</div>
            <div className="mt-1 font-mono text-lg font-bold text-emerald-900">{s.active_weddings ?? 0}</div>
          </div>
          <div className="rounded-xl border border-[#e6cbb8] bg-white/90 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-[#8a5a48]">Completed</div>
            <div className="mt-1 font-mono text-lg font-bold text-[#5c2635]">{s.completed_weddings ?? 0}</div>
          </div>
          <div className="rounded-xl border border-rose-200 bg-rose-50/70 px-3.5 py-2.5">
            <div className="text-[10px] font-bold uppercase text-rose-800">Open Guest Tickets</div>
            <div className="mt-1 font-mono text-lg font-bold text-rose-900">{s.open_assigned_tickets ?? 0}</div>
          </div>
        </div>
      </section>

      {error && <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-xs text-red-800">{error}</div>}

      {/* Assigned Weddings */}
      <section className="space-y-3">
        <h3 className="font-royal text-xl font-bold text-[#7a1837] px-1">My Assigned Weddings</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {(data?.weddings || []).map((w) => (
            <div key={w.id} className="jaipur-card rounded-2xl p-5 flex flex-col justify-between gap-3">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                      w.my_role === 'head'
                        ? 'bg-[#d97706] text-white'
                        : 'bg-[#0d9488]/15 text-[#0f766e] border border-[#0d9488]/30'
                    }`}
                  >
                    {w.my_role === 'head' && <Crown className="h-3 w-3" />}
                    {w.my_role === 'head' ? 'Employee Head' : 'Team Member'}
                  </span>
                  <span className="font-mono text-[10px] uppercase font-bold text-[#7c5647]">{w.status}</span>
                </div>
                <h4 className="font-royal text-lg font-bold text-[#3b1521]">{w.title}</h4>
                <p className="text-xs text-[#6e525b]">{w.couple_names}</p>
                <div className="text-[11px] text-[#7c5647] space-y-0.5 pt-1">
                  <div className="flex items-center gap-1"><Calendar className="h-3 w-3" /> {w.start_date} → {w.end_date}</div>
                  <div className="flex items-center gap-1"><MapPin className="h-3 w-3" /> {w.venue}</div>
                  <div className="font-mono text-[11px] text-[#047857] font-semibold">
                    {w.allocated_count}/{w.guest_count} guests seated ({w.table_count} tables)
                  </div>
                </div>
              </div>

              {onOpenWeddingInStudio && (
                <div className="flex gap-2 pt-2 border-t border-[#efdccb]">
                  <button
                    type="button"
                    onClick={() => onOpenWeddingInStudio(w.id, 'event')}
                    className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg border border-[#e5a3ba] bg-[#fdf0f5] px-2.5 py-1.5 text-[11px] font-semibold text-[#9f1d45] hover:bg-[#9f1d45] hover:text-white transition cursor-pointer"
                  >
                    <Sparkles className="h-3 w-3" /> Seating Studio
                  </button>
                  <button
                    type="button"
                    onClick={() => onOpenWeddingInStudio(w.id, 'live')}
                    className="flex-1 rounded-lg bg-[#d97706] px-2.5 py-1.5 text-[11px] font-bold text-white hover:bg-[#b45309] transition cursor-pointer"
                  >
                    Live Reallocation
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* Work Schedule & Responsibilities */}
      <section className="jaipur-card rounded-2xl overflow-hidden">
        <div className="jaipur-card-header px-5 py-3.5">
          <h3 className="text-sm font-bold text-[#7a1837]">
            Responsibilities &amp; Work Schedule ({data?.schedule?.length || 0})
          </h3>
        </div>
        <div className="divide-y divide-[#efdccb] bg-white/85">
          {(data?.schedule || []).map((item) => (
            <div key={item.id} className="p-4 sm:px-5 flex flex-wrap items-center justify-between gap-4 hover:bg-[#fff8f1]">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                      item.assignment_role === 'head' ? 'bg-[#d97706] text-white' : 'bg-[#0d9488]/15 text-[#0f766e]'
                    }`}
                  >
                    {item.assignment_role === 'head' && <Crown className="h-2.5 w-2.5" />}
                    {item.assignment_role}
                  </span>
                  <strong className="text-xs text-[#3b1521]">{item.wedding_title}</strong>
                  {item.function_name && (
                    <span className="rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2 py-0.5 text-[10px] font-semibold text-[#9f1d45]">
                      {item.function_name}
                    </span>
                  )}
                </div>
                <div className="text-xs font-medium text-[#5c2635]">{item.responsibility}</div>
                <div className="text-[11px] text-[#7c5647] flex flex-wrap gap-3">
                  <span className="inline-flex items-center gap-1 font-mono">
                    <Clock className="h-3 w-3" /> {item.event_date || item.start_date} {item.start_time ? `${item.start_time}–${item.end_time}` : ''}
                  </span>
                  <span>{item.function_venue || item.wedding_venue}</span>
                  {item.schedule_notes && <span className="italic">· {item.schedule_notes}</span>}
                </div>
              </div>

              <div className="flex items-center gap-1.5">
                {['assigned', 'in_progress', 'completed'].map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => handleStatusChange(item.id, st)}
                    className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[10px] font-bold uppercase cursor-pointer transition ${
                      item.status === st
                        ? 'bg-[#0d9488] text-white border-[#0d9488]'
                        : 'bg-white text-[#5c2635] border-[#dfbfa8] hover:bg-[#fff8f1]'
                    }`}
                  >
                    {st === 'completed' && <CheckCircle2 className="h-3 w-3" />}
                    {st.replace('_', ' ')}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
