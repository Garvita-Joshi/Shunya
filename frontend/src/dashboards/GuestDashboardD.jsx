import { useCallback, useEffect, useState } from 'react'
import {
  Accessibility,
  Activity,
  Calendar,
  CheckCircle2,
  Flame,
  LayoutGrid,
  MapPin,
  Megaphone,
  Radio,
  Send,
  Sparkles,
  Users,
} from 'lucide-react'
import { connectSeatingWebSocket } from '../api'
import {
  fetchGuestDashboardV1,
  fetchGuestExperienceV1,
  submitGuestSeatingPreferenceV1,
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

function TableFloorPlanGrid({ tables, myTableId, modeLabel }) {
  if (!tables || tables.length === 0) {
    return (
      <EmptyState
        title="Seating layout not published yet"
        description="Once the wedding organiser publishes the table layout, all tables and your family seating will appear here."
      />
    )
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
      {tables.map((t) => {
        const pct = t.capacity > 0 ? Math.min(100, Math.round((t.occupied_count / t.capacity) * 100)) : 0
        const isMine = t.contains_self || (myTableId != null && String(t.id) === String(myTableId))
        return (
          <div
            key={t.id}
            className={`rounded-2xl border p-4 space-y-3 transition ${
              isMine
                ? 'border-2 border-[#9f1d45] bg-gradient-to-br from-[#fdf0f5] to-[#fff9f2] shadow-md'
                : t.contains_family
                  ? 'border-[#d97706] bg-[#fffaf2]'
                  : 'border-[#e6cab6] bg-white'
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-royal text-base font-bold text-[#7a1837]">{t.name}</span>
                  {isMine && (
                    <span className="rounded-full bg-[#9f1d45] px-2 py-0.5 text-[10px] font-bold text-white">
                      Your Table
                    </span>
                  )}
                  {!isMine && t.contains_family && (
                    <span className="rounded-full bg-amber-100 border border-amber-300 px-2 py-0.5 text-[10px] font-bold text-amber-900">
                      Family Table
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-[#7c5647] mt-0.5">
                  {t.zone} · Stage Dist {t.distance_from_stage}
                </p>
              </div>
              <span className="font-mono text-xs font-bold text-[#5a2b20]">
                {t.occupied_count}/{t.capacity}
              </span>
            </div>

            <div className="h-2 w-full rounded-full bg-[#f4dfd1] overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-500 ${
                  isMine ? 'bg-gradient-to-r from-[#9f1d45] to-[#d97706]' : 'bg-[#c96228]'
                }`}
                style={{ width: `${pct}%` }}
              />
            </div>

            <div className="flex flex-wrap gap-1.5 text-[10px]">
              {t.accessible && (
                <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 border border-teal-200 px-2 py-0.5 font-semibold text-teal-800">
                  <Accessibility className="h-3 w-3" /> Wheelchair Accessible
                </span>
              )}
              {t.near_heater && (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 border border-amber-200 px-2 py-0.5 font-semibold text-amber-800">
                  <Flame className="h-3 w-3" /> Warm / Near Heater
                </span>
              )}
              {!t.available && (
                <span className="rounded-full bg-slate-100 border border-slate-300 px-2 py-0.5 font-semibold text-slate-600">
                  Table Unavailable
                </span>
              )}
            </div>

            <div className="pt-1 border-t border-[#f0dfd4] space-y-1.5 text-xs">
              {(t.family_occupants || []).length > 0 && (
                <div className="space-y-1">
                  <p className="text-[10px] font-bold uppercase tracking-wider text-[#9f1d45]">
                    Your Family at This Table
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {t.family_occupants.map((fo, i) => (
                      <span
                        key={i}
                        className={`rounded-lg px-2 py-0.5 text-[11px] font-semibold border ${
                          fo.is_self
                            ? 'bg-[#9f1d45] text-white border-[#9f1d45]'
                            : 'bg-[#fdf0f5] text-[#7a1837] border-[#e5a3ba]'
                        }`}
                      >
                        {fo.full_name} {fo.is_self ? '(You)' : ''}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              <div className="flex items-center justify-between text-[11px] text-[#7c5647]">
                <span>
                  {t.other_guest_count > 0
                    ? `+ ${t.other_guest_count} fellow wedding guest${t.other_guest_count > 1 ? 's' : ''}`
                    : t.occupied_count === 0
                      ? 'Open seats available'
                      : 'Family-only table'}
                </span>
                <span className="text-[10px] font-mono text-[#9f1d45]/80">{modeLabel}</span>
              </div>
            </div>
          </div>
        )
      })}
    </div>
  )
}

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

  // Pre-Event Seating Preference Form state
  const [prefForm, setPrefForm] = useState({
    guest_name: user?.full_name || '',
    family_grouping_note: '',
    elderly_comfort: false,
    wheelchair_accessible: false,
    conflict_note: '',
  })
  const [submittingPref, setSubmittingPref] = useState(false)

  // Real-time WebSocket live updates
  const [wsStatus, setWsStatus] = useState('disconnected')
  const [liveFeed, setLiveFeed] = useState([])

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

  // Real-time WebSocket connection for instant Live Seating Arrangement updates
  useEffect(() => {
    if (!selectedWeddingId) return undefined
    return connectSeatingWebSocket(`wedding:${selectedWeddingId}`, {
      onStatusChange: setWsStatus,
      onMessage: (evt) => {
        if (evt.type === 'seating.updated' || evt.type === 'preference.submitted') {
          setLiveFeed((prev) => [
            {
              at: evt.timestamp || new Date().toISOString(),
              version: evt.version,
              message: evt.message || 'Seating arrangement updated live.',
            },
            ...prev.slice(0, 9),
          ])
          loadWedding(selectedWeddingId)
        }
      },
    })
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

  const handleSubmitSeatingPref = async (e) => {
    e.preventDefault()
    if (!selectedWeddingId) return
    setSubmittingPref(true)
    setError(null)
    try {
      await submitGuestSeatingPreferenceV1(selectedWeddingId, {
        ...prefForm,
        guest_name: prefForm.guest_name.trim() || user?.full_name || 'Relative',
      })
      setMessage('Pre-event seating preference submitted to the wedding planner.')
      setPrefForm((prev) => ({
        ...prev,
        family_grouping_note: '',
        conflict_note: '',
      }))
      await loadWedding(selectedWeddingId)
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmittingPref(false)
    }
  }

  if (loading && !memberships.length) return <LoadingCard text="Loading your wedding invitations..." />

  const w = experience?.wedding
  const seating = experience?.seating
  const tables = seating?.tables || []

  const tabs = [
    { id: 'invitation', label: 'Invitation & RSVP', icon: Sparkles },
    { id: 'pre_seating', label: 'Pre-Event Seat Allocation', icon: LayoutGrid, badge: tables.length || undefined },
    { id: 'live_seating', label: 'Live Seating Arrangement', icon: Radio },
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
              {seating?.version ? (
                <>
                  {' '}· Seating Plan <span className="font-mono font-bold text-[#9f1d45]">v{seating.version}</span>
                </>
              ) : null}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-semibold ${
              wsStatus === 'connected'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-[#fffaf4] border-[#dfbda7] text-[#7c5647]'
            }`}
          >
            <Activity className="h-3 w-3" />
            {wsStatus === 'connected' ? 'Live Sync Active' : 'Sync Standby'}
          </span>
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
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-royal text-xl font-bold text-[#7a1837] flex items-center gap-2">
                    <Users className="h-5 w-5 text-[#9f1d45]" /> My Assigned Table &amp; Family Seating
                  </h3>
                  <button
                    type="button"
                    onClick={() => setTab('live_seating')}
                    className="rounded-lg border border-[#e5a3ba] bg-[#fdf0f5] px-2.5 py-1 text-[11px] font-bold text-[#9f1d45] hover:bg-[#9f1d45] hover:text-white transition cursor-pointer"
                  >
                    Open Floor Plan
                  </button>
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

          {/* TAB 2: PRE-EVENT SEAT ALLOCATION & RELATIVE PREFERENCES */}
          {tab === 'pre_seating' && w && (
            <div className="space-y-5">
              <section className="jaipur-card rounded-2xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="font-royal text-xl font-bold text-[#7a1837]">
                      Pre-Event Venue Seating Layout · {w.title}
                    </h3>
                    <p className="text-xs text-[#7c5647]">
                      Inspect planned tables, heaters, wheelchair accessibility, and where your family group is seated before the celebration begins.
                    </p>
                  </div>
                  <div className="rounded-xl border border-[#e5a3ba] bg-[#fdf0f5] px-3 py-1.5 text-xs font-bold text-[#7a1837]">
                    Your Seat: {seating?.assigned_table_name || 'Pending Allocation'}
                  </div>
                </div>

                <TableFloorPlanGrid
                  tables={tables}
                  myTableId={seating?.assigned_table_id}
                  modeLabel={`Plan v${seating?.version || 1}`}
                />
              </section>

              <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
                <section className="lg:col-span-6 jaipur-card rounded-2xl p-5 space-y-3">
                  <h3 className="font-royal text-lg font-bold text-[#7a1837]">
                    Submit Pre-Event Seating / Comfort Request
                  </h3>
                  <form onSubmit={handleSubmitSeatingPref} className="space-y-3 text-xs">
                    <label className="block">
                      <span className="font-semibold text-[#5a2b20]">Guest / Family Member Name</span>
                      <input
                        required
                        value={prefForm.guest_name}
                        onChange={(e) => setPrefForm({ ...prefForm, guest_name: e.target.value })}
                        placeholder="e.g., Rajesh Uncle & Sunita Auntie"
                        className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                      />
                    </label>
                    <label className="block">
                      <span className="font-semibold text-[#5a2b20]">Family Grouping / Zone Note</span>
                      <input
                        value={prefForm.family_grouping_note}
                        onChange={(e) => setPrefForm({ ...prefForm, family_grouping_note: e.target.value })}
                        placeholder="e.g., Seat FAM-01 elders near Surya stage"
                        className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                      />
                    </label>
                    <div className="flex flex-wrap gap-4 pt-1">
                      <label className="inline-flex items-center gap-2 font-semibold text-[#5a2b20]">
                        <input
                          type="checkbox"
                          checked={prefForm.elderly_comfort}
                          onChange={(e) => setPrefForm({ ...prefForm, elderly_comfort: e.target.checked })}
                        />
                        Need Warm / Heater Seating (Elderly)
                      </label>
                      <label className="inline-flex items-center gap-2 font-semibold text-[#5a2b20]">
                        <input
                          type="checkbox"
                          checked={prefForm.wheelchair_accessible}
                          onChange={(e) => setPrefForm({ ...prefForm, wheelchair_accessible: e.target.checked })}
                        />
                        Wheelchair Accessible Table Required
                      </label>
                    </div>
                    <label className="block">
                      <span className="font-semibold text-[#5a2b20]">Additional Seating Note (Optional)</span>
                      <input
                        value={prefForm.conflict_note}
                        onChange={(e) => setPrefForm({ ...prefForm, conflict_note: e.target.value })}
                        placeholder="Any seating constraint for the organiser"
                        className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                      />
                    </label>
                    <button
                      type="submit"
                      disabled={submittingPref}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-4 py-2 font-bold text-white shadow-xs disabled:opacity-60 cursor-pointer"
                    >
                      <Send className="h-3.5 w-3.5" />
                      {submittingPref ? 'Submitting...' : 'Send Pre-Event Seating Request'}
                    </button>
                  </form>
                </section>

                <section className="lg:col-span-6 jaipur-card rounded-2xl p-5 space-y-3">
                  <h3 className="font-royal text-lg font-bold text-[#7a1837]">
                    Your Submitted Pre-Event Requests ({(experience?.seating_preferences || []).length})
                  </h3>
                  {(experience?.seating_preferences || []).length === 0 ? (
                    <EmptyState
                      title="No requests submitted yet"
                      description="Need wheelchair access, heater warmth, or family proximity? Send a request on the left."
                    />
                  ) : (
                    <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                      {(experience?.seating_preferences || []).map((p) => (
                        <div key={p.id} className="rounded-xl border border-[#e6cab6] bg-white p-3 text-xs space-y-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-bold text-[#3b1521]">{p.guest_name}</span>
                            <StatusPill value={p.status} />
                          </div>
                          {p.family_grouping_note && <p className="text-[#5a2b20]">{p.family_grouping_note}</p>}
                          <div className="flex flex-wrap gap-2 text-[10px] text-[#7c5647]">
                            {p.elderly_comfort && <span className="font-semibold text-amber-800">• Elderly Warmth</span>}
                            {p.wheelchair_accessible && <span className="font-semibold text-teal-800">• Wheelchair Access</span>}
                            {p.conflict_note && <span>• Note: {p.conflict_note}</span>}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              </div>
            </div>
          )}

          {/* TAB 3: LIVE SEATING ARRANGEMENT (REAL-TIME WEBSOCKET) */}
          {tab === 'live_seating' && w && (
            <div className="space-y-5">
              <section className="jaipur-card rounded-2xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="font-royal text-xl font-bold text-[#7a1837] flex items-center gap-2">
                      <Radio className="h-5 w-5 text-[#9f1d45]" />
                      Live Seating Arrangement · {w.title}
                    </h3>
                    <p className="text-xs text-[#7c5647]">
                      Automatically updates in real time via WebSocket whenever wedding organisers or venue entrance staff commit seating changes.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-3 py-1 font-mono font-bold text-[#7a1837]">
                      Version v{seating?.version || 1}
                    </span>
                    {seating?.last_solver && (
                      <span className="rounded-full bg-indigo-50 border border-indigo-200 px-3 py-1 font-semibold text-indigo-800">
                        Engine: {seating.last_solver}
                      </span>
                    )}
                    <span
                      className={`rounded-full border px-3 py-1 font-semibold ${
                        wsStatus === 'connected'
                          ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                          : 'bg-amber-50 border-amber-200 text-amber-800'
                      }`}
                    >
                      WebSocket: {wsStatus}
                    </span>
                  </div>
                </div>

                {liveFeed.length > 0 && (
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3 space-y-1 text-xs">
                    <div className="font-bold text-emerald-900">Real-Time Venue Push Updates</div>
                    {liveFeed.map((item, idx) => (
                      <div key={idx} className="text-emerald-800 flex items-center justify-between gap-2">
                        <span>• {item.message}</span>
                        <span className="font-mono text-[10px]">
                          {item.version ? `v${item.version}` : ''}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                <TableFloorPlanGrid
                  tables={tables}
                  myTableId={seating?.assigned_table_id}
                  modeLabel="Live Sync"
                />
              </section>
            </div>
          )}

          {/* TAB 4: CEREMONIES & VENUES + PER-FUNCTION RSVP */}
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

          {/* TAB 5: ANNOUNCEMENTS */}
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
