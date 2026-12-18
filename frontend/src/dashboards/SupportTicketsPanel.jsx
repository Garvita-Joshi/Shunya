import { useCallback, useEffect, useState } from 'react'
import { LifeBuoy, MessageSquare, Plus, RefreshCw, Send } from 'lucide-react'
import {
  addSupportTicketMessageV1,
  createSupportTicketV1,
  fetchSupportMetaV1,
  fetchSupportTicketDetailV1,
  fetchSupportTicketsV1,
  updateSupportTicketV1,
} from '../auth/authV1Api'
import { EmptyState, FeedbackBanners, LoadingCard, StatusPill } from './DashboardUI'

const CATEGORIES = [
  { value: 'seating', label: 'Seating' },
  { value: 'food_catering', label: 'Food & Catering' },
  { value: 'vendors', label: 'Vendors' },
  { value: 'schedule', label: 'Schedule' },
  { value: 'venue', label: 'Venue' },
  { value: 'invitation', label: 'Invitation' },
  { value: 'general', label: 'General' },
]

export default function SupportTicketsPanel({ onActivity }) {
  const [meta, setMeta] = useState({ weddings: [], assignable_employees: [], can_assign: false, can_update_status: false })
  const [tickets, setTickets] = useState([])
  const [selectedTicket, setSelectedTicket] = useState(null)
  const [statusFilter, setStatusFilter] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)

  const [form, setForm] = useState({
    wedding_id: '',
    category: 'seating',
    priority: 'medium',
    subject: '',
    description: '',
  })
  const [replyText, setReplyText] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [m, list] = await Promise.all([
        fetchSupportMetaV1(),
        fetchSupportTicketsV1({ status: statusFilter, category: categoryFilter }),
      ])
      setMeta(m)
      setTickets(list.tickets || [])
      setForm((prev) => ({
        ...prev,
        wedding_id: prev.wedding_id || String(m.weddings?.[0]?.id || ''),
      }))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [statusFilter, categoryFilter])

  const openTicket = useCallback(async (ticketId) => {
    try {
      const res = await fetchSupportTicketDetailV1(ticketId)
      setSelectedTicket(res.ticket)
    } catch (err) {
      setError(err.message)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const handleCreate = async (e) => {
    e.preventDefault()
    if (!form.wedding_id) return
    setError(null)
    try {
      const res = await createSupportTicketV1({
        wedding_id: Number(form.wedding_id),
        category: form.category,
        priority: form.priority,
        subject: form.subject,
        description: form.description,
      })
      setMessage(`Support ticket ${res.ticket.ticket_code} created.`)
      setForm({ ...form, subject: '', description: '' })
      setSelectedTicket(res.ticket)
      await load()
      if (onActivity) onActivity()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleReply = async (e) => {
    e.preventDefault()
    if (!selectedTicket || !replyText.trim()) return
    setError(null)
    try {
      await addSupportTicketMessageV1(selectedTicket.id, replyText)
      setReplyText('')
      await openTicket(selectedTicket.id)
      if (onActivity) onActivity()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleUpdate = async (patch) => {
    if (!selectedTicket) return
    setError(null)
    try {
      const res = await updateSupportTicketV1(selectedTicket.id, patch)
      setSelectedTicket(res.ticket)
      setMessage(`Ticket ${res.ticket.ticket_code} updated.`)
      await load()
      if (onActivity) onActivity()
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading && !tickets.length && !meta.weddings.length) {
    return <LoadingCard text="Loading Support Center..." />
  }

  return (
    <div className="space-y-4">
      <FeedbackBanners
        error={error}
        message={message}
        onClearError={() => setError(null)}
        onClearMessage={() => setMessage(null)}
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Left: Raise Ticket + Filterable List */}
        <div className="lg:col-span-5 space-y-4">
          {meta.weddings.length > 0 && (
            <section className="jaipur-card rounded-2xl p-4 space-y-2.5">
              <h3 className="font-royal text-lg font-bold text-[#7a1837] flex items-center gap-2">
                <LifeBuoy className="h-4 w-4 text-[#9f1d45]" /> Raise Support Ticket
              </h3>
              <form onSubmit={handleCreate} className="space-y-2 text-xs">
                <select
                  required
                  value={form.wedding_id}
                  onChange={(e) => setForm({ ...form, wedding_id: e.target.value })}
                  className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                >
                  {meta.weddings.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.title}
                    </option>
                  ))}
                </select>
                <div className="grid grid-cols-2 gap-2">
                  <select
                    value={form.category}
                    onChange={(e) => setForm({ ...form, category: e.target.value })}
                    className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c.value} value={c.value}>{c.label}</option>
                    ))}
                  </select>
                  <select
                    value={form.priority}
                    onChange={(e) => setForm({ ...form, priority: e.target.value })}
                    className="rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="urgent">Urgent</option>
                  </select>
                </div>
                <input
                  required
                  placeholder="Subject (e.g. Wheelchair seat near family)"
                  value={form.subject}
                  onChange={(e) => setForm({ ...form, subject: e.target.value })}
                  className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                />
                <textarea
                  required
                  rows={2}
                  placeholder="Describe your request or concern..."
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className="w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2"
                />
                <button
                  type="submit"
                  className="w-full rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] py-2 font-bold text-white cursor-pointer"
                >
                  <Plus className="h-3.5 w-3.5 inline mr-1" /> Submit Support Ticket
                </button>
              </form>
            </section>
          )}

          <section className="jaipur-card rounded-2xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-royal text-lg font-bold text-[#7a1837]">
                Tickets ({tickets.length})
              </h3>
              <button
                type="button"
                onClick={load}
                className="rounded-lg border border-[#dfbda7] bg-white p-1.5 text-[#7a1837] cursor-pointer"
              >
                <RefreshCw className="h-3.5 w-3.5" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-xl border border-[#dfbda7] bg-white px-2.5 py-1.5"
              >
                <option value="">All Statuses</option>
                <option value="open">Open</option>
                <option value="in_progress">In Progress</option>
                <option value="resolved">Resolved</option>
              </select>
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="rounded-xl border border-[#dfbda7] bg-white px-2.5 py-1.5"
              >
                <option value="">All Categories</option>
                {CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>{c.label}</option>
                ))}
              </select>
            </div>

            {tickets.length === 0 ? (
              <EmptyState title="No support tickets found" />
            ) : (
              <div className="space-y-1.5 max-h-96 overflow-y-auto">
                {tickets.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => openTicket(t.id)}
                    className={`w-full text-left rounded-xl border p-3 text-xs transition cursor-pointer ${
                      selectedTicket?.id === t.id
                        ? 'border-[#9f1d45] bg-[#fdf0f5]'
                        : 'border-[#e6cab6] bg-white hover:bg-[#fffaf4]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-bold text-[#9f1d45]">{t.ticket_code}</span>
                      <div className="flex gap-1">
                        <StatusPill value={t.priority} />
                        <StatusPill value={t.status} />
                      </div>
                    </div>
                    <p className="font-bold text-[#3b1521] mt-1">{t.subject}</p>
                    <p className="text-[11px] text-[#7c5647]">
                      {t.wedding_title} · {t.category.replace('_', ' ')} · By {t.creator_name}
                    </p>
                  </button>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* Right: Ticket Detail & Conversation Thread */}
        <section className="lg:col-span-7 jaipur-card rounded-2xl p-5 space-y-4">
          {!selectedTicket ? (
            <EmptyState
              title="Select a ticket to inspect conversation & controls"
              description="Click any ticket on the left to view responses, update status, or assign staff."
            />
          ) : (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#f0dfd3] pb-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold text-[#9f1d45]">{selectedTicket.ticket_code}</span>
                    <StatusPill value={selectedTicket.category} />
                    <StatusPill value={selectedTicket.priority} />
                    <StatusPill value={selectedTicket.status} />
                  </div>
                  <h3 className="font-royal text-xl font-bold text-[#7a1837] mt-1">
                    {selectedTicket.subject}
                  </h3>
                  <p className="text-xs text-[#7c5647]">
                    {selectedTicket.wedding_title} · Raised by <strong>{selectedTicket.creator_name}</strong> ({selectedTicket.creator_role})
                    {selectedTicket.assigned_employee_name && (
                      <> · Assigned to <strong>{selectedTicket.assigned_employee_name}</strong> ({selectedTicket.assigned_employee_code})</>
                    )}
                  </p>
                </div>

                {(meta.can_update_status || meta.can_assign) && (
                  <div className="flex flex-wrap gap-2 text-xs">
                    {meta.can_update_status && (
                      <select
                        value={selectedTicket.status}
                        onChange={(e) => handleUpdate({ status: e.target.value })}
                        className="rounded-xl border border-[#dfbda7] bg-white px-2.5 py-1.5 font-semibold"
                      >
                        <option value="open">Open</option>
                        <option value="in_progress">In Progress</option>
                        <option value="resolved">Resolved</option>
                      </select>
                    )}
                    {meta.can_assign && (
                      <select
                        value={selectedTicket.assigned_employee_user_id || ''}
                        onChange={(e) =>
                          e.target.value && handleUpdate({ assigned_employee_user_id: Number(e.target.value) })
                        }
                        className="rounded-xl border border-[#dfbda7] bg-white px-2.5 py-1.5 font-semibold"
                      >
                        <option value="">Assign Employee...</option>
                        {meta.assignable_employees
                          .filter((emp) => emp.organisation_id === selectedTicket.organisation_id)
                          .map((emp) => (
                            <option key={emp.user_id} value={emp.user_id}>
                              {emp.employee_code} — {emp.full_name}
                            </option>
                          ))}
                      </select>
                    )}
                  </div>
                )}
              </div>

              <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
                <p className="text-[11px] font-bold uppercase text-[#7c5647] flex items-center gap-1.5">
                  <MessageSquare className="h-3.5 w-3.5" /> Conversation History
                </p>
                {(selectedTicket.messages || []).map((m) => (
                  <div key={m.id} className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-[#7a1837]">
                        {m.sender_name} <span className="uppercase text-[10px] text-[#7c5647]">({m.sender_role})</span>
                      </span>
                      <span className="text-[10px] text-[#7c5647]">
                        {m.created_at ? new Date(m.created_at).toLocaleString() : ''}
                      </span>
                    </div>
                    <p className="text-[#3b1521]">{m.message}</p>
                  </div>
                ))}
              </div>

              <form onSubmit={handleReply} className="flex gap-2 pt-2 border-t border-[#f0dfd3]">
                <input
                  required
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  placeholder="Write a response..."
                  className="flex-1 rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                />
                <button
                  type="submit"
                  className="inline-flex items-center gap-1 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-4 py-2 text-xs font-bold text-white cursor-pointer"
                >
                  <Send className="h-3.5 w-3.5" /> Reply
                </button>
              </form>
            </>
          )}
        </section>
      </div>
    </div>
  )
}
