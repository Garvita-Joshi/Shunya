export default function ValidationPanel({ greedy, cpsat, activeView }) {
  const solution = activeView === 'cpsat' ? cpsat : greedy
  const validation = solution?.validation

  return (
    <section className="rounded-lg border border-zinc-200 bg-white overflow-hidden">
      <div className="border-b border-zinc-200 px-5 py-3.5 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900">
            Independent Hard-Constraint Validation
          </h2>
          <p className="text-xs text-zinc-500 mt-0.5">
            Common validator checking solver output independently against all four hard constraints.
          </p>
        </div>
        {solution && (
          <span className="font-mono text-xs text-zinc-600">
            Validating: <strong className="text-zinc-900">{solution.solver_name}</strong>
          </span>
        )}
      </div>

      {!validation ? (
        <div className="px-5 py-6 text-xs text-zinc-500">
          Run a solver to view independent PASS / FAIL verification for each hard constraint.
        </div>
      ) : (
        <div className="divide-y divide-zinc-100">
          {validation.checks.map((check) => (
            <div
              key={check.id}
              className="px-5 py-3 flex flex-wrap items-start justify-between gap-3"
            >
              <div>
                <div className="text-xs font-medium text-zinc-900">{check.label}</div>
                <div className="text-xs text-zinc-500 mt-0.5">{check.detail}</div>
                {!check.passed && check.violations?.length > 0 && (
                  <ul className="mt-1.5 space-y-0.5 text-[11px] font-mono text-red-700">
                    {check.violations.slice(0, 4).map((v, i) => (
                      <li key={i}>• {v}</li>
                    ))}
                    {check.violations.length > 4 && (
                      <li>• … and {check.violations.length - 4} more</li>
                    )}
                  </ul>
                )}
              </div>
              <span
                className={`inline-flex items-center rounded px-2 py-0.5 text-[11px] font-mono font-semibold ${
                  check.passed
                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                    : 'bg-red-50 text-red-700 border border-red-200'
                }`}
              >
                {check.passed ? 'PASS' : 'FAIL'}
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
