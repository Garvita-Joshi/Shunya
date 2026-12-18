/**
 * Authenticated API client for the Shunya RBAC Wedding Management Platform.
 */

const TOKEN_KEY = 'shunya_platform_jwt_v1'

export function getStoredToken() {
  try {
    return window.localStorage.getItem(TOKEN_KEY) || ''
  } catch {
    return ''
  }
}

export function setStoredToken(token) {
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token)
    else window.localStorage.removeItem(TOKEN_KEY)
  } catch {
    // ignore storage errors
  }
}

async function apiRequest(path, { method = 'GET', body = null, auth = true } = {}) {
  const headers = {}
  if (body !== null) headers['Content-Type'] = 'application/json'
  if (auth) {
    const token = getStoredToken()
    if (token) headers.Authorization = `Bearer ${token}`
  }

  const res = await fetch(path, {
    method,
    headers,
    body: body !== null ? JSON.stringify(body) : undefined,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const err = new Error(data.detail || `Request failed (${res.status})`)
    err.status = res.status
    throw err
  }
  return data
}

// Auth
export const fetchDemoAccounts = () => apiRequest('/api/platform/auth/demo-accounts', { auth: false })
export const loginUser = (email, password) =>
  apiRequest('/api/platform/auth/login', { method: 'POST', body: { email, password }, auth: false })
export const registerUser = (payload) =>
  apiRequest('/api/platform/auth/register', { method: 'POST', body: payload, auth: false })
export const fetchCurrentUser = () => apiRequest('/api/platform/auth/me')

// Admin
export const fetchAdminOverview = () => apiRequest('/api/platform/admin/overview')
export const adminCreateUser = (payload) =>
  apiRequest('/api/platform/admin/users', { method: 'POST', body: payload })
export const adminUpdateUser = (userId, payload) =>
  apiRequest(`/api/platform/admin/users/${userId}`, { method: 'PATCH', body: payload })
export const adminCreateOrg = (payload) =>
  apiRequest('/api/platform/admin/organisations', { method: 'POST', body: payload })
export const adminUpdateSettings = (settings) =>
  apiRequest('/api/platform/admin/settings', { method: 'PATCH', body: { settings } })

// Organisation
export const fetchOrgOverview = (orgId = null) =>
  apiRequest(orgId ? `/api/platform/org/overview?org_id=${orgId}` : '/api/platform/org/overview')
export const fetchOrgCalendar = (orgId = null) =>
  apiRequest(orgId ? `/api/platform/org/calendar?org_id=${orgId}` : '/api/platform/org/calendar')
export const orgCreateWedding = (payload) =>
  apiRequest('/api/platform/org/weddings', { method: 'POST', body: payload })
export const orgUpdateWedding = (weddingId, payload) =>
  apiRequest(`/api/platform/org/weddings/${weddingId}`, { method: 'PATCH', body: payload })
export const orgAddFunction = (weddingId, payload) =>
  apiRequest(`/api/platform/org/weddings/${weddingId}/functions`, { method: 'POST', body: payload })
export const orgCreateEmployee = (payload) =>
  apiRequest('/api/platform/org/employees', { method: 'POST', body: payload })
export const orgCreateAssignment = (payload) =>
  apiRequest('/api/platform/org/assignments', { method: 'POST', body: payload })
export const orgDeleteAssignment = (assignmentId) =>
  apiRequest(`/api/platform/org/assignments/${assignmentId}`, { method: 'DELETE' })

// Employee
export const fetchEmployeeDashboard = () => apiRequest('/api/platform/employee/dashboard')
export const employeeUpdateAssignment = (assignmentId, status) =>
  apiRequest(`/api/platform/employee/assignments/${assignmentId}`, {
    method: 'PATCH',
    body: { status },
  })

// Couple (Bride / Groom)
export const fetchCoupleWedding = (weddingId = null) =>
  apiRequest(weddingId ? `/api/platform/couple/wedding?wedding_id=${weddingId}` : '/api/platform/couple/wedding')
export const coupleAddGuest = (weddingId, payload) =>
  apiRequest(`/api/platform/couple/wedding/${weddingId}/guests`, { method: 'POST', body: payload })
export const coupleUpdateGuest = (weddingId, guestId, payload) =>
  apiRequest(`/api/platform/couple/wedding/${weddingId}/guests/${guestId}`, { method: 'PATCH', body: payload })
export const coupleDeleteGuest = (weddingId, guestId) =>
  apiRequest(`/api/platform/couple/wedding/${weddingId}/guests/${guestId}`, { method: 'DELETE' })

// Shared Wedding Seating & Solver
export const fetchWeddingSeating = (weddingId) =>
  apiRequest(`/api/platform/weddings/${weddingId}/seating`)
export const solveWeddingSeating = (weddingId, { mode = 'weighted', timeLimitSeconds = 6.0 } = {}) =>
  apiRequest(`/api/platform/weddings/${weddingId}/solve`, {
    method: 'POST',
    body: { mode, time_limit_seconds: timeLimitSeconds },
  })

// Guest (Relative)
export const fetchGuestDashboard = () => apiRequest('/api/platform/guest/dashboard')
export const guestUpdateRsvp = (weddingId, rsvpStatus) =>
  apiRequest(`/api/platform/guest/rsvp/${weddingId}`, {
    method: 'PATCH',
    body: { rsvp_status: rsvpStatus },
  })

// Customer Support
export const fetchSupportTickets = () => apiRequest('/api/platform/support/tickets')
export const createSupportTicket = (payload) =>
  apiRequest('/api/platform/support/tickets', { method: 'POST', body: payload })
export const replySupportTicket = (ticketId, message) =>
  apiRequest(`/api/platform/support/tickets/${ticketId}/messages`, {
    method: 'POST',
    body: { message },
  })
export const updateSupportTicketStatus = (ticketId, status, assignedEmployeeId = null) =>
  apiRequest(`/api/platform/support/tickets/${ticketId}/status`, {
    method: 'PATCH',
    body: { status, assigned_employee_id: assignedEmployeeId },
  })

// Notifications
export const fetchNotifications = () => apiRequest('/api/platform/notifications')
export const markNotificationRead = (notificationId) =>
  apiRequest(`/api/platform/notifications/${notificationId}/read`, { method: 'PATCH' })
export const markAllNotificationsRead = () =>
  apiRequest('/api/platform/notifications/read-all', { method: 'POST' })
