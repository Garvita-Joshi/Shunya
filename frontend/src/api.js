const API_BASE = '/api/phase1'

export async function fetchPhase1Scenarios() {
  const res = await fetch(`${API_BASE}/scenarios`)
  if (!res.ok) throw new Error(`Failed to load Phase 1 scenarios (${res.status})`)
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
  if (!res.ok) throw new Error(`Failed to load Phase 2 scenarios (${res.status})`)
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
    throw new Error(err.detail || `Failed to initialise Phase 2 session (${res.status})`)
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
