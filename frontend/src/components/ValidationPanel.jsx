import { CheckCircle2, ShieldCheck, XCircle } from 'lucide-react'

export default function ValidationPanel({ greedy, cpsat, activeView }) {
  const solution = activeView === 'cpsat' ? cpsat : greedy
  const validation = solution?.validation
  const passedCount = validation ? validation.checks.filter((c) => c.passed).length : 0
  const totalCount = validation ? validation.checks.length : 0

  return (
    <section className="rounded-2xl border border-slate-200/90 bg-white shadow-xs overflow-hidden flex flex-col h-full">
      <div className="border-b border-slate-200/80 px-5 py-4 flex items-center justify-between gap-3 bg-slate-50/50">
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 rounded-lg bg-emerald-50 border border-emerald-200/80 text-emerald-700 flex items-center justify-center shrink-0">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900">
              Hard-Constraint Validation
            </h2>
            <p className="text-[11px] text-slate-500">
              Independent verifier checking all 4 compulsory rules
            </p>
          </div>
        </div>
        {validation && (
          <span
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 font-mono text-[11px] font-bold ${
              validation.all_passed
                ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                : 'bg-red-100 text-red-800 border border-red-200'
            }`}
          >
            {passedCount}/{totalCount} {validation.all_passed ? 'PASS' : 'FAIL'}
          </span>
        )}
      </div>

      {!validation ? (
        <div className="flex-1 flex flex-col items-center justify-center px-6 py-10 text-center text-xs text-slate-500">
          <ShieldCheck className="h-8 w-8 text-slate-300 mb-2" />
          <p>Run Greedy or CP-SAT to view independent PASS / FAIL verification for each hard constraint.</p>
        </div>
      ) : (
        <div className="divide-y divide-slate-100">
          <div className="px-5 py-2 bg-slate-50/70 text-[11px] text-slate-500 flex items-center justify-between">
            <span>Inspecting solver output</span>
            <span className="font-mono font-semibold text-slate-800">{solution.solver_name}</span>
          </div>
          {validation.checks.map((check) => (
            <div
              key={check.id}
              className="px-5 py-3.5 flex items-start justify-between gap-3 hover:bg-slate-50/50 transition"
            >
              <div className="flex items-start gap-2.5 min-w-0">
                {check.passed ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : (
                  <XCircle className="h-4 w-4 text-red-600 shrink-0 mt-0.5" />
                )}
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-slate-900">{check.label}</div>
                  <div className="text-[11px] text-slate-500 mt-0.5">{check.detail}</div>
                  {!check.passed && check.violations?.length > 0 && (
                    <ul className="mt-2 space-y-0.5 text-[11px] font-mono text-red-700 bg-red-50/70 rounded-lg p-2 border border-red-100">
                      {check.violations.slice(0, 4).map((v, i) => (
                        <li key={i}>• {v}</li>
                      ))}
                      {check.violations.length > 4 && (
                        <li>• … and {check.violations.length - 4} more</li>
                      )}
                    </ul>
                  )}
                </div>
              </div>
              <span
                className={`inline-flex items-center rounded-md px-2 py-0.5 text-[10px] font-mono font-bold shrink-0 ${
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
