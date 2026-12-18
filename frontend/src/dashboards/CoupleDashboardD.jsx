import { useCallback, useEffect, useState } from 'react'
import {
  Calendar,
  Cpu,
  Heart,
  Megaphone,
  Plus,
  Sparkles,
  Trash2,
  UserPlus,
  Users,
} from 'lucide-react'
import {
  addCoupleGuestProfileV1,
  deleteCoupleGuestV1,
  fetchCoupleDashboardV1,
  fetchCoupleWorkspaceV1,
  issueCoupleGuestInviteV1,
  issueCouplePartnerInviteV1,
  postWeddingAnnouncementV1,
  solveOrgWeddingSeatingV1,
  submitCoupleSeatingPreferenceV1,
  updateCoupleGuestProfileV1,
  updateCoupleWeddingProfileV1,
  updateSeatingPreferenceStatusV1,
} from '../auth/authV1Api'
import { createOpsFunctionV1 } from '../auth/operationsV1Api'
import {
  ConfirmModal,
  EmptyState,
  FeedbackBanners,
  KpiCard,
  LoadingCard,
  StatusPill,
  SubTabBar,
} from './DashboardUI'
import SeatingCanvas from '../components/SeatingCanvas'
import WeddingOperationsPanel from './WeddingOperationsPanel'

export default function CoupleDashboardD({
  user,
  onOpenWeddingInStudio,
  onAnnouncementPublished,
}) {
  const [tab, setTab] = useState('overview')
  const [weddingId, setWeddingId] = useState(null)
  const [ws, setWs] = useState(null)
  const [loading, setLoading] = useState(true)
  const [solvingSeating, setSolvingSeating] = useState(false)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [issuedCode, setIssuedCode] = useState(null)
  const [issuedLabel, setIssuedLabel] = useState('Individual Guest Access Code')
  const [confirmDelete, setConfirmDelete] = useState(null)

  const [profileDraft, setProfileDraft] = useState(null)
  const [guestForm, setGuestForm] = useState({
    solver_guest_id: 102,
    full_name: '',
    phone: '',
    email: '',
    family_id: 'FAM-01',
    wheelchair: false,
    elderly: false,
    grandparent: false,
    prefers_warm: false,
    vip: false,
  })
  const [updatingGuestId, setUpdatingGuestId] = useState(null)
  const [inviteForm, setInviteForm] = useState({ intended_name: '', intended_phone: '', intended_email: '', guest_profile_id: '' })
  const [partnerInviteForm, setPartnerInviteForm] = useState({ intended_name: '', intended_phone: '', intended_email: '' })
  const [fnForm, setFnForm] = useState({ name: '', event_date: '', start_time: '19:00', end_time: '23:00', venue: '' })
  const [annForm, setAnnForm] = useState({ title: '', body: '', audience: 'all' })
  const [prefForm, setPrefForm] = useState({
    guest_name: '',
    guest_profile_id: '',
    family_grouping_note: '',
    elderly_comfort: false,
    wheelchair_accessible: false,
    conflict_note: '',
  })

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const dash = await fetchCoupleDashboardV1()
      const firstId = dash.weddings?.[0]?.id || null
      setWeddingId(firstId)
      if (firstId) {
        const data = await fetchCoupleWorkspaceV1(firstId)
        setWs(data)
        const maxGid = (data.guests || []).reduce((m, g) => Math.max(m, g.solver_guest_id || 0), 100)
        setGuestForm((prev) => ({ ...prev, solver_guest_id: maxGid + 1 }))
        setFnForm((prev) => ({
          ...prev,
          event_date: prev.event_date || data.wedding?.start_date || '',
          venue: prev.venue || data.wedding?.venue || '',
        }))
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (loading && !ws) return <LoadingCard text="Loading your wedding workspace..." />

  const w = ws?.wedding
  const rsvp = ws?.rsvp_summary || {}
  const isSelfManaged = Boolean(w?.is_self_managed || user?.is_standalone_couple)
  const partnerRoleLabel = user?.role === 'bride' ? 'Groom' : 'Bride'

  const handleSolveOwnSeating = async (solver = 'cpsat') => {
    if (!weddingId) return
    setSolvingSeating(true)
    setError(null)
    try {
      const res = await solveOrgWeddingSeatingV1(weddingId, solver)
      setMessage(
        `Seating arrangement updated (${res.summary?.solver || solver}: ${res.summary?.status}, ${Object.keys(res.assignments || {}).length} guests seated).`
      )
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setSolvingSeating(false)
    }
  }

  const tabs = [
    { id: 'overview', label: 'Wedding Overview & Schedule', icon: Calendar },
    { id: 'guests', label: 'Guests & Invitations', icon: Users },
    { id: 'wedding_ops', label: 'Budget, Vendors, CSV & Progress', icon: Sparkles },
    { id: 'seating', label: 'Seating & Preferences', icon: Sparkles },
    { id: 'announcements', label: 'Announcements', icon: Megaphone, badge: (ws?.announcements || []).length },
  ]

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-[#9f1d45] to-[#d97706] text-white flex items-center justify-center shadow-xs">
            <Heart className="h-5 w-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
                {w?.title || 'Personal Wedding Dashboard'}
              </h2>
              {isSelfManaged && (
                <span className="rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-emerald-800">
                  Self-Managed Wedding
                </span>
              )}
            </div>
            <p className="text-xs text-[#7c5647]">
              Signed in as <strong className="uppercase text-[#9f1d45]">{user?.role}</strong> ({user?.full_name}) · Shared Bride &amp; Groom Workspace
            </p>
          </div>
        </div>
        {isSelfManaged && weddingId && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={solvingSeating}
              onClick={() => handleSolveOwnSeating('cpsat')}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-3.5 py-2 text-xs font-bold text-white shadow-xs hover:brightness-105 disabled:opacity-50 transition cursor-pointer"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {solvingSeating ? 'Optimising Seating...' : 'Run CP-SAT Seating Solver'}
            </button>
            {onOpenWeddingInStudio && (
              <button
                type="button"
                onClick={() => onOpenWeddingInStudio(weddingId)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#dfbda7] bg-white px-3.5 py-2 text-xs font-bold text-[#7a1837] hover:bg-[#fdf0f5] transition cursor-pointer"
              >
                <Cpu className="h-3.5 w-3.5" /> Open Seating Studio
              </button>
            )}
          </div>
        )}
      </div>

      <FeedbackBanners
        error={error}
        message={message}
        onClearError={() => setError(null)}
        onClearMessage={() => setMessage(null)}
      />

      {issuedCode && (
        <div className="rounded-xl border-2 border-emerald-400 bg-emerald-50 px-4 py-3 text-xs text-emerald-950 flex flex-wrap items-center justify-between gap-2">
          <span>
            {issuedLabel}:{' '}
            <code className="font-mono font-bold bg-white px-2 py-0.5 rounded border border-emerald-300">
              {issuedCode}
            </code>{' '}
            (Share privately with the invited person)
          </span>
          <button type="button" onClick={() => setIssuedCode(null)} className="text-[11px] font-bold underline cursor-pointer">
            Dismiss
          </button>
        </div>
      )}

      {!w ? (
        <EmptyState
          title="No linked wedding found"
          description="Ask your wedding organisation to send your individual Bride or Groom invitation."
        />
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <KpiCard label="Preparation Progress" value={`${w.progress_pct}%`} sub={w.status} />
            <KpiCard label="Total Guests" value={rsvp.total_guests ?? 0} sub={`${rsvp.confirmed ?? 0} confirmed RSVPs`} accent="teal" />
            <KpiCard label="Functions" value={(ws?.functions || []).length} sub={`${w.start_date} – ${w.end_date}`} accent="amber" />
            <KpiCard label="Seated Guests" value={ws?.seating_assignments_count ?? 0} sub={`${(ws?.seating_preferences || []).length} preferences logged`} accent="indigo" />
          </div>

          <SubTabBar tabs={tabs} active={tab} onChange={setTab} />

          {(ws?.announcements || []).length > 0 && tab !== 'announcements' && (
            <div className="jaipur-card rounded-2xl px-4 py-3 border border-[#e5a3ba] bg-[#fdf4f8] flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 min-w-0">
                <Megaphone className="h-4 w-4 text-[#9f1d45] shrink-0" />
                <span className="font-bold text-[#7a1837] shrink-0">Latest Announcement:</span>
                <span className="font-semibold text-[#3b1521] truncate">{ws.announcements[0].title}</span>
                <span className="hidden sm:inline text-[#6e525b] truncate">— {ws.announcements[0].body}</span>
              </div>
              <button
                type="button"
                onClick={() => setTab('announcements')}
                className="text-[11px] font-bold text-[#9f1d45] hover:underline shrink-0 cursor-pointer"
              >
                View all ({ws.announcements.length})
              </button>
            </div>
          )}

          {/* TAB 1: OVERVIEW & SCHEDULE */}
          {tab === 'overview' && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              <section className="lg:col-span-5 jaipur-card rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="font-royal text-lg font-bold text-[#7a1837]">Wedding Profile</h3>
                  {!profileDraft && (
                    <button
                      type="button"
                      onClick={() => setProfileDraft({ title: w.title, couple_names: w.couple_names, venue: w.venue })}
                      className="rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                    >
                      Edit Details
                    </button>
                  )}
                </div>

                {profileDraft ? (
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault()
                      setError(null)
                      try {
                        await updateCoupleWeddingProfileV1(weddingId, profileDraft)
                        setMessage('Wedding profile updated (visible to both Bride & Groom).')
                        setProfileDraft(null)
                        await load()
                      } catch (err) {
                        setError(err.message)
                      }
                    }}
                    className="space-y-2.5 text-xs"
                  >
                    <input required value={profileDraft.title} onChange={(e) => setProfileDraft({ ...profileDraft, title: e.target.value })} placeholder="Wedding Title" className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                    <input required value={profileDraft.couple_names} onChange={(e) => setProfileDraft({ ...profileDraft, couple_names: e.target.value })} placeholder="Couple Names" className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                    <input required value={profileDraft.venue} onChange={(e) => setProfileDraft({ ...profileDraft, venue: e.target.value })} placeholder="Venue" className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                    <div className="flex gap-2">
                      <button type="submit" className="flex-1 rounded-xl bg-[#9f1d45] py-2 font-bold text-white cursor-pointer">Save</button>
                      <button type="button" onClick={() => setProfileDraft(null)} className="rounded-xl border border-[#dfbda7] px-3 py-2 cursor-pointer">Cancel</button>
                    </div>
                  </form>
                ) : (
                  <div className="space-y-2 text-xs text-[#5a2b20]">
                    <p><strong>Couple:</strong> {w.couple_names}</p>
                    <p><strong>Dates:</strong> {w.start_date} to {w.end_date}</p>
                    <p><strong>Venue:</strong> {w.venue}, {w.city}</p>
                    <p className="flex items-center gap-2"><strong>Status:</strong> <StatusPill value={w.status} /></p>
                    <div className="pt-2">
                      <div className="w-full bg-[#f5e7dc] rounded-full h-2.5 overflow-hidden">
                        <div className="bg-gradient-to-r from-[#9f1d45] to-[#d97706] h-2.5" style={{ width: `${w.progress_pct}%` }} />
                      </div>
                    </div>
                  </div>
                )}
              </section>

              <section className="lg:col-span-7 jaipur-card rounded-2xl p-5 space-y-3">
                <h3 className="font-royal text-lg font-bold text-[#7a1837]">Ceremony Schedule</h3>
                {isSelfManaged && (
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault()
                      setError(null)
                      try {
                        await createOpsFunctionV1(weddingId, {
                          name: fnForm.name,
                          event_date: fnForm.event_date || w.start_date,
                          start_time: fnForm.start_time,
                          end_time: fnForm.end_time,
                          venue: fnForm.venue || w.venue,
                        })
                        setMessage(`Added ceremony "${fnForm.name}" to your schedule.`)
                        setFnForm({ name: '', event_date: w.start_date, start_time: '19:00', end_time: '23:00', venue: w.venue })
                        await load()
                      } catch (err) {
                        setError(err.message)
                      }
                    }}
                    className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-3 grid grid-cols-1 sm:grid-cols-6 gap-2 text-xs"
                  >
                    <input
                      required
                      placeholder="Ceremony (e.g. Mehendi)"
                      value={fnForm.name}
                      onChange={(e) => setFnForm({ ...fnForm, name: e.target.value })}
                      className="sm:col-span-2 rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1.5"
                    />
                    <input
                      required
                      type="date"
                      value={fnForm.event_date}
                      onChange={(e) => setFnForm({ ...fnForm, event_date: e.target.value })}
                      className="rounded-lg border border-[#dfbda7] bg-white px-2 py-1.5"
                    />
                    <input
                      required
                      type="time"
                      value={fnForm.start_time}
                      onChange={(e) => setFnForm({ ...fnForm, start_time: e.target.value })}
                      className="rounded-lg border border-[#dfbda7] bg-white px-2 py-1.5"
                    />
                    <input
                      required
                      type="time"
                      value={fnForm.end_time}
                      onChange={(e) => setFnForm({ ...fnForm, end_time: e.target.value })}
                      className="rounded-lg border border-[#dfbda7] bg-white px-2 py-1.5"
                    />
                    <button
                      type="submit"
                      className="rounded-lg bg-[#9f1d45] px-3 py-1.5 font-bold text-white hover:brightness-105 cursor-pointer"
                    >
                      + Add
                    </button>
                  </form>
                )}
                {(ws?.functions || []).length === 0 ? (
                  <EmptyState title="No ceremonies scheduled yet" />
                ) : (
                  <div className="space-y-2">
                    {(ws?.functions || []).map((fn) => (
                      <div key={fn.id} className="rounded-xl border border-[#e6cab6] bg-white p-3.5 text-xs flex items-center justify-between gap-2">
                        <div>
                          <p className="font-bold text-sm text-[#3b1521]">{fn.name}</p>
                          <p className="text-[#7c5647]">{fn.event_date} · {fn.start_time}–{fn.end_time} · {fn.venue}</p>
                        </div>
                        <StatusPill value={fn.status} />
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
          )}

          {/* TAB 2: GUESTS & INVITATIONS */}
          {tab === 'guests' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <section className="jaipur-card rounded-2xl p-5 space-y-3">
                <h3 className="font-royal text-lg font-bold text-[#7a1837]">Add Relative / Guest</h3>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault()
                    setError(null)
                    try {
                      await addCoupleGuestProfileV1(weddingId, {
                        solver_guest_id: Number(guestForm.solver_guest_id),
                        full_name: guestForm.full_name,
                        phone: guestForm.phone || null,
                        email: guestForm.email || null,
                        family_id: guestForm.family_id || null,
                        wheelchair: Boolean(guestForm.wheelchair),
                        elderly: Boolean(guestForm.elderly),
                        grandparent: Boolean(guestForm.grandparent),
                        prefers_warm: Boolean(guestForm.prefers_warm || guestForm.grandparent),
                        vip: Boolean(guestForm.vip),
                      })
                      setMessage(`Added ${guestForm.full_name} to guest list.`)
                      setGuestForm({
                        ...guestForm,
                        full_name: '',
                        phone: '',
                        email: '',
                        wheelchair: false,
                        elderly: false,
                        grandparent: false,
                        prefers_warm: false,
                        vip: false,
                      })
                      await load()
                    } catch (err) {
                      setError(err.message)
                    }
                  }}
                  className="grid grid-cols-2 gap-2 text-xs"
                >
                  <input type="number" min={1} required value={guestForm.solver_guest_id} onChange={(e) => setGuestForm({ ...guestForm, solver_guest_id: e.target.value })} placeholder="Guest ID" className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <input required value={guestForm.full_name} onChange={(e) => setGuestForm({ ...guestForm, full_name: e.target.value })} placeholder="Full Name" className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <input value={guestForm.phone} onChange={(e) => setGuestForm({ ...guestForm, phone: e.target.value })} placeholder="Phone (+91...)" className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <input value={guestForm.family_id} onChange={(e) => setGuestForm({ ...guestForm, family_id: e.target.value })} placeholder="Family ID (e.g. FAM-01)" className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <div className="col-span-2 rounded-xl border border-[#efdccb] bg-[#fffaf4] px-3 py-2 flex flex-wrap gap-x-4 gap-y-1.5 text-[11px]">
                    <label className="inline-flex items-center gap-1.5 font-semibold text-[#5a2b20] cursor-pointer">
                      <input type="checkbox" checked={guestForm.wheelchair} onChange={(e) => setGuestForm({ ...guestForm, wheelchair: e.target.checked })} />
                      Wheelchair
                    </label>
                    <label className="inline-flex items-center gap-1.5 font-semibold text-[#5a2b20] cursor-pointer">
                      <input type="checkbox" checked={guestForm.prefers_warm} onChange={(e) => setGuestForm({ ...guestForm, prefers_warm: e.target.checked })} />
                      Warm / Heater
                    </label>
                    <label className="inline-flex items-center gap-1.5 font-semibold text-[#5a2b20] cursor-pointer">
                      <input type="checkbox" checked={guestForm.elderly} onChange={(e) => setGuestForm({ ...guestForm, elderly: e.target.checked })} />
                      Elderly
                    </label>
                    <label className="inline-flex items-center gap-1.5 font-semibold text-[#5a2b20] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={guestForm.grandparent}
                        onChange={(e) =>
                          setGuestForm({
                            ...guestForm,
                            grandparent: e.target.checked,
                            prefers_warm: e.target.checked ? true : guestForm.prefers_warm,
                          })
                        }
                      />
                      Grandparent (Warm + Draught-Free)
                    </label>
                    <label className="inline-flex items-center gap-1.5 font-semibold text-[#7a1837] cursor-pointer">
                      <input type="checkbox" checked={guestForm.vip} onChange={(e) => setGuestForm({ ...guestForm, vip: e.target.checked })} />
                      VIP Priority
                    </label>
                  </div>
                  <button type="submit" className="col-span-2 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">
                    <Plus className="h-3.5 w-3.5 inline mr-1" /> Add Guest
                  </button>
                </form>

                <div className="space-y-1.5 pt-2 max-h-80 overflow-y-auto">
                  {(ws?.guests || []).map((g) => {
                    const toggleFlag = async (field) => {
                      setUpdatingGuestId(g.id)
                      setError(null)
                      try {
                        const nextVal = !g[field]
                        const patch = { [field]: nextVal }
                        if (field === 'grandparent' && nextVal) patch.prefers_warm = true
                        await updateCoupleGuestProfileV1(weddingId, g.id, patch)
                        setMessage(`Updated seating needs for ${g.full_name}.`)
                        await load()
                      } catch (err) {
                        setError(err.message)
                      } finally {
                        setUpdatingGuestId(null)
                      }
                    }
                    const flagPills = [
                      { key: 'wheelchair', label: 'Wheelchair', activeCls: 'bg-teal-100 text-teal-900 border-teal-300' },
                      { key: 'prefers_warm', label: 'Warm', activeCls: 'bg-amber-100 text-amber-900 border-amber-300' },
                      { key: 'elderly', label: 'Elderly', activeCls: 'bg-orange-100 text-orange-900 border-orange-300' },
                      { key: 'grandparent', label: 'Grandparent', activeCls: 'bg-rose-100 text-rose-900 border-rose-300' },
                      { key: 'vip', label: 'VIP', activeCls: 'bg-indigo-100 text-indigo-900 border-indigo-300' },
                    ]
                    return (
                      <div key={g.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <div>
                            <span className="font-mono text-[#7c5647] mr-1.5">#{g.solver_guest_id}</span>
                            <strong>{g.full_name}</strong> ({g.family_id || 'Solo'}) ·{' '}
                            <StatusPill value={g.rsvp_status} />
                          </div>
                          <button
                            type="button"
                            onClick={() => setConfirmDelete(g)}
                            className="rounded-lg border border-red-200 text-red-700 p-1 cursor-pointer"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                        <div className="flex flex-wrap items-center gap-1">
                          {flagPills.map((fp) => {
                            const on = Boolean(g[fp.key])
                            return (
                              <button
                                key={fp.key}
                                type="button"
                                disabled={updatingGuestId === g.id}
                                onClick={() => toggleFlag(fp.key)}
                                className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold transition cursor-pointer disabled:opacity-50 ${
                                  on
                                    ? fp.activeCls
                                    : 'bg-[#fbf7f3] text-[#8c6454] border-[#e6d2c3] hover:bg-[#f5e7dc]'
                                }`}
                                title={`Toggle ${fp.label} for ${g.full_name}`}
                              >
                                {on ? '✓ ' : '+ '}{fp.label}
                              </button>
                            )
                          })}
                        </div>
                      </div>
                    )
                  })}
                </div>
              </section>

              <section className="jaipur-card rounded-2xl p-5 space-y-3">
                <h3 className="font-royal text-lg font-bold text-[#7a1837]">Send Individual Guest Invitation</h3>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault()
                    setError(null)
                    try {
                      const res = await issueCoupleGuestInviteV1(weddingId, {
                        intended_name: inviteForm.intended_name,
                        intended_phone: inviteForm.intended_phone || null,
                        intended_email: inviteForm.intended_email || null,
                        guest_profile_id: inviteForm.guest_profile_id ? Number(inviteForm.guest_profile_id) : null,
                      })
                      setIssuedLabel('Individual Guest Access Code')
                      setIssuedCode(res.access_code)
                      setInviteForm({ intended_name: '', intended_phone: '', intended_email: '', guest_profile_id: '' })
                      await load()
                    } catch (err) {
                      setError(err.message)
                    }
                  }}
                  className="space-y-2 text-xs"
                >
                  <select
                    value={inviteForm.guest_profile_id}
                    onChange={(e) => {
                      const gid = e.target.value
                      const found = (ws?.guests || []).find((g) => String(g.id) === gid)
                      setInviteForm({
                        guest_profile_id: gid,
                        intended_name: found?.full_name || inviteForm.intended_name,
                        intended_phone: found?.phone || inviteForm.intended_phone,
                        intended_email: found?.email || inviteForm.intended_email,
                      })
                    }}
                    className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                  >
                    <option value="">Link to existing guest profile (optional)...</option>
                    {(ws?.guests || []).map((g) => (
                      <option key={g.id} value={g.id}>#{g.solver_guest_id} — {g.full_name}</option>
                    ))}
                  </select>
                  <input required placeholder="Guest Name" value={inviteForm.intended_name} onChange={(e) => setInviteForm({ ...inviteForm, intended_name: e.target.value })} className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <div className="grid grid-cols-2 gap-2">
                    <input placeholder="Phone (+91...)" value={inviteForm.intended_phone} onChange={(e) => setInviteForm({ ...inviteForm, intended_phone: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                    <input type="email" placeholder="Email (optional)" value={inviteForm.intended_email} onChange={(e) => setInviteForm({ ...inviteForm, intended_email: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  </div>
                  <button type="submit" className="w-full rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">
                    Generate Single-Use Guest Access Code
                  </button>
                </form>

                <div className="space-y-1.5 pt-2 max-h-64 overflow-y-auto">
                  {(ws?.guest_invitations || []).map((inv) => (
                    <div key={inv.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex items-center justify-between">
                      <span><strong>{inv.intended_name}</strong> ({inv.intended_phone || inv.intended_email})</span>
                      <StatusPill value={inv.status} />
                    </div>
                  ))}
                </div>

                {isSelfManaged && (
                  <div className="pt-4 mt-4 border-t border-[#e6cab6] space-y-2.5">
                    <div className="flex items-center gap-1.5">
                      <UserPlus className="h-4 w-4 text-[#9f1d45]" />
                      <h4 className="font-royal text-base font-bold text-[#7a1837]">
                        Invite Your Partner ({partnerRoleLabel})
                      </h4>
                    </div>
                    <p className="text-[11px] text-[#7c5647]">
                      Generate a single-use code so your {partnerRoleLabel.toLowerCase()} can co-manage this self-managed wedding with you.
                    </p>
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault()
                        setError(null)
                        try {
                          const res = await issueCouplePartnerInviteV1(weddingId, {
                            intended_name: partnerInviteForm.intended_name,
                            intended_phone: partnerInviteForm.intended_phone || null,
                            intended_email: partnerInviteForm.intended_email || null,
                          })
                          setIssuedLabel(`${partnerRoleLabel} Partner Access Code`)
                          setIssuedCode(res.access_code)
                          setPartnerInviteForm({ intended_name: '', intended_phone: '', intended_email: '' })
                          await load()
                        } catch (err) {
                          setError(err.message)
                        }
                      }}
                      className="space-y-2 text-xs"
                    >
                      <input
                        required
                        placeholder={`${partnerRoleLabel} Full Name`}
                        value={partnerInviteForm.intended_name}
                        onChange={(e) => setPartnerInviteForm({ ...partnerInviteForm, intended_name: e.target.value })}
                        className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                      />
                      <div className="grid grid-cols-2 gap-2">
                        <input
                          placeholder="Phone (+91...)"
                          value={partnerInviteForm.intended_phone}
                          onChange={(e) => setPartnerInviteForm({ ...partnerInviteForm, intended_phone: e.target.value })}
                          className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                        />
                        <input
                          type="email"
                          placeholder="Email (optional)"
                          value={partnerInviteForm.intended_email}
                          onChange={(e) => setPartnerInviteForm({ ...partnerInviteForm, intended_email: e.target.value })}
                          className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                        />
                      </div>
                      <button
                        type="submit"
                        className="w-full rounded-xl border border-[#9f1d45] bg-[#fdf0f5] py-2 font-bold text-[#9f1d45] hover:bg-[#fae2ec] transition cursor-pointer"
                      >
                        Generate {partnerRoleLabel} Invite Code
                      </button>
                    </form>
                  </div>
                )}
              </section>
            </div>
          )}

          {/* TAB 2B: SHARED WEDDING OPERATIONS (BUDGET, VENDORS, CSV, PROGRESS) */}
          {tab === 'wedding_ops' && (
            <WeddingOperationsPanel
              weddingId={weddingId}
              role={user?.role || 'bride'}
              isSelfManaged={isSelfManaged}
            />
          )}

          {/* TAB 3: SEATING & PREFERENCES */}
          {tab === 'seating' && (
            <div className="space-y-5">
              {/* Visual Interactive Seating Plan (Floor Plan SVG + Table Cards) */}
              {ws?.seating_problem && (
                <SeatingCanvas
                  problem={ws.seating_problem}
                  cpsat={
                    ws?.seating_assignments && Object.keys(ws.seating_assignments).length > 0
                      ? {
                          status: ws.seating_summary?.status || 'OPTIMAL',
                          feasible: ws.seating_summary?.feasible ?? true,
                          assignments: ws.seating_assignments,
                          unallocated_guest_ids: [],
                        }
                      : null
                  }
                  greedy={null}
                  activeView="cpsat"
                  onSelectView={() => {}}
                />
              )}

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <section className="jaipur-card rounded-2xl p-5 space-y-3">
                  <h3 className="font-royal text-lg font-bold text-[#7a1837]">Submit Guest Seating Preference</h3>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault()
                    setError(null)
                    try {
                      await submitCoupleSeatingPreferenceV1(weddingId, {
                        guest_profile_id: prefForm.guest_profile_id ? Number(prefForm.guest_profile_id) : null,
                        guest_name: prefForm.guest_name,
                        family_grouping_note: prefForm.family_grouping_note,
                        elderly_comfort: prefForm.elderly_comfort,
                        wheelchair_accessible: prefForm.wheelchair_accessible,
                        conflict_note: prefForm.conflict_note,
                      })
                      setMessage('Seating preference submitted to your planning team.')
                      setPrefForm({
                        guest_name: '',
                        guest_profile_id: '',
                        family_grouping_note: '',
                        elderly_comfort: false,
                        wheelchair_accessible: false,
                        conflict_note: '',
                      })
                      await load()
                    } catch (err) {
                      setError(err.message)
                    }
                  }}
                  className="space-y-2.5 text-xs"
                >
                  <select
                    value={prefForm.guest_profile_id}
                    onChange={(e) => {
                      const gid = e.target.value
                      const found = (ws?.guests || []).find((g) => String(g.id) === gid)
                      setPrefForm({
                        ...prefForm,
                        guest_profile_id: gid,
                        guest_name: found ? found.full_name : prefForm.guest_name,
                        wheelchair_accessible: found ? Boolean(found.wheelchair) : prefForm.wheelchair_accessible,
                        elderly_comfort: found ? Boolean(found.elderly || found.prefers_warm) : prefForm.elderly_comfort,
                      })
                    }}
                    className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                  >
                    <option value="">Select guest from roster (recommended) or type name below...</option>
                    {(ws?.guests || []).map((g) => (
                      <option key={g.id} value={g.id}>
                        #{g.solver_guest_id} — {g.full_name} ({g.family_id || 'Solo'})
                      </option>
                    ))}
                  </select>
                  <input required placeholder="Guest Name" value={prefForm.guest_name} onChange={(e) => setPrefForm({ ...prefForm, guest_name: e.target.value })} className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <input placeholder="Family Grouping Note (e.g. Seat with Sharma elders)" value={prefForm.family_grouping_note} onChange={(e) => setPrefForm({ ...prefForm, family_grouping_note: e.target.value })} className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <input placeholder="Seating Conflict Note (e.g. Keep separate from Uncle B)" value={prefForm.conflict_note} onChange={(e) => setPrefForm({ ...prefForm, conflict_note: e.target.value })} className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <div className="flex flex-wrap gap-4 py-1">
                    <label className="inline-flex items-center gap-1.5 font-semibold text-[#5a2b20]">
                      <input type="checkbox" checked={prefForm.elderly_comfort} onChange={(e) => setPrefForm({ ...prefForm, elderly_comfort: e.target.checked })} />
                      Elderly / Draught-Free Comfort
                    </label>
                    <label className="inline-flex items-center gap-1.5 font-semibold text-[#5a2b20]">
                      <input type="checkbox" checked={prefForm.wheelchair_accessible} onChange={(e) => setPrefForm({ ...prefForm, wheelchair_accessible: e.target.checked })} />
                      Wheelchair Accessible Space
                    </label>
                  </div>
                  <button type="submit" className="w-full rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">
                    Submit Seating Preference
                  </button>
                </form>

                <div className="space-y-1.5 pt-2">
                  {(ws?.seating_preferences || []).map((p) => (
                    <div key={p.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex items-center justify-between gap-2">
                      <div>
                        <strong>{p.guest_name}</strong>
                        <p className="text-[11px] text-[#7c5647]">
                          {p.elderly_comfort ? 'Elderly · ' : ''}
                          {p.wheelchair_accessible ? 'Wheelchair · ' : ''}
                          {p.family_grouping_note || p.conflict_note || 'Preference recorded'}
                        </p>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <StatusPill value={p.status} />
                        {isSelfManaged && p.status !== 'applied' && (
                          <button
                            type="button"
                            onClick={async () => {
                              try {
                                await updateSeatingPreferenceStatusV1(p.id, 'applied')
                                setMessage(`Marked preference for ${p.guest_name} as applied.`)
                                await load()
                              } catch (err) {
                                setError(err.message)
                              }
                            }}
                            className="rounded-lg border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-800 hover:bg-emerald-100 cursor-pointer"
                          >
                            Apply
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              <section className="jaipur-card rounded-2xl p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-royal text-lg font-bold text-[#7a1837]">Current Seating Allocations</h3>
                  {isSelfManaged && (
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        disabled={solvingSeating}
                        onClick={() => handleSolveOwnSeating('cpsat')}
                        className="rounded-lg bg-[#9f1d45] px-2.5 py-1 text-[11px] font-bold text-white hover:brightness-105 disabled:opacity-50 cursor-pointer"
                      >
                        {solvingSeating ? 'Solving...' : 'Optimise Now (CP-SAT)'}
                      </button>
                      {onOpenWeddingInStudio && (
                        <button
                          type="button"
                          onClick={() => onOpenWeddingInStudio(weddingId)}
                          className="rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1 text-[11px] font-bold text-[#7a1837] hover:bg-[#fdf0f5] cursor-pointer"
                        >
                          Full Studio
                        </button>
                      )}
                    </div>
                  )}
                </div>
                {(ws?.guests || []).filter((g) => g.assigned_table_id).length === 0 ? (
                  <EmptyState
                    title="Seating arrangement not finalised yet"
                    description={
                      isSelfManaged
                        ? 'Add your guests (or import a CSV), then click "Optimise Now (CP-SAT)" or open the Full Seating Studio to generate your seating plan.'
                        : 'Once your wedding organisation runs the CP-SAT solver, table allocations appear here.'
                    }
                  />
                ) : (
                  <div className="space-y-1.5 max-h-80 overflow-y-auto">
                    {(ws?.guests || []).map((g) => (
                      <div key={g.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex items-center justify-between">
                        <span><strong>{g.full_name}</strong> ({g.family_id || 'Solo'})</span>
                        <span className="font-bold text-[#9f1d45]">
                          {g.assigned_table_name || 'Pending'}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
              </div>
            </div>
          )}

          {/* TAB 4: ANNOUNCEMENTS */}
          {tab === 'announcements' && (
            <section className="jaipur-card rounded-2xl p-5 space-y-3">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">Wedding Announcements</h3>
              {isSelfManaged && (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault()
                    setError(null)
                    try {
                      await postWeddingAnnouncementV1(weddingId, annForm)
                      setMessage(`Published announcement "${annForm.title}" to guests.`)
                      setAnnForm({ title: '', body: '', audience: 'all' })
                      await load()
                      if (onAnnouncementPublished) onAnnouncementPublished()
                    } catch (err) {
                      setError(err.message)
                    }
                  }}
                  className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-3.5 space-y-2 text-xs"
                >
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    <input
                      required
                      placeholder="Announcement title"
                      value={annForm.title}
                      onChange={(e) => setAnnForm({ ...annForm, title: e.target.value })}
                      className="sm:col-span-2 rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1.5"
                    />
                    <select
                      value={annForm.audience}
                      onChange={(e) => setAnnForm({ ...annForm, audience: e.target.value })}
                      className="rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1.5"
                    >
                      <option value="all">All (Couple &amp; Guests)</option>
                      <option value="guests">Guests Only</option>
                      <option value="couple">Couple Only</option>
                    </select>
                  </div>
                  <textarea
                    required
                    rows={2}
                    placeholder="Share timing updates, dress code, or venue notes with your guests..."
                    value={annForm.body}
                    onChange={(e) => setAnnForm({ ...annForm, body: e.target.value })}
                    className="w-full rounded-lg border border-[#dfbda7] bg-white px-2.5 py-1.5"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-[#9f1d45] px-4 py-1.5 font-bold text-white hover:brightness-105 cursor-pointer"
                  >
                    Publish Announcement
                  </button>
                </form>
              )}
              {(ws?.announcements || []).length === 0 ? (
                <EmptyState title="No announcements yet" />
              ) : (
                (ws?.announcements || []).map((a) => (
                  <div key={a.id} className="rounded-xl border border-[#e6cab6] bg-white p-3.5 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-sm text-[#3b1521]">{a.title}</span>
                      <StatusPill value={a.audience} />
                    </div>
                    <p className="text-[#5a2b20]">{a.body}</p>
                    <p className="text-[10px] text-[#7c5647]">Posted by {a.author_name}</p>
                  </div>
                ))
              )}
            </section>
          )}
        </>
      )}

      <ConfirmModal
        open={Boolean(confirmDelete)}
        title={`Remove ${confirmDelete?.full_name}?`}
        description="This removes the guest profile from your wedding roster."
        confirmLabel="Remove Guest"
        danger
        onConfirm={async () => {
          const target = confirmDelete
          setConfirmDelete(null)
          try {
            await deleteCoupleGuestV1(weddingId, target.id)
            setMessage(`Removed ${target.full_name}.`)
            await load()
          } catch (err) {
            setError(err.message)
          }
        }}
        onCancel={() => setConfirmDelete(null)}
      />
    </div>
  )
}
