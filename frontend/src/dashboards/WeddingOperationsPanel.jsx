import { useCallback, useEffect, useState } from 'react'
import {
  AlertTriangle,
  BarChart3,
  Briefcase,
  Calendar,
  Download,
  Home,
  IndianRupee,
  MapPin,
  RefreshCw,
  Upload,
} from 'lucide-react'
import {
  addBudgetItemV1,
  createFamilyGroupV1,
  createVenueV1,
  createVendorV1,
  deleteVenueV1,
  downloadWeddingCsvReportV1,
  fetchBudgetV1,
  fetchFamiliesV1,
  fetchPaginatedGuestsV1,
  fetchVenuesV1,
  fetchVendorsV1,
  fetchWeddingCalendarOpsV1,
  fetchWeddingProgressV1,
  importGuestsCsvV1,
  upsertBudgetV1,
} from '../auth/operationsV1Api'
import { EmptyState, FeedbackBanners, KpiCard, LoadingCard, StatusPill, SubTabBar } from './DashboardUI'

function formatINR(val) {
  return `₹${Number(val || 0).toLocaleString('en-IN')}`
}

export default function WeddingOperationsPanel({ weddingId, role }) {
  const canSeeFinancials = ['admin', 'organisation', 'bride', 'groom'].includes(role)
  const canEditOps = ['admin', 'organisation'].includes(role)
  const canImportGuests = ['admin', 'organisation', 'bride', 'groom'].includes(role)

  const [tab, setTab] = useState('progress')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)

  const [progress, setProgress] = useState(null)
  const [venues, setVenues] = useState([])
  const [families, setFamilies] = useState([])
  const [guestsData, setGuestsData] = useState({ total: 0, guests: [] })
  const [vendors, setVendors] = useState([])
  const [budgetData, setBudgetData] = useState(null)
  const [calendarData, setCalendarData] = useState(null)

  const [venueForm, setVenueForm] = useState({ name: '', address: '', venue_type: 'Banquet Lawn', capacity: 300, accessibility_info: '' })
  const [familyForm, setFamilyForm] = useState({ code: '', family_name: '', representative_name: '', seating_preference_note: '' })
  const [csvText, setCsvText] = useState('full_name,family_id,phone,relationship_category,accessibility_needs\nAsha Devi,FAM-02,+919810010010,elder,wheelchair\nRohan Verma,FAM-02,+919810010011,cousin,')
  const [csvPreview, setCsvPreview] = useState(null)
  const [vendorForm, setVendorForm] = useState({ name: '', category: 'caterer', contact_person: '', phone: '', agreed_amount_inr: 0, advance_amount_inr: 0, booking_status: 'booked' })
  const [budgetPlanInput, setBudgetPlanInput] = useState('')
  const [expenseForm, setExpenseForm] = useState({ category: 'caterer', title: '', planned_amount_inr: 0, actual_amount_inr: 0, advance_paid_inr: 0 })

  const load = useCallback(async () => {
    if (!weddingId) return
    setLoading(true)
    setError(null)
    try {
      const reqs = [
        fetchWeddingProgressV1(weddingId),
        fetchVenuesV1(weddingId),
        fetchFamiliesV1(weddingId),
        fetchPaginatedGuestsV1(weddingId, { page: 1, page_size: 50 }),
        fetchVendorsV1(weddingId),
        fetchWeddingCalendarOpsV1(weddingId),
      ]
      if (canSeeFinancials) reqs.push(fetchBudgetV1(weddingId))
      const results = await Promise.all(reqs)
      setProgress(results[0])
      setVenues(results[1].venues || [])
      setFamilies(results[2].families || [])
      setGuestsData(results[3])
      setVendors(results[4].vendors || [])
      setCalendarData(results[5])
      if (canSeeFinancials && results[6]) {
        setBudgetData(results[6])
        setBudgetPlanInput(String(results[6].budget?.total_planned_budget_inr || ''))
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [weddingId, canSeeFinancials])

  useEffect(() => {
    load()
  }, [load])

  if (!weddingId) return <EmptyState title="Select a wedding to inspect operations" />
  if (loading && !progress) return <LoadingCard text="Loading wedding operations..." />

  const tabs = [
    { id: 'progress', label: 'Progress & Reports', icon: BarChart3 },
    { id: 'venues', label: 'Venues', icon: MapPin, badge: venues.length },
    { id: 'families_csv', label: 'Families & CSV Import', icon: Home },
    { id: 'vendors', label: 'Vendors', icon: Briefcase, badge: vendors.length },
    ...(canSeeFinancials ? [{ id: 'budget', label: 'Budget & Expenses', icon: IndianRupee }] : []),
    { id: 'calendar', label: 'Conflict Calendar', icon: Calendar, badge: (calendarData?.conflicts || []).length },
  ]

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SubTabBar tabs={tabs} active={tab} onChange={setTab} />
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1 rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-semibold text-[#7a1837] cursor-pointer"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh Ops
        </button>
      </div>

      <FeedbackBanners
        error={error}
        message={message}
        onClearError={() => setError(null)}
        onClearMessage={() => setMessage(null)}
      />

      {/* TAB 1: REAL PROGRESS ANALYTICS & CSV EXPORTS */}
      {tab === 'progress' && progress && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <KpiCard label="Functions" value={progress.functions.total} sub={`${progress.functions.completed} completed`} />
            <KpiCard label="Guest RSVPs" value={progress.guests.accepted} sub={`of ${progress.guests.total} active`} accent="teal" />
            <KpiCard label="Tasks Done" value={progress.tasks.completed} sub={`${progress.tasks.overdue} overdue · ${progress.tasks.blocked} blocked`} accent="amber" />
            <KpiCard label="Vendors Booked" value={progress.vendors.booked} sub={`of ${progress.vendors.total}`} accent="indigo" />
            <KpiCard label="Seating Coverage" value={`${progress.seating.coverage_pct}%`} sub={`${progress.seating.seated_guests}/${progress.seating.total_guests} seated`} />
            {canSeeFinancials && progress.budget && (
              <KpiCard label="Budget Used" value={`${progress.budget.utilization_pct}%`} sub={`${formatINR(progress.budget.total_actual_inr)} spent`} accent="amber" />
            )}
          </div>

          {/* Jaipur-Themed Live Operations & Progress Metrics Charts */}
          {(() => {
            const fnTotal = progress.functions.total || 0
            const fnPct = fnTotal > 0 ? Math.round((progress.functions.completed / fnTotal) * 100) : 0
            const taskTotal = progress.tasks.total || 0
            const taskDonePct = taskTotal > 0 ? Math.round((progress.tasks.completed / taskTotal) * 100) : 0
            const vendorTotal = progress.vendors.total || 0
            const vendorPct = vendorTotal > 0 ? Math.round((progress.vendors.booked / vendorTotal) * 100) : 0
            const seatPct = Math.min(100, Math.round(progress.seating.coverage_pct || 0))

            const gTotal = progress.guests.total || 0
            const gAcc = progress.guests.accepted || 0
            const gPend = progress.guests.pending ?? Math.max(0, gTotal - gAcc)
            const gDecl = Math.max(0, gTotal - gAcc - gPend)
            const accPct = gTotal > 0 ? Math.round((gAcc / gTotal) * 100) : 0
            const pendPct = gTotal > 0 ? Math.round((gPend / gTotal) * 100) : 0

            const radius = 40
            const circ = 2 * Math.PI * radius
            const accArc = gTotal > 0 ? (gAcc / gTotal) * circ : 0
            const pendArc = gTotal > 0 ? (gPend / gTotal) * circ : 0
            const declArc = Math.max(0, circ - accArc - pendArc)

            const readinessBars = [
              {
                label: 'Ceremony Functions Completed',
                count: `${progress.functions.completed} / ${fnTotal}`,
                pct: fnPct,
                bar: 'from-[#9f1d45] to-[#db2777]',
              },
              {
                label: 'Staff Tasks Executed',
                count: `${progress.tasks.completed} / ${taskTotal}`,
                pct: taskDonePct,
                bar: 'from-[#d97706] to-[#f59e0b]',
              },
              {
                label: 'Vendors Confirmed & Booked',
                count: `${progress.vendors.booked} / ${vendorTotal}`,
                pct: vendorPct,
                bar: 'from-[#1f2a68] to-[#6366f1]',
              },
              {
                label: 'Guest Seating Coverage',
                count: `${progress.seating.seated_guests} / ${progress.seating.total_guests} guests`,
                pct: seatPct,
                bar: 'from-[#0f766e] to-[#14b8a6]',
              },
            ]

            return (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
                {/* Execution & Readiness Chart */}
                <section className="lg:col-span-7 jaipur-card rounded-2xl p-5 space-y-4">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <h3 className="font-royal text-lg font-bold text-[#7a1837]">
                        Operations Readiness &amp; Execution Graph
                      </h3>
                      <p className="text-[11px] text-[#7c5647]">
                        Live completion rates across functions, staff tasks, vendors, and seating solver coverage
                      </p>
                    </div>
                  </div>

                  <div className="space-y-3.5">
                    {readinessBars.map((row) => (
                      <div key={row.label} className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-[#3b1521]">{row.label}</span>
                          <span className="font-mono text-[11px] font-bold text-[#7a1837]">
                            {row.count} ({row.pct}%)
                          </span>
                        </div>
                        <div className="h-3 w-full rounded-full bg-[#f4e6da] overflow-hidden border border-[#e6cbb8]/60">
                          <div
                            className={`h-full rounded-full bg-gradient-to-r ${row.bar} transition-all duration-500`}
                            style={{ width: `${row.pct}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>

                  {canSeeFinancials && progress.budget && (
                    <div className="pt-3 border-t border-[#efdccb] space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-bold text-[#7a1837]">Master INR Budget Burn</span>
                        <span className="font-mono text-[11px] font-semibold text-[#5c362c]">
                          {formatINR(progress.budget.total_actual_inr)} / {formatINR(progress.budget.total_estimated_inr)} ({progress.budget.utilization_pct}%)
                        </span>
                      </div>
                      <div className="h-3 w-full rounded-full bg-[#f4e6da] overflow-hidden border border-[#e6cbb8]/60">
                        <div
                          className={`h-full rounded-full transition-all duration-500 ${
                            progress.budget.utilization_pct > 100
                              ? 'bg-red-600'
                              : 'bg-gradient-to-r from-[#9f1d45] via-[#d97706] to-[#f59e0b]'
                          }`}
                          style={{ width: `${Math.min(100, Math.round(progress.budget.utilization_pct || 0))}%` }}
                        />
                      </div>
                    </div>
                  )}
                </section>

                {/* Guest RSVP Donut Visual */}
                <section className="lg:col-span-5 jaipur-card rounded-2xl p-5 flex flex-col justify-between gap-4">
                  <div>
                    <h3 className="font-royal text-lg font-bold text-[#7a1837]">
                      Guest RSVP &amp; Attendance Split
                    </h3>
                    <p className="text-[11px] text-[#7c5647]">
                      Real-time headcount confirmation across {gTotal} active wedding guests
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center justify-center sm:justify-start gap-6 py-1">
                    <div className="relative h-28 w-28 shrink-0">
                      <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90">
                        <circle
                          cx="50"
                          cy="50"
                          r={radius}
                          fill="transparent"
                          stroke="#f3e4d7"
                          strokeWidth="12"
                        />
                        {gTotal > 0 && (
                          <>
                            <circle
                              cx="50"
                              cy="50"
                              r={radius}
                              fill="transparent"
                              stroke="#0f766e"
                              strokeWidth="12"
                              strokeDasharray={`${accArc} ${circ}`}
                              strokeDashoffset={0}
                            />
                            <circle
                              cx="50"
                              cy="50"
                              r={radius}
                              fill="transparent"
                              stroke="#d97706"
                              strokeWidth="12"
                              strokeDasharray={`${pendArc} ${circ}`}
                              strokeDashoffset={-accArc}
                            />
                            {declArc > 0.5 && (
                              <circle
                                cx="50"
                                cy="50"
                                r={radius}
                                fill="transparent"
                                stroke="#be123c"
                                strokeWidth="12"
                                strokeDasharray={`${declArc} ${circ}`}
                                strokeDashoffset={-(accArc + pendArc)}
                              />
                            )}
                          </>
                        )}
                      </svg>
                      <div className="absolute inset-0 flex flex-col items-center justify-center">
                        <span className="font-royal text-2xl font-bold text-[#7a1837] leading-none">
                          {accPct}%
                        </span>
                        <span className="text-[9px] font-bold uppercase tracking-wider text-[#7c5647] mt-0.5">
                          Confirmed
                        </span>
                      </div>
                    </div>

                    <div className="flex-1 min-w-[150px] space-y-2 text-xs">
                      <div className="flex items-center justify-between rounded-xl bg-[#ecfdf5] border border-[#bbf7d0] px-3 py-1.5">
                        <span className="inline-flex items-center gap-1.5 font-semibold text-[#065f46]">
                          <span className="h-2.5 w-2.5 rounded-full bg-[#0f766e]" /> Accepted
                        </span>
                        <span className="font-mono font-bold text-[#065f46]">{gAcc} ({accPct}%)</span>
                      </div>
                      <div className="flex items-center justify-between rounded-xl bg-[#fffbeb] border border-[#fde68a] px-3 py-1.5">
                        <span className="inline-flex items-center gap-1.5 font-semibold text-[#92400e]">
                          <span className="h-2.5 w-2.5 rounded-full bg-[#d97706]" /> Pending
                        </span>
                        <span className="font-mono font-bold text-[#92400e]">{gPend} ({pendPct}%)</span>
                      </div>
                      <div className="flex items-center justify-between rounded-xl bg-[#fff1f2] border border-[#fecdd3] px-3 py-1.5">
                        <span className="inline-flex items-center gap-1.5 font-semibold text-[#9f1239]">
                          <span className="h-2.5 w-2.5 rounded-full bg-[#be123c]" /> Declined
                        </span>
                        <span className="font-mono font-bold text-[#9f1239]">{gDecl}</span>
                      </div>
                    </div>
                  </div>
                </section>
              </div>
            )
          })()}
        </div>
      )}

      {/* TAB 2: VENUES */}
      {tab === 'venues' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {canEditOps && (
            <section className="lg:col-span-5 jaipur-card rounded-2xl p-5 space-y-3">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">Add Wedding Venue</h3>
              <form
                onSubmit={async (e) => {
                  e.preventDefault()
                  setError(null)
                  try {
                    await createVenueV1(weddingId, { ...venueForm, capacity: Number(venueForm.capacity) })
                    setMessage(`Added venue "${venueForm.name}".`)
                    setVenueForm({ name: '', address: '', venue_type: 'Banquet Lawn', capacity: 300, accessibility_info: '' })
                    await load()
                  } catch (err) {
                    setError(err.message)
                  }
                }}
                className="space-y-2.5 text-xs"
              >
                <input required placeholder="Venue Name" value={venueForm.name} onChange={(e) => setVenueForm({ ...venueForm, name: e.target.value })} className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <input placeholder="Address" value={venueForm.address} onChange={(e) => setVenueForm({ ...venueForm, address: e.target.value })} className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <div className="grid grid-cols-2 gap-2">
                  <input placeholder="Type (Lawn / Ballroom)" value={venueForm.venue_type} onChange={(e) => setVenueForm({ ...venueForm, venue_type: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <input type="number" min={1} required placeholder="Capacity" value={venueForm.capacity} onChange={(e) => setVenueForm({ ...venueForm, capacity: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                </div>
                <input placeholder="Accessibility Info (e.g. Step-free ramp & wheelchair bays)" value={venueForm.accessibility_info} onChange={(e) => setVenueForm({ ...venueForm, accessibility_info: e.target.value })} className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <button type="submit" className="w-full rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">
                  Save Venue
                </button>
              </form>
            </section>
          )}

          <section className={`${canEditOps ? 'lg:col-span-7' : 'lg:col-span-12'} jaipur-card rounded-2xl p-5 space-y-2.5`}>
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Wedding Venues ({venues.length})</h3>
            {venues.length === 0 ? (
              <EmptyState title="No venues configured yet" />
            ) : (
              venues.map((v) => (
                <div key={v.id} className="rounded-xl border border-[#e6cab6] bg-white p-3.5 text-xs flex items-start justify-between gap-3">
                  <div className="space-y-0.5">
                    <p className="font-bold text-sm text-[#3b1521]">{v.name} ({v.venue_type})</p>
                    <p className="text-[#7c5647]">{v.address || 'Address not set'} · Capacity: <strong>{v.capacity}</strong></p>
                    {v.accessibility_info && <p className="text-[#0f766e]">Accessibility: {v.accessibility_info}</p>}
                  </div>
                  {canEditOps && (
                    <button
                      type="button"
                      onClick={async () => {
                        await deleteVenueV1(weddingId, v.id)
                        await load()
                      }}
                      className="rounded-lg border border-red-200 text-red-700 px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                    >
                      Remove
                    </button>
                  )}
                </div>
              ))
            )}
          </section>
        </div>
      )}

      {/* TAB 3: FAMILIES & CSV GUEST IMPORT */}
      {tab === 'families_csv' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <section className="jaipur-card rounded-2xl p-5 space-y-3">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Family / Household Groups ({families.length})</h3>
            {canImportGuests && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault()
                  setError(null)
                  try {
                    await createFamilyGroupV1(weddingId, familyForm)
                    setMessage(`Family group ${familyForm.code.toUpperCase()} added.`)
                    setFamilyForm({ code: '', family_name: '', representative_name: '', seating_preference_note: '' })
                    await load()
                  } catch (err) {
                    setError(err.message)
                  }
                }}
                className="grid grid-cols-2 gap-2 text-xs"
              >
                <input required placeholder="Code (e.g. FAM-02)" value={familyForm.code} onChange={(e) => setFamilyForm({ ...familyForm, code: e.target.value.toUpperCase() })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2 font-mono uppercase" />
                <input required placeholder="Family Name" value={familyForm.family_name} onChange={(e) => setFamilyForm({ ...familyForm, family_name: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <input placeholder="Representative Name" value={familyForm.representative_name} onChange={(e) => setFamilyForm({ ...familyForm, representative_name: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <input placeholder="Seating Note" value={familyForm.seating_preference_note} onChange={(e) => setFamilyForm({ ...familyForm, seating_preference_note: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <button type="submit" className="col-span-2 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">
                  Create Family Group
                </button>
              </form>
            )}
            <div className="space-y-1.5">
              {families.map((f) => (
                <div key={f.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex justify-between">
                  <span><strong className="font-mono text-[#9f1d45]">{f.code}</strong> · {f.family_name}</span>
                  <span className="text-[#7c5647]">{f.member_count} guest(s)</span>
                </div>
              ))}
            </div>
          </section>

          {canImportGuests && (
            <section className="jaipur-card rounded-2xl p-5 space-y-3">
              <h3 className="font-royal text-lg font-bold text-[#7a1837] flex items-center gap-2">
                <Upload className="h-4 w-4 text-[#9f1d45]" /> Bulk CSV Guest Import ({guestsData.total} active)
              </h3>
              <textarea
                rows={4}
                value={csvText}
                onChange={(e) => setCsvText(e.target.value)}
                className="w-full rounded-xl border border-[#dfbda7] bg-white p-3 text-xs font-mono"
              />
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    setError(null)
                    try {
                      setCsvPreview(await importGuestsCsvV1(weddingId, csvText, true))
                    } catch (err) {
                      setError(err.message)
                    }
                  }}
                  className="rounded-xl border border-[#dfbda7] bg-white px-4 py-2 text-xs font-bold text-[#7a1837] cursor-pointer"
                >
                  Validate &amp; Preview CSV
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    setError(null)
                    try {
                      const res = await importGuestsCsvV1(weddingId, csvText, false)
                      setMessage(`Imported ${res.imported_count} guest(s) successfully.`)
                      setCsvPreview(null)
                      await load()
                    } catch (err) {
                      setError(err.message)
                    }
                  }}
                  className="rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-4 py-2 text-xs font-bold text-white cursor-pointer"
                >
                  Commit Guest Import
                </button>
              </div>
              {csvPreview && (
                <div className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-3 text-xs space-y-1">
                  <p>Valid rows: <strong>{csvPreview.valid_count}</strong> · Errors: <strong>{(csvPreview.errors || []).length}</strong></p>
                  {(csvPreview.errors || []).slice(0, 3).map((er, i) => (
                    <p key={i} className="text-red-700">{er}</p>
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
      )}

      {/* TAB 4: VENDORS */}
      {tab === 'vendors' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {canEditOps && (
            <section className="lg:col-span-5 jaipur-card rounded-2xl p-5 space-y-3">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">Add Wedding Vendor</h3>
              <form
                onSubmit={async (e) => {
                  e.preventDefault()
                  setError(null)
                  try {
                    await createVendorV1(weddingId, {
                      ...vendorForm,
                      agreed_amount_inr: Number(vendorForm.agreed_amount_inr),
                      advance_amount_inr: Number(vendorForm.advance_amount_inr),
                    })
                    setMessage(`Added vendor "${vendorForm.name}".`)
                    setVendorForm({ name: '', category: 'caterer', contact_person: '', phone: '', agreed_amount_inr: 0, advance_amount_inr: 0, booking_status: 'booked' })
                    await load()
                  } catch (err) {
                    setError(err.message)
                  }
                }}
                className="grid grid-cols-2 gap-2 text-xs"
              >
                <input required placeholder="Vendor Name" value={vendorForm.name} onChange={(e) => setVendorForm({ ...vendorForm, name: e.target.value })} className="col-span-2 rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <select value={vendorForm.category} onChange={(e) => setVendorForm({ ...vendorForm, category: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2">
                  <option value="caterer">Caterer</option>
                  <option value="decorator">Decorator</option>
                  <option value="photographer">Photographer</option>
                  <option value="dj_entertainment">DJ / Entertainment</option>
                  <option value="florist">Florist</option>
                  <option value="transport">Transport</option>
                </select>
                <select value={vendorForm.booking_status} onChange={(e) => setVendorForm({ ...vendorForm, booking_status: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2">
                  <option value="shortlisted">Shortlisted</option>
                  <option value="booked">Booked</option>
                  <option value="completed">Completed</option>
                </select>
                <input placeholder="Contact Person" value={vendorForm.contact_person} onChange={(e) => setVendorForm({ ...vendorForm, contact_person: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <input placeholder="Phone" value={vendorForm.phone} onChange={(e) => setVendorForm({ ...vendorForm, phone: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <input type="number" min={0} placeholder="Agreed ₹" value={vendorForm.agreed_amount_inr} onChange={(e) => setVendorForm({ ...vendorForm, agreed_amount_inr: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <input type="number" min={0} placeholder="Advance ₹" value={vendorForm.advance_amount_inr} onChange={(e) => setVendorForm({ ...vendorForm, advance_amount_inr: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                <button type="submit" className="col-span-2 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">
                  Save Vendor
                </button>
              </form>
            </section>
          )}

          <section className={`${canEditOps ? 'lg:col-span-7' : 'lg:col-span-12'} jaipur-card rounded-2xl p-5 space-y-2.5`}>
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Wedding Vendors ({vendors.length})</h3>
            {vendors.length === 0 ? (
              <EmptyState title="No vendors recorded yet" />
            ) : (
              vendors.map((v) => (
                <div key={v.id} className="rounded-xl border border-[#e6cab6] bg-white p-3.5 text-xs flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-bold text-sm text-[#3b1521]">{v.name} <span className="text-[#7c5647] font-normal">({v.category})</span></p>
                    <p className="text-[#7c5647]">{v.contact_person} {v.phone ? `· ${v.phone}` : ''}</p>
                    {canSeeFinancials && typeof v.agreed_amount_inr === 'number' && (
                      <p className="text-[#5a2b20] font-semibold mt-0.5">
                        Agreed: {formatINR(v.agreed_amount_inr)} · Advance: {formatINR(v.advance_amount_inr)} · Due: {formatINR(v.remaining_amount_inr)}
                      </p>
                    )}
                  </div>
                  <StatusPill value={v.booking_status} />
                </div>
              ))
            )}
          </section>
        </div>
      )}

      {/* TAB 5: BUDGET & EXPENSES (RESTRICTED FROM EMPLOYEES & GUESTS) */}
      {tab === 'budget' && canSeeFinancials && budgetData && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <KpiCard label="Planned Budget" value={formatINR(budgetData.budget.total_planned_budget_inr)} />
            <KpiCard label="Actual Spent" value={formatINR(budgetData.budget.total_actual_inr)} accent={budgetData.budget.over_budget ? 'amber' : 'teal'} />
            <KpiCard label="Paid Advance" value={formatINR(budgetData.budget.total_paid_inr)} accent="indigo" />
            <KpiCard label="Remaining" value={formatINR(budgetData.budget.remaining_budget_inr)} sub={budgetData.budget.over_budget ? 'OVER BUDGET WARNING' : 'Within plan'} accent={budgetData.budget.over_budget ? 'amber' : 'teal'} />
          </div>

          {canEditOps && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <section className="jaipur-card rounded-2xl p-4 space-y-2.5">
                <h3 className="font-royal text-lg font-bold text-[#7a1837]">Set Planned Budget (INR)</h3>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault()
                    await upsertBudgetV1(weddingId, { total_planned_budget_inr: Number(budgetPlanInput), currency: 'INR' })
                    setMessage('Planned budget saved.')
                    await load()
                  }}
                  className="flex gap-2 text-xs"
                >
                  <input type="number" min={0} required value={budgetPlanInput} onChange={(e) => setBudgetPlanInput(e.target.value)} className="flex-1 rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <button type="submit" className="rounded-xl bg-[#9f1d45] px-4 py-2 font-bold text-white cursor-pointer">Update Budget</button>
                </form>
              </section>

              <section className="jaipur-card rounded-2xl p-4 space-y-2.5">
                <h3 className="font-royal text-lg font-bold text-[#7a1837]">Record Expense Item</h3>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault()
                    await addBudgetItemV1(weddingId, {
                      ...expenseForm,
                      planned_amount_inr: Number(expenseForm.planned_amount_inr),
                      actual_amount_inr: Number(expenseForm.actual_amount_inr),
                      advance_paid_inr: Number(expenseForm.advance_paid_inr),
                    })
                    setMessage(`Recorded expense "${expenseForm.title}".`)
                    setExpenseForm({ category: 'caterer', title: '', planned_amount_inr: 0, actual_amount_inr: 0, advance_paid_inr: 0 })
                    await load()
                  }}
                  className="grid grid-cols-2 gap-2 text-xs"
                >
                  <input required placeholder="Expense Title" value={expenseForm.title} onChange={(e) => setExpenseForm({ ...expenseForm, title: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <input placeholder="Category" value={expenseForm.category} onChange={(e) => setExpenseForm({ ...expenseForm, category: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <input type="number" min={0} placeholder="Actual ₹" value={expenseForm.actual_amount_inr} onChange={(e) => setExpenseForm({ ...expenseForm, actual_amount_inr: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <input type="number" min={0} placeholder="Advance Paid ₹" value={expenseForm.advance_paid_inr} onChange={(e) => setExpenseForm({ ...expenseForm, advance_paid_inr: e.target.value })} className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2" />
                  <button type="submit" className="col-span-2 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer">Add Expense</button>
                </form>
              </section>
            </div>
          )}

          <section className="jaipur-card rounded-2xl p-4 space-y-2">
            <h3 className="font-royal text-lg font-bold text-[#7a1837]">Expense Breakdown</h3>
            {(budgetData.items || []).map((it) => (
              <div key={it.id} className="rounded-xl border border-[#e6cab6] bg-white px-3 py-2 text-xs flex justify-between">
                <span><strong>{it.title}</strong> ({it.category})</span>
                <span className="font-semibold text-[#7a1837]">Actual: {formatINR(it.actual_amount_inr)} · Paid: {formatINR(it.advance_paid_inr)}</span>
              </div>
            ))}
          </section>
        </div>
      )}

      {/* TAB 6: CONFLICT CALENDAR */}
      {tab === 'calendar' && calendarData && (
        <section className="jaipur-card rounded-2xl p-5 space-y-3">
          <h3 className="font-royal text-lg font-bold text-[#7a1837]">Wedding Schedule &amp; Conflict Detector</h3>
          {(calendarData.conflicts || []).map((c, idx) => (
            <div key={idx} className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-xs text-red-900 flex items-center gap-2 font-semibold">
              <AlertTriangle className="h-4 w-4 text-red-600 shrink-0" />
              {c.message}
            </div>
          ))}
          <div className="space-y-2">
            {(calendarData.functions || []).map((fn) => (
              <div key={fn.id} className="rounded-xl border border-[#e6cab6] bg-white p-3 text-xs flex justify-between">
                <div>
                  <strong>{fn.name}</strong> ({fn.event_date} · {fn.start_time}–{fn.end_time})
                  <p className="text-[#7c5647]">{fn.venue} · Expected: {fn.expected_attendance} guests</p>
                </div>
                <StatusPill value={fn.status} />
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
