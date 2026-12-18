import { useCallback, useEffect, useState } from 'react'
import {
  Calendar,
  CheckCircle2,
  LifeBuoy,
  MapPin,
  Megaphone,
  RefreshCw,
  Sparkles,
  Users,
} from 'lucide-react'
import {
  fetchGuestDashboardV1,
  fetchGuestExperienceV1,
  updateGuestRsvpV1,
} from '../auth/authV1Api'
import {
  fetchGuestFunctionRsvpsV1,
  updateGuestFunctionRsvpV1,
} from '../auth/operationsV1Api'
import {
  EmptyState,
  FeedbackBanners,
  LoadingCard,
  StatusPill,
  SubTabBar,
} from './DashboardUI'

export default function GuestDashboardD({ user }) {
  const [tab, setTab] = useState('invitation')
  const [memberships, setMemberships] = useState([])
  const [selectedWeddingId, setSelectedWeddingId] = useState(null)
  const [experience, setExperience] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [functionRsvps, setFunctionRsvps] = useState([])
  const [rsvpNotes, setRsvpNotes] = useState({})

  const loadList = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchGuestDashboardV1()
      const list = res.weddings || []
      setMemberships(list)
      setSelectedWeddingId((prev) => prev || list[0]?.wedding?.id || null)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  const loadWedding = useCallback(async (wid) => {
    if (!wid) return
    try {
      const [exp, fnData] = await Promise.all([
        fetchGuestExperienceV1(wid),
        fetchGuestFunctionRsvpsV1(wid).catch(() => ({ functions: [] })),
      ])
      setExperience(exp)
      setFunctionRsvps(fnData.function_rsvps || fnData.functions || [])
    } catch (err) {
      setError(err.message)
    }
  }, [])

  useEffect(() => {
    loadList()
  }, [loadList])

  useEffect(() => {
    if (selectedWeddingId) loadWedding(selectedWeddingId)
  }, [selectedWeddingId, loadWedding])

  const handleRsvp = async (nextStatus) => {
    if (!selectedWeddingId) return
    setError(null)
    try {
      await updateGuestRsvpV1(selectedWeddingId, nextStatus)
      setMessage(`Your RSVP is now marked as ${nextStatus}.`)
      await Promise.all([loadList(), loadWedding(selectedWeddingId)])
    } catch (err) {
      setError(err.message)
    }
  }

  const handleFunctionRsvp = async (functionId, nextStatus) => {
    if (!selectedWeddingId) return
    setError(null)
    const note = rsvpNotes[functionId] || {}
    try {
      await updateGuestFunctionRsvpV1(functionId, {
        rsvp_status: nextStatus,
        accompanying_count: Number(note.accompanying_count || 0),
        dietary_note: note.dietary_note || '',
      })
      setMessage(`Ceremony RSVP updated to ${nextStatus}.`)
      await loadWedding(selectedWeddingId)
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading && !memberships.length) return <LoadingCard text="Loading your wedding invitations..." />

  const w = experience?.wedding
  const seating = experience?.seating

  const tabs = [
    { id: 'invitation', label: 'Invitation & Seating', icon: Sparkles },
    { id: 'schedule', label: 'Ceremonies & Venues', icon: Calendar },
    { id: 'announcements', label: 'Announcements', icon: Megaphone, badge: (experience?.announcements || []).length },
  ]

  return (
    <div className="space-y-5">
      {/* Header + Multi-Wedding Switcher */}
      <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-[#9f1d45] to-[#db2777] text-white flex items-center justify-center shadow-xs">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
              Namaste, {user?.full_name}
            </h2>
            <p className="text-xs text-[#7c5647]">
              You have verified invitations to <strong>{memberships.length}</strong> wedding(s)
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {memberships.length > 1 && (
            <select
              value={selectedWeddingId || ''}
              onChange={(e) => setSelectedWeddingId(Number(e.target.value))}
              className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-semibold text-[#5a2b20]"
            >
              {memberships.map((m) => (
                <option key={m.wedding.id} value={m.wedding.id}>
                  Wedding: {m.wedding.title}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={() => {
              loadList()
              if (selectedWeddingId) loadWedding(selectedWeddingId)
            }}
            className="inline-flex items-center gap-1 rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-semibold text-[#7a1837] cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
      </div>

      <FeedbackBanners
        error={error}
        message={message}
        onClearError={() => setError(null)}
        onClearMessage={() => setMessage(null)}
      />

      {memberships.length === 0 ? (
        <EmptyState
          title="No verified wedding invitations yet"
          description="Use an individual wedding access code to link your account to a wedding."
        />
      ) : (
        <>
          <SubTabBar tabs={tabs} active={tab} onChange={setTab} />

          {(experience?.announcements || []).length > 0 && tab !== 'announcements' && (
            <div className="jaipur-card rounded-2xl px-4 py-3 border border-[#e5a3ba] bg-[#fdf4f8] flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 min-w-0">
                <Megaphone className="h-4 w-4 text-[#9f1d45] shrink-0" />
                <span className="font-bold text-[#7a1837] shrink-0">Latest Announcement:</span>
                <span className="font-semibold text-[#3b1521] truncate">{experience.announcements[0].title}</span>
                <span className="hidden sm:inline text-[#6e525b] truncate">— {experience.announcements[0].body}</span>
              </div>
              <button
                type="button"
                onClick={() => setTab('announcements')}
                className="text-[11px] font-bold text-[#9f1d45] hover:underline shrink-0 cursor-pointer"
              >
                View all ({experience.announcements.length})
              </button>
            </div>
          )}

          {/* TAB 1: INVITATION, RSVP & PRIVACY-SAFE FAMILY SEATING */}
          {tab === 'invitation' && w && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              <section className="lg:col-span-6 jaipur-card rounded-2xl p-6 space-y-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-[11px] font-bold uppercase tracking-wider text-[#9f1d45]">
                      Personal Wedding Invitation
                    </p>
                    <h3 className="font-royal text-2xl font-bold text-[#7a1837] mt-0.5">{w.title}</h3>
                    <p className="text-sm font-semibold text-[#5a2b20]">{w.couple_names}</p>
                  </div>
                  <StatusPill value={experience?.rsvp_status} />
                </div>

                <div className="rounded-xl bg-[#fffaf4] border border-[#e6cab6] p-4 text-xs space-y-1.5 text-[#5a2b20]">
                  <p className="flex items-center gap-1.5">
                    <Calendar className="h-3.5 w-3.5 text-[#9f1d45]" />
                    <strong>Dates:</strong> {w.start_date} to {w.end_date}
                  </p>
                  <p className="flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5 text-[#9f1d45]" />
                    <strong>Venue:</strong> {w.venue}, {w.city}
                  </p>
                </div>

                <div className="space-y-1.5">
                  <p className="text-[11px] font-bold uppercase text-[#7c5647]">Update Your RSVP</p>
                  <div className="flex gap-2">
                    {['confirmed', 'pending', 'declined'].map((st) => (
                      <button
                        key={st}
                        type="button"
                        onClick={() => handleRsvp(st)}
                        className={`flex-1 rounded-xl py-2 text-xs font-bold capitalize transition cursor-pointer ${
                          experience?.rsvp_status === st
                            ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-white'
                            : 'border border-[#dfbda7] bg-white text-[#5a2b20] hover:bg-[#fdf0f5]'
                        }`}
                      >
                        {st}
                      </button>
                    ))}
                  </div>
                </div>
              </section>

              <section className="lg:col-span-6 jaipur-card rounded-2xl p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <h3 className="font-royal text-xl font-bold text-[#7a1837] flex items-center gap-2">
                    <Users className="h-5 w-5 text-[#9f1d45]" /> My Assigned Table &amp; Family Seating
                  </h3>
                </div>

                <div className="rounded-xl border-2 border-[#e5a3ba] bg-[#fdf0f5]/70 p-4 flex items-center justify-between">
                  <div>
                    <p className="text-[11px] font-bold uppercase text-[#9f1d45]">Assigned Table</p>
                    <p className="font-royal text-2xl font-bold text-[#7a1837]">
                      {seating?.assigned_table_name || 'Pending finalisation'}
                    </p>
                  </div>
                  {seating?.all_family_together && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 border border-emerald-300 px-3 py-1 text-[11px] font-bold text-emerald-900">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Family Seated Together
                    </span>
                  )}
                </div>

                <div className="space-y-2">
                  <p className="text-[11px] font-bold uppercase text-[#7c5647]">
                    Family Seating ({seating?.family_id || 'Individual'})
                  </p>
                  {(seating?.family_members || []).length === 0 ? (
                    <p className="text-xs text-[#7c5647]">
                      Your family seating details will appear here once linked and allocated.
                    </p>
                  ) : (
                    (seating.family_members || []).map((fm, idx) => (
                      <div key={idx} className="rounded-xl border border-[#e6cab6] bg-white px-3.5 py-2 text-xs flex items-center justify-between">
                        <span className="font-semibold text-[#3b1521]">
                          {fm.full_name} {fm.is_self && <span className="text-[#9f1d45]">(You)</span>}
                        </span>
                        <span className="font-bold text-[#7a1837]">
                          {fm.assigned_table_name || 'Pending'}
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </section>
            </div>
          )}

          {/* TAB 2: CEREMONIES & VENUES + PER-FUNCTION RSVP */}
          {tab === 'schedule' && (
            <section className="jaipur-card rounded-2xl p-5 space-y-3">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">
                Wedding Functions &amp; Timings · {w?.title}
              </h3>
              {(experience?.functions || []).length === 0 ? (
                <EmptyState title="Schedule coming soon" />
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {(experience?.functions || []).map((fn) => {
                    const inv = functionRsvps.find((f) => f.function_id === fn.id)
                    const draft = rsvpNotes[fn.id] || {}
                    return (
                      <div key={fn.id} className="rounded-xl border border-[#e6cab6] bg-white p-4 text-xs space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-sm text-[#3b1521]">{fn.name}</span>
                          <StatusPill value={inv?.rsvp_status || fn.status} />
                        </div>
                        <p className="text-[#7c5647]">{fn.event_date} · {fn.start_time} – {fn.end_time}</p>
                        <p className="text-[#5a2b20] font-medium">{fn.venue}</p>
                        {fn.notes && <p className="text-[11px] text-[#7c5647]">{fn.notes}</p>}
                        {inv && (
                          <div className="pt-2 border-t border-[#f0dfd4] space-y-2">
                            <div className="flex items-center gap-2">
                              <input
                                type="number"
                                min={0}
                                max={10}
                                value={draft.accompanying_count ?? inv.accompanying_count ?? 0}
                                onChange={(e) =>
                                  setRsvpNotes((prev) => ({
                                    ...prev,
                                    [fn.id]: { ...(prev[fn.id] || {}), accompanying_count: e.target.value },
                                  }))
                                }
                                className="w-16 rounded-lg border border-[#dfbda7] px-2 py-1 text-xs"
                                title="Accompanying guests"
                              />
                              <input
                                type="text"
                                placeholder="Dietary preference (optional)"
                                value={draft.dietary_note ?? inv.dietary_note ?? ''}
                                onChange={(e) =>
                                  setRsvpNotes((prev) => ({
                                    ...prev,
                                    [fn.id]: { ...(prev[fn.id] || {}), dietary_note: e.target.value },
                                  }))
                                }
                                className="flex-1 rounded-lg border border-[#dfbda7] px-2 py-1 text-xs"
                              />
                            </div>
                            <div className="flex gap-1.5">
                              {['accepted', 'maybe', 'declined'].map((st) => (
                                <button
                                  key={st}
                                  type="button"
                                  onClick={() => handleFunctionRsvp(fn.id, st)}
                                  className={`flex-1 rounded-lg py-1 font-bold capitalize cursor-pointer ${
                                    inv.rsvp_status === st
                                      ? 'bg-[#9f1d45] text-white'
                                      : 'border border-[#dfbda7] bg-[#fffaf4] text-[#5a2b20] hover:bg-[#fdf0f5]'
                                  }`}
                                >
                                  {st}
                                </button>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </section>
          )}

          {/* TAB 3: ANNOUNCEMENTS */}
          {tab === 'announcements' && (
            <section className="jaipur-card rounded-2xl p-5 space-y-2.5">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">Wedding Announcements</h3>
              {(experience?.announcements || []).length === 0 ? (
                <EmptyState title="No announcements yet" />
              ) : (
                (experience?.announcements || []).map((a) => (
                  <div key={a.id} className="rounded-xl border border-[#e6cab6] bg-white p-4 text-xs space-y-1">
                    <p className="font-bold text-sm text-[#3b1521]">{a.title}</p>
                    <p className="text-[#5a2b20]">{a.body}</p>
                    <p className="text-[10px] text-[#7c5647]">Posted by {a.author_name}</p>
                  </div>
                ))
              )}
            </section>
          )}
        </>
      )}
    </div>
  )
}
