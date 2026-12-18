/**
 * Phase C4 Production Auth & RBAC API v1 Client (/api/v1/*)
 * Uses short-lived in-memory Bearer access token + HttpOnly SameSite=Lax refresh cookie.
 */

let inMemoryAccessToken = ''
let inflightRefresh = null

export function getAccessToken() {
  return inMemoryAccessToken
}

export function setAccessToken(token) {
  inMemoryAccessToken = token || ''
}

export function clearAccessToken() {
  inMemoryAccessToken = ''
}

async function parseJsonSafe(res) {
  const text = await res.text()
  if (!text) return {}
  try {
    return JSON.parse(text)
  } catch {
    return { detail: text }
  }
}

export async function refreshAccessToken() {
  if (inflightRefresh) return inflightRefresh
  inflightRefresh = (async () => {
    const res = await fetch('/api/v1/auth/refresh', {
      method: 'POST',
      credentials: 'include',
    })
    const data = await parseJsonSafe(res)
    if (!res.ok) {
      clearAccessToken()
      throw new Error(data.detail || 'Session expired. Please sign in again.')
    }
    setAccessToken(data.access_token || '')
    return data
  })()
  try {
    return await inflightRefresh
  } finally {
    inflightRefresh = null
  }
}

export async function apiV1Fetch(path, options = {}, { retryOn401 = true, includeAuth = true } = {}) {
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  }
  if (includeAuth && inMemoryAccessToken && !headers.Authorization) {
    headers.Authorization = `Bearer ${inMemoryAccessToken}`
  }

  let res = await fetch(path, {
    ...options,
    headers,
    credentials: 'include',
  })

  if (res.status === 401 && retryOn401 && includeAuth && !path.startsWith('/api/v1/auth/')) {
    try {
      await refreshAccessToken()
      const retryHeaders = {
        ...headers,
        Authorization: `Bearer ${inMemoryAccessToken}`,
      }
      res = await fetch(path, {
        ...options,
        headers: retryHeaders,
        credentials: 'include',
      })
    } catch {
      // Fall through and return original 401 error
    }
  }

  const data = await parseJsonSafe(res)
  if (!res.ok) {
    const err = new Error(data.detail || `Request failed (${res.status})`)
    err.status = res.status
    throw err
  }
  return data
}

// --- Auth Endpoints ---

export async function loginAdmin(email, password) {
  const data = await apiV1Fetch(
    '/api/v1/auth/admin/login',
    { method: 'POST', body: JSON.stringify({ email, password }) },
    { retryOn401: false, includeAuth: false }
  )
  setAccessToken(data.access_token)
  return data
}

export async function registerOrganisation(payload) {
  return apiV1Fetch(
    '/api/v1/auth/organisation/register',
    { method: 'POST', body: JSON.stringify(payload) },
    { retryOn401: false, includeAuth: false }
  )
}

export async function loginOrganisation(email, password) {
  const data = await apiV1Fetch(
    '/api/v1/auth/organisation/login',
    { method: 'POST', body: JSON.stringify({ email, password }) },
    { retryOn401: false, includeAuth: false }
  )
  setAccessToken(data.access_token)
  return data
}

export async function loginEmployee(employeeCode, password) {
  const data = await apiV1Fetch(
    '/api/v1/auth/employee/login',
    { method: 'POST', body: JSON.stringify({ employee_code: employeeCode, password }) },
    { retryOn401: false, includeAuth: false }
  )
  setAccessToken(data.access_token)
  return data
}

export async function validateInvitationCode(accessCode) {
  return apiV1Fetch(
    '/api/v1/auth/invitations/validate',
    { method: 'POST', body: JSON.stringify({ access_code: accessCode }) },
    { retryOn401: false, includeAuth: false }
  )
}

export async function requestOtp(payload) {
  return apiV1Fetch(
    '/api/v1/auth/otp/request',
    { method: 'POST', body: JSON.stringify(payload) },
    { retryOn401: false, includeAuth: false }
  )
}

export async function fetchDevLatestOtp(destination, channel = 'sms') {
  const params = new URLSearchParams({ destination, channel })
  return apiV1Fetch(
    `/api/v1/auth/dev-otp/latest?${params.toString()}`,
    { method: 'GET' },
    { retryOn401: false, includeAuth: false }
  )
}

export async function loginWithOtp(payload) {
  const data = await apiV1Fetch(
    '/api/v1/auth/otp/login',
    { method: 'POST', body: JSON.stringify(payload) },
    { retryOn401: false, includeAuth: false }
  )
  setAccessToken(data.access_token)
  return data
}

export async function onboardCouple(payload) {
  const data = await apiV1Fetch(
    '/api/v1/auth/couple/onboard',
    { method: 'POST', body: JSON.stringify(payload) },
    { retryOn401: false, includeAuth: false }
  )
  setAccessToken(data.access_token)
  return data
}

export async function onboardGuest(payload) {
  const data = await apiV1Fetch(
    '/api/v1/auth/guest/onboard',
    { method: 'POST', body: JSON.stringify(payload) },
    { retryOn401: false, includeAuth: false }
  )
  setAccessToken(data.access_token)
  return data
}

export async function requestPasswordReset(email) {
  return apiV1Fetch(
    '/api/v1/auth/password-reset/request',
    { method: 'POST', body: JSON.stringify({ email }) },
    { retryOn401: false, includeAuth: false }
  )
}

export async function confirmPasswordReset(token, newPassword) {
  return apiV1Fetch(
    '/api/v1/auth/password-reset/confirm',
    { method: 'POST', body: JSON.stringify({ token, new_password: newPassword }) },
    { retryOn401: false, includeAuth: false }
  )
}

export async function changeOwnPassword(currentPassword, newPassword) {
  const data = await apiV1Fetch('/api/v1/auth/password/change', {
    method: 'POST',
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  })
  if (data.access_token) setAccessToken(data.access_token)
  return data
}

export async function fetchMeV1() {
  return apiV1Fetch('/api/v1/auth/me')
}

export async function logoutV1(revokeAll = false) {
  try {
    await apiV1Fetch(
      '/api/v1/auth/logout',
      { method: 'POST', body: JSON.stringify({ revoke_all: revokeAll }) },
      { retryOn401: false }
    )
  } finally {
    clearAccessToken()
  }
}

// --- Role Dashboard v1 Endpoints ---

export const fetchAdminOverviewV1 = () => apiV1Fetch('/api/v1/admin/overview')
export const updateAdminOrgV1 = (orgId, payload) =>
  apiV1Fetch(`/api/v1/admin/organisations/${orgId}`, { method: 'PATCH', body: JSON.stringify(payload) })
export const updateAdminSettingsV1 = (settings) =>
  apiV1Fetch('/api/v1/admin/settings', { method: 'PUT', body: JSON.stringify({ settings }) })
export const decideOrganisationV1 = (orgId, decision, reason = '') =>
  apiV1Fetch(`/api/v1/admin/organisations/${orgId}/decision`, {
    method: 'POST',
    body: JSON.stringify({ decision, reason: reason || null }),
  })
export const setUserStatusV1 = (userId, isActive) =>
  apiV1Fetch(`/api/v1/admin/users/${userId}/status`, {
    method: 'POST',
    body: JSON.stringify({ is_active: isActive }),
  })

export const fetchOrgStatusV1 = () => apiV1Fetch('/api/v1/org/status')
export const fetchOrgDashboardV1 = () => apiV1Fetch('/api/v1/org/dashboard')
export const fetchOrgCalendarV1 = () => apiV1Fetch('/api/v1/org/calendar')
export const fetchOrgWeddingDetailV1 = (weddingId) => apiV1Fetch(`/api/v1/org/weddings/${weddingId}`)
export const createOrgWeddingV1 = (payload) =>
  apiV1Fetch('/api/v1/org/weddings', { method: 'POST', body: JSON.stringify(payload) })
export const updateOrgWeddingV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/org/weddings/${weddingId}`, { method: 'PATCH', body: JSON.stringify(payload) })
export const deleteOrgWeddingV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/org/weddings/${weddingId}`, { method: 'DELETE' })
export const addOrgFunctionV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/org/weddings/${weddingId}/functions`, { method: 'POST', body: JSON.stringify(payload) })
export const updateOrgFunctionV1 = (weddingId, fnId, payload) =>
  apiV1Fetch(`/api/v1/org/weddings/${weddingId}/functions/${fnId}`, { method: 'PATCH', body: JSON.stringify(payload) })
export const deleteOrgFunctionV1 = (weddingId, fnId) =>
  apiV1Fetch(`/api/v1/org/weddings/${weddingId}/functions/${fnId}`, { method: 'DELETE' })
export const createOrgTaskV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/org/weddings/${weddingId}/tasks`, { method: 'POST', body: JSON.stringify(payload) })
export const updateOrgTaskV1 = (taskId, payload) =>
  apiV1Fetch(`/api/v1/org/tasks/${taskId}`, { method: 'PATCH', body: JSON.stringify(payload) })
export const fetchOrgEmployeesWorkloadV1 = () => apiV1Fetch('/api/v1/org/employees/workload')
export const fetchOrgWeddingSeatingV1 = (weddingId) => apiV1Fetch(`/api/v1/org/weddings/${weddingId}/seating`)
export const solveOrgWeddingSeatingV1 = (weddingId, solver = 'cpsat', expectedVersion = null, idempotencyKey = null) => {
  const headers = idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {}
  return apiV1Fetch(`/api/v1/org/weddings/${weddingId}/seating/solve`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ solver, time_limit_seconds: 6.0, expected_version: expectedVersion }),
  })
}
export const updateSeatingPreferenceStatusV1 = (prefId, status) =>
  apiV1Fetch(`/api/v1/org/seating-preferences/${prefId}`, {
    method: 'PATCH',
    body: JSON.stringify({ status }),
  })
export const postWeddingAnnouncementV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/org/weddings/${weddingId}/announcements`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
export const createOrgEmployeeV1 = (payload) =>
  apiV1Fetch('/api/v1/org/employees', { method: 'POST', body: JSON.stringify(payload) })
export const resetOrgEmployeePasswordV1 = (employeeUserId) =>
  apiV1Fetch(`/api/v1/org/employees/${employeeUserId}/reset-password`, { method: 'POST' })
export const setOrgEmployeeStatusV1 = (employeeUserId, isActive) =>
  apiV1Fetch(`/api/v1/org/employees/${employeeUserId}/status`, {
    method: 'POST',
    body: JSON.stringify({ is_active: isActive }),
  })
export const assignOrgEmployeeV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/org/weddings/${weddingId}/assignments`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
export const issueOrgInvitationV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/org/weddings/${weddingId}/invitations`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
export const fetchOrgInvitationsV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/org/weddings/${weddingId}/invitations`)
export const revokeOrgInvitationV1 = (invId) =>
  apiV1Fetch(`/api/v1/org/invitations/${invId}/revoke`, { method: 'POST' })
export const regenerateOrgInvitationV1 = (invId) =>
  apiV1Fetch(`/api/v1/org/invitations/${invId}/regenerate`, { method: 'POST' })

export const fetchEmployeeDashboardV1 = () => apiV1Fetch('/api/v1/employee/dashboard')
export const fetchEmployeeWeddingV1 = (weddingId) => apiV1Fetch(`/api/v1/employee/weddings/${weddingId}`)
export const fetchEmployeeTasksV1 = (status = '') =>
  apiV1Fetch(`/api/v1/employee/tasks${status ? `?status=${encodeURIComponent(status)}` : ''}`)
export const updateEmployeeTaskStatusV1 = (taskId, status) =>
  apiV1Fetch(`/api/v1/employee/tasks/${taskId}`, {
    method: 'PATCH',
    body: JSON.stringify({ status }),
  })

export const fetchCoupleDashboardV1 = () => apiV1Fetch('/api/v1/couple/dashboard')
export const fetchCoupleWeddingV1 = (weddingId) => apiV1Fetch(`/api/v1/couple/weddings/${weddingId}`)
export const fetchCoupleWorkspaceV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/couple/weddings/${weddingId}/workspace`)
export const updateCoupleWeddingProfileV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/couple/weddings/${weddingId}`, { method: 'PATCH', body: JSON.stringify(payload) })
export const addCoupleGuestProfileV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/couple/weddings/${weddingId}/guests`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
export const deleteCoupleGuestV1 = (weddingId, guestId) =>
  apiV1Fetch(`/api/v1/couple/weddings/${weddingId}/guests/${guestId}`, { method: 'DELETE' })
export const submitCoupleSeatingPreferenceV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/couple/weddings/${weddingId}/seating-preferences`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
export const issueCoupleGuestInviteV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/couple/weddings/${weddingId}/invitations/guest`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })

export const fetchGuestDashboardV1 = () => apiV1Fetch('/api/v1/guest/dashboard')
export const fetchGuestExperienceV1 = (weddingId) =>
  apiV1Fetch(`/api/v1/guest/weddings/${weddingId}/experience`)
export const updateGuestRsvpV1 = (weddingId, rsvpStatus) =>
  apiV1Fetch(`/api/v1/guest/weddings/${weddingId}/rsvp`, {
    method: 'PATCH',
    body: JSON.stringify({ rsvp_status: rsvpStatus }),
  })
export const submitGuestSeatingPreferenceV1 = (weddingId, payload) =>
  apiV1Fetch(`/api/v1/guest/weddings/${weddingId}/seating-preference`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })

// --- Support Tickets v1 ---
export const fetchSupportMetaV1 = () => apiV1Fetch('/api/v1/support/meta')
export const fetchSupportTicketsV1 = (params = {}) => {
  const qs = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') qs.set(k, String(v))
  })
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return apiV1Fetch(`/api/v1/support/tickets${suffix}`)
}
export const fetchSupportTicketDetailV1 = (ticketId) =>
  apiV1Fetch(`/api/v1/support/tickets/${ticketId}`)
export const createSupportTicketV1 = (payload) =>
  apiV1Fetch('/api/v1/support/tickets', { method: 'POST', body: JSON.stringify(payload) })
export const updateSupportTicketV1 = (ticketId, payload) =>
  apiV1Fetch(`/api/v1/support/tickets/${ticketId}`, { method: 'PATCH', body: JSON.stringify(payload) })
export const addSupportTicketMessageV1 = (ticketId, message) =>
  apiV1Fetch(`/api/v1/support/tickets/${ticketId}/messages`, {
    method: 'POST',
    body: JSON.stringify({ message }),
  })

// --- Notifications v1 ---
export const fetchNotificationsV1 = () => apiV1Fetch('/api/v1/notifications')
export const markNotificationReadV1 = (id) =>
  apiV1Fetch(`/api/v1/notifications/${id}/read`, { method: 'POST' })
export const markAllNotificationsReadV1 = () =>
  apiV1Fetch('/api/v1/notifications/read-all', { method: 'POST' })
