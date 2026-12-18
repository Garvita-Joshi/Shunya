/** Shared Jaipur-themed UI primitives for Phase D Role Dashboards. */

import { AlertTriangle, CheckCircle2, Loader2, X } from 'lucide-react'

export function KpiCard({ label, value, sub, accent = 'burgundy' }) {
  const accentMap = {
    burgundy: 'text-[#7a1837] border-[#e6cab6]',
    teal: 'text-[#0f766e] border-[#bfe3dd]',
    amber: 'text-[#b45309] border-[#f0d3a5]',
    indigo: 'text-[#1f2a68] border-[#c8cfe8]',
  }
  return (
    <div className={`jaipur-card rounded-xl p-4 border ${accentMap[accent] || accentMap.burgundy}`}>
      <p className="text-[11px] font-semibold text-[#7c5647] uppercase tracking-wide">{label}</p>
      <p className={`font-royal text-2xl font-bold mt-1 ${(accentMap[accent] || '').split(' ')[0]}`}>
        {value}
      </p>
      {sub && <p className="text-[11px] text-[#7c5647] mt-0.5">{sub}</p>}
    </div>
  )
}

export function StatusPill({ value }) {
  const norm = String(value || '').toLowerCase()
  const styles = {
    approved: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    completed: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    resolved: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    confirmed: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    applied: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    accepted: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    ongoing: 'bg-amber-50 text-amber-800 border-amber-200',
    in_progress: 'bg-amber-50 text-amber-800 border-amber-200',
    pending_approval: 'bg-amber-50 text-amber-900 border-amber-300',
    pending: 'bg-amber-50 text-amber-800 border-amber-200',
    upcoming: 'bg-sky-50 text-sky-800 border-sky-200',
    scheduled: 'bg-sky-50 text-sky-800 border-sky-200',
    open: 'bg-rose-50 text-rose-800 border-rose-200',
    urgent: 'bg-red-100 text-red-900 border-red-300',
    high: 'bg-orange-50 text-orange-800 border-orange-200',
    rejected: 'bg-red-50 text-red-800 border-red-200',
    suspended: 'bg-red-50 text-red-800 border-red-200',
    revoked: 'bg-red-50 text-red-800 border-red-200',
    declined: 'bg-red-50 text-red-800 border-red-200',
  }
  const cls = styles[norm] || 'bg-[#fdf0f5] text-[#9f1d45] border-[#e5a3ba]'
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-bold uppercase ${cls}`}>
      {String(value || '—').replaceAll('_', ' ')}
    </span>
  )
}

export function SubTabBar({ tabs, active, onChange }) {
  return (
    <div className="flex flex-wrap gap-1.5 rounded-2xl border border-[#dfbda7] bg-[#f7e7da]/75 p-1.5">
      {tabs.map((tab) => {
        const Icon = tab.icon
        const isActive = active === tab.id
        return (
          <button
            key={tab.id}
            type="button"
            onClick={() => onChange(tab.id)}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition cursor-pointer ${
              isActive
                ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                : 'text-[#6c4134] hover:bg-white/70 hover:text-[#7a1837]'
            }`}
          >
            {Icon && <Icon className="h-3.5 w-3.5" />}
            {tab.label}
            {typeof tab.badge === 'number' && tab.badge > 0 && (
              <span
                className={`rounded-full px-1.5 py-0.2 text-[10px] font-bold ${
                  isActive ? 'bg-white/25 text-white' : 'bg-[#9f1d45] text-white'
                }`}
              >
                {tab.badge}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}

export function FeedbackBanners({ error, message, onClearError, onClearMessage }) {
  return (
    <>
      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-xs text-red-800 flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2 font-medium">
            <AlertTriangle className="h-4 w-4 text-red-600 shrink-0" />
            {error}
          </span>
          {onClearError && (
            <button type="button" onClick={onClearError} className="text-red-700 hover:text-red-950 cursor-pointer">
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      )}
      {message && (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-950 flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2 font-medium">
            <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
            {message}
          </span>
          {onClearMessage && (
            <button type="button" onClick={onClearMessage} className="text-emerald-700 hover:text-emerald-950 cursor-pointer">
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      )}
    </>
  )
}

export function LoadingCard({ text = 'Loading workspace...' }) {
  return (
    <div className="jaipur-card rounded-2xl p-8 flex items-center justify-center gap-2.5 text-xs text-[#7c5647]">
      <Loader2 className="h-4 w-4 animate-spin text-[#9f1d45]" />
      <span>{text}</span>
    </div>
  )
}

export function EmptyState({ title, description }) {
  return (
    <div className="rounded-xl border border-dashed border-[#dfbda7] bg-[#fffaf4] p-6 text-center space-y-1">
      <p className="text-xs font-bold text-[#7a1837]">{title}</p>
      {description && <p className="text-[11px] text-[#7c5647]">{description}</p>}
    </div>
  )
}

export function ConfirmModal({ open, title, description, confirmLabel = 'Confirm', danger = false, onConfirm, onCancel }) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
      <div className="jaipur-card rounded-2xl max-w-md w-full p-5 space-y-4 shadow-xl">
        <div className="space-y-1">
          <h3 className="font-royal text-xl font-bold text-[#7a1837]">{title}</h3>
          <p className="text-xs text-[#5a2b20]">{description}</p>
        </div>
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-xl border border-[#dfbda7] bg-white px-4 py-2 text-xs font-semibold text-[#5a2b20] cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`rounded-xl px-4 py-2 text-xs font-bold text-white cursor-pointer ${
              danger ? 'bg-red-600 hover:bg-red-700' : 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a]'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}
