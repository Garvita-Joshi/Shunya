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
  mode = 'lexicographic',
  timeLimitSeconds = 8.0,
}) {
  const payload = {
    mode,
    time_limit_seconds: timeLimitSeconds,
  }
  if (problem) {
    payload.problem = problem
  } else if (scenarioId) {
    payload.scenario_id = scenarioId
  }

  const res = await fetch(`${PHASE2_BASE}/session/init`, {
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
  { eventId, eventType, payload = {}, mode = 'lexicographic', timeLimitSeconds = 8.0 }
) {
  const res = await fetch(`${PHASE2_BASE}/session/${sessionId}/event`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      event_id: eventId,
      event_type: eventType,
      payload,
      mode,
      time_limit_seconds: timeLimitSeconds,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Failed to apply event (${res.status})`)
  }
  return res.json()
}

export async function resetPhase2Session(sessionId, { mode = 'lexicographic', timeLimitSeconds = 8.0 } = {}) {
  const res = await fetch(`${PHASE2_BASE}/session/${sessionId}/reset`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      mode,
      time_limit_seconds: timeLimitSeconds,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Failed to reset session (${res.status})`)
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
  const res = await fetch('/api/datasets/generate', {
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
  const res = await fetch('/api/datasets/validate', {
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
  const res = await fetch('/api/relationships/graph', {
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
  const res = await fetch('/api/relationships/demo-seed', {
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
}) {
  const res = await fetch('/api/explain/guest', {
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
  const res = await fetch('/api/explain/alternative', {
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
  const res = await fetch('/api/events/create', {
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
  const res = await fetch('/api/events/solve', {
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
  const res = await fetch('/api/chatbot/status')
  if (!res.ok) throw new Error(`Failed to check chatbot status (${res.status})`)
  return res.json()
}

export async function sendChatbotCommand({
  message,
  sessionId = null,
  problem = null,
  mode = 'lexicographic',
  timeLimitSeconds = 8.0,
  apiKey = null,
}) {
  const res = await fetch('/api/chatbot/command', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message,
      session_id: sessionId,
      problem,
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
