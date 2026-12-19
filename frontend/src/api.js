import { getAccessToken, refreshAccessToken } from './auth/authV1Api'

async function authFetch(url, options = {}, { retryOn401 = true } = {}) {
  const headers = new Headers(options.headers || {})
  const token = getAccessToken()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  let res = await fetch(url, {
    credentials: 'include',
    ...options,
    headers,
  })
  if (res.status === 401 && retryOn401) {
    try {
      const refreshed = await refreshAccessToken()
      const nextToken = refreshed?.access_token || getAccessToken()
      if (nextToken) {
        headers.set('Authorization', `Bearer ${nextToken}`)
        res = await fetch(url, {
          credentials: 'include',
          ...options,
          headers,
        })
      }
    } catch {
      // Leave original 401 response for caller error handling
    }
  }
  return res
}

const API_BASE = '/api/phase1'

export async function fetchPhase1Scenarios() {
  const res = await fetch(`${API_BASE}/scenarios`)
  if (!res.ok) throw new Error(`Failed to load Pre-Event Allocation scenarios (${res.status})`)
  return res.json()
}

export async function runGreedySolver(problem) {
  const res = await fetch(`${API_BASE}/solve/greedy`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ problem }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Greedy execution failed (${res.status})`)
  }
  return res.json()
}

export async function runCpsatSolver(problem, timeLimitSeconds = 10.0) {
  const res = await fetch(`${API_BASE}/solve/cpsat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ problem, time_limit_seconds: timeLimitSeconds }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `CP-SAT execution failed (${res.status})`)
  }
  return res.json()
}

export async function runCompareSolvers(problem, timeLimitSeconds = 10.0) {
  const res = await fetch(`${API_BASE}/compare`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ problem, time_limit_seconds: timeLimitSeconds }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Comparison failed (${res.status})`)
  }
  return res.json()
}

// ---------------------------------------------------------------------------
// Phase 2 Dynamic Reallocation API
// ---------------------------------------------------------------------------

const PHASE2_BASE = '/api/phase2'

export async function fetchPhase2Scenarios() {
  const res = await fetch(`${PHASE2_BASE}/scenarios`)
  if (!res.ok) throw new Error(`Failed to load Live-Event Reallocation scenarios (${res.status})`)
  return res.json()
}

export async function initPhase2Session({
  scenarioId = null,
  problem = null,
  initialAssignments = null,
  initialHeaterAssignments = null,
  weddingId = null,
  mode = 'lexicographic',
  timeLimitSeconds = 8.0,
}) {
  const payload = {
    mode,
    time_limit_seconds: timeLimitSeconds,
  }
  if (weddingId !== null && weddingId !== undefined) {
    payload.wedding_id = Number(weddingId)
  }
  if (problem) {
    payload.problem = problem
  } else if (scenarioId) {
    payload.scenario_id = scenarioId
  }
  if (initialAssignments && Object.keys(initialAssignments).length > 0) {
    payload.initial_assignments = initialAssignments
  }
  if (initialHeaterAssignments && initialHeaterAssignments.length > 0) {
    payload.initial_heater_assignments = initialHeaterAssignments
  }

  const res = await authFetch(`${PHASE2_BASE}/session/init`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Failed to initialise Live-Event Reallocation session (${res.status})`)
  }
  return res.json()
}

export async function applyPhase2Event(
  sessionId,
  {
    eventId,
    eventType,
    payload = {},
    mode = 'lexicographic',
    timeLimitSeconds = 8.0,
    expectedVersion = null,
    idempotencyKey = null,
  }
) {
  const effectiveKey = idempotencyKey || eventId || null
  const headers = { 'Content-Type': 'application/json' }
  if (effectiveKey) headers['Idempotency-Key'] = effectiveKey
  const res = await authFetch(`${PHASE2_BASE}/session/${sessionId}/event`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      event_id: eventId,
      event_type: eventType,
      payload,
      mode,
      time_limit_seconds: timeLimitSeconds,
      expected_version: expectedVersion,
      idempotency_key: effectiveKey,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    const detailMsg =
      typeof err.detail === 'object' && err.detail !== null
        ? err.detail.message || JSON.stringify(err.detail)
        : err.detail
    const error = new Error(detailMsg || `Failed to apply event (${res.status})`)
    error.status = res.status
    error.detailObj = err.detail
    throw error
  }
  return res.json()
}

export async function resetPhase2Session(
  sessionId,
  { mode = 'lexicographic', timeLimitSeconds = 8.0, expectedVersion = null } = {}
) {
  const res = await authFetch(`${PHASE2_BASE}/session/${sessionId}/reset`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      mode,
      time_limit_seconds: timeLimitSeconds,
      expected_version: expectedVersion,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    const detailMsg =
      typeof err.detail === 'object' && err.detail !== null
        ? err.detail.message || JSON.stringify(err.detail)
        : err.detail
    throw new Error(detailMsg || `Failed to reset session (${res.status})`)
  }
  return res.json()
}

// ---------------------------------------------------------------------------
// Custom Dataset Validation & Generation API
// ---------------------------------------------------------------------------

export async function generateCustomDataset({
  name = '',
  numGuests = 30,
  numTables = 4,
  tableCapacity = 10,
  seed = 42,
  includeRelationships = false,
}) {
  const res = await authFetch('/api/datasets/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      name,
      num_guests: Number(numGuests),
      num_tables: Number(numTables),
      table_capacity: Number(tableCapacity),
      seed: Number(seed),
      include_relationships: Boolean(includeRelationships),
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Failed to generate dataset (${res.status})`)
  }
  return res.json()
}

export async function validateCustomDataset(problem) {
  const res = await authFetch('/api/datasets/validate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ problem }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Dataset validation failed (${res.status})`)
  }
  return res.json()
}

// ---------------------------------------------------------------------------
// Phase 4A — Social Relationship Graph & WHY / Counterfactual Explanation API
// ---------------------------------------------------------------------------

export async function fetchRelationshipTypes() {
  const res = await fetch('/api/relationships/types')
  if (!res.ok) throw new Error(`Failed to fetch relationship types (${res.status})`)
  return res.json()
}

export async function fetchRelationshipGraph(problem, assignments = null) {
  const res = await authFetch('/api/relationships/graph', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ problem, assignments }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Failed to inspect relationship graph (${res.status})`)
  }
  return res.json()
}

export async function seedDemoRelationships(problem, seed = 42) {
  const res = await authFetch('/api/relationships/demo-seed', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ problem, seed }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Failed to seed demo relationships (${res.status})`)
  }
  return res.json()
}

export async function fetchGuestExplanation({
  problem,
  assignments,
  guestId,
  solverName = 'CP-SAT',
  solverStatus = 'OPTIMAL',
  includeRelocation = true,
  mode = 'lexicographic',
  timeLimitSeconds = 3.0,
  heaterAssignments = [],
}) {
  const res = await authFetch('/api/explain/guest', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      problem,
      assignments: assignments || {},
      guest_id: Number(guestId),
      solver_name: solverName,
      solver_status: solverStatus || 'UNKNOWN',
      include_relocation: includeRelocation,
      mode,
      time_limit_seconds: timeLimitSeconds,
      heater_assignments: heaterAssignments || [],
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Failed to explain guest seat (${res.status})`)
  }
  return res.json()
}

export async function fetchAlternativeExplanation({
  problem,
  assignments,
  guestId,
  targetTableId,
  mode = 'weighted',
  timeLimitSeconds = 3.0,
  baselineSolverStatus = 'OPTIMAL',
}) {
  const res = await authFetch('/api/explain/alternative', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      problem,
      assignments: assignments || {},
      guest_id: Number(guestId),
      target_table_id: Number(targetTableId),
      mode,
      time_limit_seconds: timeLimitSeconds,
      baseline_solver_status: baselineSolverStatus || 'OPTIMAL',
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Failed to run counterfactual simulation (${res.status})`)
  }
  return res.json()
}

// ---------------------------------------------------------------------------
// Generalised Event Platform & Developer Mode Benchmark API
// ---------------------------------------------------------------------------

export async function fetchPlatformSchema() {
  const res = await fetch('/api/platform/schema')
  if (!res.ok) throw new Error(`Failed to fetch platform schema (${res.status})`)
  return res.json()
}

export async function createEventConfiguration(payload) {
  const res = await authFetch('/api/events/create', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Failed to create event configuration (${res.status})`)
  }
  return res.json()
}

export async function solveGeneralisedEvent({
  problem,
  strategy = 'compare',
  mode = null,
  timeLimitSeconds = 10.0,
}) {
  const res = await authFetch('/api/events/solve', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      problem,
      strategy,
      mode,
      time_limit_seconds: timeLimitSeconds,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Event optimisation failed (${res.status})`)
  }
  return res.json()
}

export async function fetchBenchmarksReport() {
  const res = await fetch('/api/benchmarks/report')
  if (!res.ok) throw new Error(`Failed to load benchmarks (${res.status})`)
  return res.json()
}

// ---------------------------------------------------------------------------
// Auto-Rickshaw Dynamic Allocation Chatbot API
// ---------------------------------------------------------------------------

export async function fetchChatbotStatus() {
  const res = await authFetch('/api/chatbot/status')
  if (!res.ok) throw new Error(`Failed to check chatbot status (${res.status})`)
  return res.json()
}

export async function sendChatbotCommand({
  message,
  sessionId = null,
  weddingId = null,
  problem = null,
  assignments = null,
  mode = 'lexicographic',
  timeLimitSeconds = 8.0,
  apiKey = null,
}) {
  const res = await authFetch('/api/chatbot/command', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message,
      session_id: sessionId,
      wedding_id: weddingId,
      problem,
      assignments: assignments || null,
      mode,
      time_limit_seconds: timeLimitSeconds,
      api_key: apiKey || null,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Chatbot command failed (${res.status})`)
  }
  return res.json()
}

// ---------------------------------------------------------------------------
// Distributed Redis Runtime, Jobs/DLQ & Real-Time WebSocket Sync
// ---------------------------------------------------------------------------

export async function fetchRuntimeStatus() {
  const res = await authFetch('/api/runtime/status')
  if (!res.ok) throw new Error(`Failed to fetch runtime status (${res.status})`)
  return res.json()
}

export async function clearRuntimeCache() {
  const res = await authFetch('/api/runtime/cache/clear', { method: 'POST' })
  if (!res.ok) throw new Error(`Failed to clear runtime cache (${res.status})`)
  return res.json()
}

export async function submitOptimisationJob(payload, idempotencyKey = null) {
  const headers = { 'Content-Type': 'application/json' }
  if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey
  const res = await authFetch('/api/jobs/optimise', {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Failed to submit optimisation job (${res.status})`)
  }
  return res.json()
}

export function connectSeatingWebSocket(channel, { onMessage, onStatusChange } = {}) {
  if (typeof window === 'undefined' || !channel) return () => {}
  let closed = false
  let ws = null
  let pingTimer = null
  let reconnectTimer = null

  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const baseUrl = `${proto}//${window.location.host}/ws/seating/${encodeURIComponent(channel)}`

  const connect = async () => {
    if (closed) return
    try {
      let token = getAccessToken()
      if (!token) {
        try {
          const refreshed = await refreshAccessToken()
          token = refreshed?.access_token || getAccessToken()
        } catch {
          token = ''
        }
      }
      if (closed) return
      if (!token) {
        if (onStatusChange) onStatusChange('disconnected')
        return
      }
      ws = new WebSocket(baseUrl)
      ws.onopen = () => {
        // Authenticate via first WebSocket message frame (never put reusable JWTs in URL query strings)
        try {
          ws.send(JSON.stringify({ type: 'auth', token }))
        } catch {
          if (onStatusChange) onStatusChange('disconnected')
          return
        }
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send('ping')
          }
        }, 25000)
      }
      ws.onmessage = (evt) => {
        try {
          const data = JSON.parse(evt.data)
          if (data?.type === 'connected') {
            if (onStatusChange) onStatusChange('connected')
          }
          if (data?.type !== 'pong' && onMessage) onMessage(data)
        } catch {
          // Ignore malformed frame
        }
      }
      ws.onclose = () => {
        if (pingTimer) window.clearInterval(pingTimer)
        if (!closed) {
          if (onStatusChange) onStatusChange('reconnecting')
          reconnectTimer = window.setTimeout(connect, 2500)
        }
      }
      ws.onerror = () => {
        if (onStatusChange) onStatusChange('disconnected')
      }
    } catch {
      if (onStatusChange) onStatusChange('disconnected')
    }
  }

  connect()

  return () => {
    closed = true
    if (pingTimer) window.clearInterval(pingTimer)
    if (reconnectTimer) window.clearTimeout(reconnectTimer)
    if (ws) {
      try {
        ws.close()
      } catch {
        // ignore close error
      }
    }
  }
}
