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
