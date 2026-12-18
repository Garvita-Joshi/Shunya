import { useCallback, useEffect, useState } from 'react'
import {
  Calendar,
  Heart,
  LifeBuoy,
  Megaphone,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  Users,
} from 'lucide-react'
import {
  addCoupleGuestProfileV1,
  deleteCoupleGuestV1,
  fetchCoupleDashboardV1,
  fetchCoupleWorkspaceV1,
  issueCoupleGuestInviteV1,
  submitCoupleSeatingPreferenceV1,
  updateCoupleWeddingProfileV1,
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

export default function CoupleDashboardD({ user }) {
  const [tab, setTab] = useState('overview')
  const [weddingId, setWeddingId] = useState(null)
  const [ws, setWs] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [issuedCode, setIssuedCode] = useState(null)
  const [confirmDelete, setConfirmDelete] = useState(null)

  const [profileDraft, setProfileDraft] = useState(null)
  const [guestForm, setGuestForm] = useState({ solver_guest_id: 102, full_name: '', phone: '', email: '', family_id: 'FAM-01' })
  const [inviteForm, setInviteForm] = useState({ intended_name: '', intended_phone: '', intended_email: '', guest_profile_id: '' })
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
        const maxGid = Math.max(100, ...(data.guests || []).map((g) => g.solver_guest_id || 0))
        setGuestForm((prev) => ({ ...prev, solver_guest_id: maxGid + 1 }))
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
            <h2 className="font-royal text-2xl font-bold text-[#7a1837]">
              {w?.title || 'Personal Wedding Dashboard'}
            </h2>
            <p className="text-xs text-[#7c5647]">
              Signed in as <strong className="uppercase text-[#9f1d45]">{user?.role}</strong> ({user?.full_name}) · Shared Bride &amp; Groom Workspace
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1 rounded-xl border border-[#dfbda7] bg-white px-3.5 py-2 text-xs font-semibold text-[#7a1837] cursor-pointer"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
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
            Individual Guest Access Code:{' '}
            <code className="font-mono font-bold bg-white px-2 py-0.5 rounded border border-emerald-300">
              {issuedCode}
            </code>{' '}
            (Share privately with the invited guest)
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
                      })
                      setMessage(`Added ${guestForm.full_name} to guest list.`)
                      setGuestForm({ ...guestForm, full_name: '', phone: '', email: '' })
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
                  <button type="submit" className="col-span-2 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">
                    <Plus className="h-3.5 w-3.5 inline mr-1" /> Add Guest
                  </button>
                </form>

                <div className="space-y-1.5 pt-2 max-h-72 overflow-y-auto">
                  {(ws?.guests || []).map((g) => (
                    <div key={g.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex items-center justify-between gap-2">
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
                  ))}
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
              </section>
            </div>
          )}

          {/* TAB 2B: SHARED WEDDING OPERATIONS (BUDGET, VENDORS, CSV, PROGRESS) */}
          {tab === 'wedding_ops' && (
            <WeddingOperationsPanel weddingId={weddingId} role={user?.role || 'bride'} />
          )}

          {/* TAB 3: SEATING & PREFERENCES */}
          {tab === 'seating' && (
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
                      <StatusPill value={p.status} />
                    </div>
                  ))}
                </div>
              </section>

              <section className="jaipur-card rounded-2xl p-5 space-y-3">
                <h3 className="font-royal text-lg font-bold text-[#7a1837]">Current Seating Allocations</h3>
                {(ws?.guests || []).filter((g) => g.assigned_table_id).length === 0 ? (
                  <EmptyState
                    title="Seating arrangement not finalised yet"
                    description="Once your wedding organisation runs the CP-SAT solver, table allocations appear here."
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
          )}

          {/* TAB 4: ANNOUNCEMENTS */}
          {tab === 'announcements' && (
            <section className="jaipur-card rounded-2xl p-5 space-y-2.5">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">Wedding Announcements</h3>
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
