/**
 * Phase E Wedding Operations API Client (/api/v1/ops/*)
 */
import { apiV1Fetch, getAccessToken } from './authV1Api'

export const updateWeddingLifecycleV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/lifecycle`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })

export const fetchVenuesV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/venues`)

export const createVenueV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/venues`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })

export const deleteVenueV1 = (weddingId, venueId) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/venues/${venueId}`, { method: 'DELETE' })

export const createOpsFunctionV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/functions`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })

export const fetchFamiliesV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/families`)

export const createFamilyGroupV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/families`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })

export const fetchPaginatedGuestsV1 = (weddingId, params = {}) => {
  const qs = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') qs.set(k, String(v))
  })
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/guests${suffix}`)
}

export const importGuestsCsvV1 = (weddingId, csvText, preview = true) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/guests/import-csv`, {
    method: 'POST',
    body: JSON.stringify({ csv_text: csvText, preview }),
  })

export const inviteGuestsToFunctionV1 = (weddingId, functionId, guestProfileIds) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/functions/${functionId}/invitations`, {
    method: 'POST',
    body: JSON.stringify({ guest_profile_ids: guestProfileIds }),
  })

export const fetchGuestFunctionRsvpsV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/ops/guest/weddings/${weddingId}/function-rsvps`)

export const updateGuestFunctionRsvpV1 = (functionId, payload) =>
  apiV1Fetch(`/api/v1/ops/guest/functions/${functionId}/rsvp`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })

export const updateOpsTaskV1 = (taskId, payload) =>
  apiV1Fetch(`/api/v1/ops/tasks/${taskId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })

export const fetchVendorsV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/vendors`)

export const createVendorV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/vendors`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })

export const updateVendorV1 = (weddingId, vendorId, payload) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/vendors/${vendorId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })

export const fetchBudgetV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/budget`)

export const upsertBudgetV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/budget`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })

export const addBudgetItemV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/budget/items`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })

export const fetchWeddingCalendarOpsV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/calendar`)

export const fetchWeddingProgressV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/progress`)

export const solveOpsSeatingV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/ops/weddings/${weddingId}/seating/solve`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })

export async function downloadWeddingCsvReportV1(weddingId, reportType) {
  const token = getAccessToken()
  const res = await fetch(`/api/v1/ops/weddings/${weddingId}/reports/${reportType}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Report export failed.' }))
    throw new Error(err.detail || 'Report export failed.')
  }
  const csv = await res.text()
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `wedding_${weddingId}_${reportType}_report.csv`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
