import { useEffect, useState } from 'react'
import {
  Accessibility,
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Flame,
  Heart,
  LifeBuoy,
  MapPin,
  Phone,
  Sparkles,
  Users,
} from 'lucide-react'
import { fetchGuestDashboard, guestUpdateRsvp } from './platformApi'

export default function GuestDashboard({ user, onOpenSupport, onInvitationsLoaded }) {
  const [invitations, setInvitations] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [updatingRsvp, setUpdatingRsvp] = useState(false)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchGuestDashboard()
      const list = res.invitations || []
      setInvitations(list)
      if (onInvitationsLoaded) {
        onInvitationsLoaded(list.map((inv) => ({ id: inv.wedding_id, title: inv.title })))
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

  const handleRsvp = async (weddingId, rsvpStatus) => {
    setUpdatingRsvp(true)
    try {
      await guestUpdateRsvp(weddingId, rsvpStatus)
      setInvitations((prev) =>
        prev.map((inv) => (inv.wedding_id === weddingId ? { ...inv, rsvp_status: rsvpStatus } : inv))
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setUpdatingRsvp(false)
    }
  }

  if (loading) {
    return (
      <div className="jaipur-card rounded-2xl p-10 text-center text-xs text-[#7c5647]">
        Opening Your Personal Wedding Invitation...
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {error && <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-xs text-red-800">{error}</div>}

      {invitations.length === 0 ? (
        <div className="jaipur-card rounded-2xl p-10 text-center text-xs text-[#7c5647]">
          No wedding invitations are linked to <strong>{user?.email}</strong> yet.
        </div>
      ) : (
        invitations.map((inv) => (
          <div key={inv.wedding_id} className="space-y-5">
            {/* Royal Personal Invitation Hero Card */}
            <section className="jaipur-card rounded-2xl overflow-hidden">
              <div className="relative p-6 bg-gradient-to-r from-[#5a122b] via-[#8c1d40] to-[#b45309] text-[#fffaf2]">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="space-y-1.5">
                    <div className="inline-flex items-center gap-1.5 rounded-full bg-white/15 border border-white/30 px-3 py-0.5 text-[10px] font-bold uppercase tracking-wider">
                      <Sparkles className="h-3 w-3 text-[#fde68a]" /> Personal Wedding Invitation · {inv.invitation_code}
                    </div>
                    <h2 className="font-royal text-3xl font-bold leading-tight">{inv.title}</h2>
                    <p className="text-sm text-[#fce4ec] font-medium">
                      Warmly inviting <strong>{inv.guest?.name || user?.full_name}</strong> to celebrate{' '}
                      <strong>{inv.couple_names}</strong>
                    </p>
                    <div className="pt-1 flex flex-wrap gap-4 text-xs text-[#fde6c8]">
                      <span className="inline-flex items-center gap-1.5">
                        <Calendar className="h-3.5 w-3.5" /> {inv.start_date} → {inv.end_date}
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5" /> {inv.venue}
                      </span>
                    </div>
                  </div>

                  {/* RSVP Controls */}
                  <div className="rounded-xl bg-black/25 backdrop-blur-sm border border-white/25 p-3 text-xs space-y-2">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#fde6c8]">
                      Your RSVP Status
                    </div>
                    <div className="flex gap-1.5">
                      {['confirmed', 'pending', 'declined'].map((st) => (
                        <button
                          key={st}
                          type="button"
                          disabled={updatingRsvp}
                          onClick={() => handleRsvp(inv.wedding_id, st)}
                          className={`rounded-lg px-2.5 py-1 text-[11px] font-bold capitalize cursor-pointer transition ${
                            inv.rsvp_status === st
                              ? 'bg-[#fde68a] text-[#4b1024]'
                              : 'bg-white/15 text-white hover:bg-white/25'
                          }`}
                        >
                          {st}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* Function Schedule */}
              {inv.functions?.length > 0 && (
                <div className="p-4 sm:p-5 bg-[#fffaf4]/80 border-b border-[#efdccb] grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {inv.functions.map((fn) => (
                    <div key={fn.id} className="rounded-xl border border-[#e6cbb8] bg-white px-3.5 py-2.5 text-xs">
                      <div className="font-bold text-[#7a1837]">{fn.name}</div>
                      <div className="font-mono text-[11px] text-[#8a5a48] mt-0.5">
                        {fn.event_date} · {fn.start_time}–{fn.end_time}
                      </div>
                      <div className="text-[11px] text-[#6e525b] mt-0.5">{fn.venue}</div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Assigned Table, Seat & Family Together Check */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              {/* Left: Your Assigned Table & Seat */}
              <section className="lg:col-span-5 jaipur-card rounded-2xl overflow-hidden">
                <div className="jaipur-card-header px-5 py-3.5 flex items-center justify-between">
                  <h3 className="text-sm font-bold text-[#7a1837]">Your Assigned Table &amp; Seat</h3>
                  <span className="font-mono text-[11px] text-[#8a5a48]">Guest #{inv.guest?.id}</span>
                </div>
                <div className="p-5 space-y-4">
                  {inv.assigned_table ? (
                    <>
                      <div className="grid grid-cols-2 gap-3 text-center">
                        <div className="rounded-xl border-2 border-[#e5a3ba] bg-[#fdf0f5] p-4">
                          <div className="text-[10px] font-bold uppercase tracking-wider text-[#9f1d45]">Table</div>
                          <div className="mt-1 font-royal text-3xl font-bold text-[#7a1837]">
                            Table {inv.assigned_table.id}
                          </div>
                        </div>
                        <div className="rounded-xl border-2 border-[#f0c5a8] bg-[#fff8ed] p-4">
                          <div className="text-[10px] font-bold uppercase tracking-wider text-[#b45309]">Seat No.</div>
                          <div className="mt-1 font-royal text-3xl font-bold text-[#9a3412]">
                            Seat {inv.seat_number || 1}
                          </div>
                        </div>
                      </div>

                      <div className="flex flex-wrap gap-2 text-[11px]">
                        {inv.assigned_table.near_heater && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 border border-amber-200 px-2.5 py-1 font-semibold text-amber-900">
                            <Flame className="h-3 w-3" /> Warm (Near Heater)
                          </span>
                        )}
                        {inv.assigned_table.draught_free !== false && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 border border-emerald-200 px-2.5 py-1 font-semibold text-emerald-900">
                            <CheckCircle2 className="h-3 w-3" /> Draught-Free Zone
                          </span>
                        )}
                        {inv.assigned_table.accessible && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-indigo-100 border border-indigo-200 px-2.5 py-1 font-semibold text-indigo-900">
                            <Accessibility className="h-3 w-3" /> Wheelchair Accessible
                          </span>
                        )}
                      </div>

                      {/* Table Companions */}
                      <div className="pt-2 border-t border-[#efdccb]">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48] mb-2">
                          Table {inv.assigned_table.id} Companions ({inv.table_companions?.length || 0})
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {(inv.table_companions || []).map((c) => (
                            <span
                              key={c.id}
                              className={`rounded-lg border px-2 py-1 text-[11px] font-medium ${
                                c.id === inv.guest?.id
                                  ? 'bg-[#9f1d45] text-white border-[#9f1d45]'
                                  : 'bg-white text-[#3b1521] border-[#e6cbb8]'
                              }`}
                            >
                              {c.name} {c.id === inv.guest?.id ? '(You)' : ''}
                            </span>
                          ))}
                        </div>
                      </div>
                    </>
                  ) : (
                    <div className="text-xs text-[#7c5647] py-4 text-center">
                      Your table assignment is being finalised by the wedding planners.
                    </div>
                  )}
                </div>
              </section>

              {/* Right: Family Grouping Check + Support Contact */}
              <section className="lg:col-span-7 space-y-5">
                <div className="jaipur-card rounded-2xl overflow-hidden">
                  <div className="jaipur-card-header px-5 py-3.5 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Users className="h-4 w-4 text-[#9f1d45]" />
                      <h3 className="text-sm font-bold text-[#7a1837]">
                        Family Seating Status {inv.family_id ? `(Family ${inv.family_id})` : ''}
                      </h3>
                    </div>
                    {inv.family_id && (
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                          inv.all_family_together
                            ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                            : 'bg-amber-100 text-amber-900 border border-amber-200'
                        }`}
                      >
                        {inv.all_family_together ? (
                          <>
                            <CheckCircle2 className="h-3 w-3" /> All Seated Together
                          </>
                        ) : (
                          <>
                            <AlertTriangle className="h-3 w-3" /> Split Across Tables
                          </>
                        )}
                      </span>
                    )}
                  </div>

                  <div className="p-5">
                    {!inv.family_id ? (
                      <p className="text-xs text-[#7c5647]">
                        You are registered as an individual guest. Need to sit with family or friends? Raise a quick request below!
                      </p>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                        {(inv.family_members || []).map((fm) => (
                          <div
                            key={fm.id}
                            className={`rounded-xl border px-3.5 py-2.5 flex items-center justify-between text-xs ${
                              fm.same_table
                                ? 'border-emerald-200 bg-emerald-50/50'
                                : 'border-amber-200 bg-amber-50/60'
                            }`}
                          >
                            <div>
                              <div className="font-bold text-[#3b1521]">
                                {fm.name} {fm.is_me && <span className="text-[#9f1d45]">(You)</span>}
                              </div>
                              <div className="text-[10px] text-[#7c5647]">
                                {fm.wheelchair ? 'Wheelchair · ' : ''}
                                {fm.elderly ? 'Elderly' : 'Family Member'}
                              </div>
                            </div>
                            <span className="font-mono text-xs font-bold text-[#047857]">
                              {fm.table_id ? `Table ${fm.table_id}` : 'Pending'}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                {/* Assigned Support Coordinator & Raise Concern CTA */}
                <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
                  <div className="space-y-1">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#0f766e] flex items-center gap-1">
                      <Heart className="h-3 w-3 text-[#9f1d45]" /> Dedicated Guest Hospitality Coordinator
                    </div>
                    {inv.support_contact ? (
                      <>
                        <div className="text-sm font-bold text-[#3b1521]">
                          {inv.support_contact.full_name}
                        </div>
                        <div className="text-xs text-[#7c5647]">
                          {inv.support_contact.responsibility}
                        </div>
                        <div className="text-[11px] font-mono text-[#5c2635] flex items-center gap-2 pt-0.5">
                          <Phone className="h-3 w-3 text-[#9f1d45]" />
                          {inv.support_contact.phone || inv.support_contact.email}
                        </div>
                      </>
                    ) : (
                      <div className="text-xs text-[#7c5647]">
                        Wedding hospitality desk is available to assist with any seating preference.
                      </div>
                    )}
                  </div>

                  {onOpenSupport && (
                    <button
                      type="button"
                      onClick={() => onOpenSupport(inv.wedding_id)}
                      className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-4 py-2.5 text-xs font-bold text-[#fffaf2] shadow-md hover:brightness-105 transition cursor-pointer"
                    >
                      <LifeBuoy className="h-4 w-4" />
                      Raise Seating Concern / Track Support
                    </button>
                  )}
                </div>
              </section>
            </div>
          </div>
        ))
      )}
    </div>
  )
}
