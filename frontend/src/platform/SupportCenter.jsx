import { useEffect, useState } from 'react'
import {
  CheckCircle2,
  Clock,
  LifeBuoy,
  MessageSquare,
  Plus,
  Send,
} from 'lucide-react'
import {
  createSupportTicket,
  fetchSupportTickets,
  replySupportTicket,
  updateSupportTicketStatus,
} from './platformApi'

const STATUS_STYLES = {
  open: 'bg-amber-100 text-amber-900 border-amber-300',
  in_progress: 'bg-sky-100 text-sky-900 border-sky-300',
  resolved: 'bg-emerald-100 text-emerald-900 border-emerald-300',
  closed: 'bg-slate-100 text-slate-700 border-slate-300',
}

const PRIORITY_STYLES = {
  high: 'bg-red-100 text-red-800 border-red-200',
  medium: 'bg-amber-50 text-amber-800 border-amber-200',
  low: 'bg-slate-100 text-slate-600 border-slate-200',
}

export default function SupportCenter({
  user,
  availableWeddings = [],
  defaultWeddingId = null,
  onNotificationsChanged,
}) {
  const [tickets, setTickets] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [replyText, setReplyText] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const [showNewForm, setShowNewForm] = useState(false)
  const [newTicket, setNewTicket] = useState({
    wedding_id: defaultWeddingId || availableWeddings[0]?.id || 1,
    category: 'seating_preference',
    subject: '',
    description: '',
    priority: 'medium',
  })

  useEffect(() => {
    if (defaultWeddingId) {
      setNewTicket((p) => ({ ...p, wedding_id: defaultWeddingId }))
    } else if (availableWeddings.length > 0 && !newTicket.wedding_id) {
      setNewTicket((p) => ({ ...p, wedding_id: availableWeddings[0].id }))
    }
  }, [defaultWeddingId, availableWeddings])

  const loadTickets = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchSupportTickets()
      const list = res.tickets || []
      setTickets(list)
      if (list.length > 0 && !selectedId) {
        setSelectedId(list[0].id)
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadTickets()
  }, [])

  const selectedTicket = tickets.find((t) => t.id === selectedId) || tickets[0] || null
  const canUpdateStatus = ['employee', 'organisation', 'admin'].includes(user?.role)

  const handleCreateTicket = async (e) => {
    e.preventDefault()
    if (!newTicket.subject.trim() || !newTicket.description.trim()) return
    setSubmitting(true)
    setError(null)
    try {
      const res = await createSupportTicket({
        ...newTicket,
        wedding_id: Number(newTicket.wedding_id),
      })
      setTickets((prev) => [res.ticket, ...prev])
      setSelectedId(res.ticket.id)
      setNewTicket((p) => ({ ...p, subject: '', description: '' }))
      setShowNewForm(false)
      if (onNotificationsChanged) onNotificationsChanged()
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  const handleReply = async (e) => {
    e.preventDefault()
    if (!selectedTicket || !replyText.trim()) return
    setSubmitting(true)
    setError(null)
    try {
      const res = await replySupportTicket(selectedTicket.id, replyText.trim())
      setTickets((prev) => prev.map((t) => (t.id === res.ticket.id ? res.ticket : t)))
      setReplyText('')
      if (onNotificationsChanged) onNotificationsChanged()
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  const handleStatusChange = async (nextStatus) => {
    if (!selectedTicket) return
    setSubmitting(true)
    setError(null)
    try {
      const res = await updateSupportTicketStatus(selectedTicket.id, nextStatus)
      setTickets((prev) => prev.map((t) => (t.id === res.ticket.id ? res.ticket : t)))
      if (onNotificationsChanged) onNotificationsChanged()
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="space-y-5">
      {/* Header Banner */}
      <div className="jaipur-card rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#0d9488] to-[#1f2a68] text-white flex items-center justify-center shadow-sm">
            <LifeBuoy className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-royal text-2xl font-bold text-[#7a1837] leading-tight">
              Customer Support &amp; Seating Concerns
            </h2>
            <p className="text-xs text-[#7c5647]">
              {user?.role === 'guest'
                ? 'Track your seating concerns and message your assigned wedding coordinator directly.'
                : user?.role === 'couple'
                  ? 'Raise seating requests and track guest concerns across your wedding.'
                  : 'Respond to assigned wedding guests, resolve concerns, and send instant status notifications.'}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setShowNewForm((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-4 py-2 text-xs font-bold text-[#fffaf2] shadow-sm hover:brightness-105 transition cursor-pointer"
        >
          <Plus className="h-3.5 w-3.5" />
          {showNewForm ? 'Close Form' : 'Raise Seating Concern'}
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-xs text-red-800">
          {error}
        </div>
      )}

      {/* New Ticket Form */}
      {showNewForm && (
        <form onSubmit={handleCreateTicket} className="jaipur-card rounded-2xl p-5 space-y-3 text-xs">
          <h3 className="text-sm font-bold text-[#7a1837]">Submit a New Seating Concern or Request</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {availableWeddings.length > 0 && (
              <div>
                <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                  Wedding
                </label>
                <select
                  value={newTicket.wedding_id}
                  onChange={(e) => setNewTicket({ ...newTicket, wedding_id: Number(e.target.value) })}
                  className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2 text-xs"
                >
                  {availableWeddings.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.title}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div>
              <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                Category
              </label>
              <select
                value={newTicket.category}
                onChange={(e) => setNewTicket({ ...newTicket, category: e.target.value })}
                className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2 text-xs"
              >
                <option value="seating_preference">Family / Table Seating Preference</option>
                <option value="accessibility">Wheelchair / Accessibility</option>
                <option value="elderly_comfort">Elderly / Heater / Draught-Free</option>
                <option value="conflict">Seating Conflict Request</option>
                <option value="seating_change">Last-Minute RSVP / Seat Change</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                Priority
              </label>
              <select
                value={newTicket.priority}
                onChange={(e) => setNewTicket({ ...newTicket, priority: e.target.value })}
                className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-2 text-xs"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High (Urgent)</option>
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
              Subject
            </label>
            <input
              type="text"
              required
              placeholder="e.g., Request to sit near heater with our cousins"
              value={newTicket.subject}
              onChange={(e) => setNewTicket({ ...newTicket, subject: e.target.value })}
              className="w-full rounded-lg border border-[#dfbfa8] bg-white px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
              Details
            </label>
            <textarea
              rows={3}
              required
              placeholder="Describe your seating request or concern..."
              value={newTicket.description}
              onChange={(e) => setNewTicket({ ...newTicket, description: e.target.value })}
              className="w-full rounded-lg border border-[#dfbfa8] bg-white px-3 py-2 text-xs"
            />
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowNewForm(false)}
              className="rounded-lg border border-[#dfbfa8] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#6c4134]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-[#9f1d45] px-4 py-1.5 text-xs font-bold text-white hover:bg-[#7a1837] disabled:opacity-50 cursor-pointer"
            >
              {submitting ? 'Submitting...' : 'Submit Concern'}
            </button>
          </div>
        </form>
      )}

      {/* Split Pane: Ticket List + Thread */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left List */}
        <div className="lg:col-span-5 jaipur-card rounded-2xl overflow-hidden flex flex-col">
          <div className="jaipur-card-header px-4 py-3 flex items-center justify-between text-xs">
            <span className="font-bold text-[#7a1837]">Tickets ({tickets.length})</span>
            <button
              type="button"
              onClick={loadTickets}
              className="text-[11px] font-semibold text-[#9f1d45] hover:underline cursor-pointer"
            >
              Refresh
            </button>
          </div>
          <div className="divide-y divide-[#efdccb] max-h-[480px] overflow-y-auto">
            {loading ? (
              <div className="p-6 text-center text-xs text-[#7c5647]">Loading support tickets...</div>
            ) : tickets.length === 0 ? (
              <div className="p-6 text-center text-xs text-[#7c5647]">
                No support concerns yet. Click <strong>Raise Seating Concern</strong> to open one.
              </div>
            ) : (
              tickets.map((t) => {
                const isSel = selectedTicket?.id === t.id
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSelectedId(t.id)}
                    className={`w-full text-left px-4 py-3.5 transition cursor-pointer ${
                      isSel ? 'bg-[#fdf0f5]/90 border-l-4 border-[#9f1d45]' : 'hover:bg-[#fff8f1]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="font-mono text-[10px] font-bold text-[#8a5a48]">#{t.id}</span>
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[9px] font-bold uppercase ${
                            PRIORITY_STYLES[t.priority] || PRIORITY_STYLES.medium
                          }`}
                        >
                          {t.priority}
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[9px] font-bold uppercase ${
                            STATUS_STYLES[t.status] || STATUS_STYLES.open
                          }`}
                        >
                          {t.status.replace('_', ' ')}
                        </span>
                      </div>
                    </div>
                    <div className="text-xs font-bold text-[#3b1521] line-clamp-1">{t.subject}</div>
                    <div className="mt-1 text-[11px] text-[#7c5647] flex flex-wrap items-center justify-between gap-1">
                      <span>{t.wedding_title}</span>
                      <span className="font-medium text-[#9f1d45]">{t.guest_name}</span>
                    </div>
                  </button>
                )
              })
            )}
          </div>
        </div>

        {/* Right Detail + Chat Thread */}
        <div className="lg:col-span-7 jaipur-card rounded-2xl overflow-hidden flex flex-col">
          {!selectedTicket ? (
            <div className="p-10 text-center text-xs text-[#7c5647] flex flex-col items-center gap-2">
              <MessageSquare className="h-8 w-8 text-[#cfa38a]" />
              Select a ticket on the left to view conversation history and status updates.
            </div>
          ) : (
            <>
              <div className="jaipur-card-header px-5 py-4 space-y-2">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 text-[11px] text-[#7c5647]">
                      <span className="font-mono font-bold text-[#9f1d45]">Ticket #{selectedTicket.id}</span>
                      <span>&middot;</span>
                      <span>{selectedTicket.wedding_title}</span>
                      {selectedTicket.guest_id && (
                        <>
                          <span>&middot;</span>
                          <span className="font-mono">Guest #{selectedTicket.guest_id}</span>
                        </>
                      )}
                    </div>
                    <h3 className="text-sm font-bold text-[#3b1521] mt-0.5">{selectedTicket.subject}</h3>
                    <div className="text-[11px] text-[#6e525b] mt-0.5">
                      Raised by <strong>{selectedTicket.guest_name}</strong> ({selectedTicket.guest_role}) · Assigned Coordinator:{' '}
                      <strong className="text-[#0f766e]">
                        {selectedTicket.assigned_employee_name || 'Unassigned'}
                      </strong>
                    </div>
                  </div>

                  {canUpdateStatus ? (
                    <div className="flex items-center gap-1.5">
                      {['open', 'in_progress', 'resolved', 'closed'].map((st) => (
                        <button
                          key={st}
                          type="button"
                          disabled={submitting || selectedTicket.status === st}
                          onClick={() => handleStatusChange(st)}
                          className={`rounded-lg border px-2.5 py-1 text-[10px] font-bold uppercase transition cursor-pointer ${
                            selectedTicket.status === st
                              ? 'bg-[#9f1d45] text-white border-[#9f1d45]'
                              : 'bg-white text-[#5c2635] border-[#dfbfa8] hover:bg-[#fdf0f5]'
                          }`}
                        >
                          {st.replace('_', ' ')}
                        </button>
                      ))}
                    </div>
                  ) : (
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 text-[10px] font-bold uppercase ${
                        STATUS_STYLES[selectedTicket.status] || STATUS_STYLES.open
                      }`}
                    >
                      {selectedTicket.status === 'resolved' ? (
                        <CheckCircle2 className="h-3 w-3" />
                      ) : (
                        <Clock className="h-3 w-3" />
                      )}
                      {selectedTicket.status.replace('_', ' ')}
                    </span>
                  )}
                </div>
              </div>

              {/* Message Thread */}
              <div className="p-4 space-y-3 max-h-[340px] overflow-y-auto bg-[#fffaf4]/60 flex-1">
                {(selectedTicket.messages || []).map((m) => {
                  const isMine = m.sender_user_id === user?.id
                  return (
                    <div
                      key={m.id}
                      className={`flex flex-col ${isMine ? 'items-end' : 'items-start'}`}
                    >
                      <div className="text-[10px] text-[#8a5a48] mb-0.5 px-1">
                        <strong>{m.sender_name}</strong> ({m.sender_role})
                      </div>
                      <div
                        className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed shadow-2xs ${
                          isMine
                            ? 'bg-gradient-to-r from-[#9f1d45] to-[#be315a] text-[#fffaf2]'
                            : 'bg-white border border-[#e6cbb8] text-[#3b1521]'
                        }`}
                      >
                        {m.message}
                      </div>
                    </div>
                  )
                })}
              </div>

              {/* Reply Input */}
              <form
                onSubmit={handleReply}
                className="border-t border-[#efdccb] bg-white/90 px-4 py-3 flex items-center gap-2"
              >
                <input
                  type="text"
                  placeholder="Write a message or update..."
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  className="flex-1 rounded-xl border border-[#dfbfa8] bg-[#fffaf4] px-3 py-2 text-xs text-[#3b1521] focus:border-[#9f1d45] focus:bg-white focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={submitting || !replyText.trim()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#9f1d45] px-4 py-2 text-xs font-bold text-white hover:bg-[#7a1837] disabled:opacity-50 transition cursor-pointer"
                >
                  <Send className="h-3.5 w-3.5" /> Send
                </button>
              </form>
            </>
          )}
        </div>
      </div>
    </section>
  )
}
