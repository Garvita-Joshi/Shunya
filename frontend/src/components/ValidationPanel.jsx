import { CheckCircle2, XCircle } from 'lucide-react'

export default function ValidationPanel({ greedy, cpsat, activeView }) {
  const solution = activeView === 'cpsat' ? cpsat : greedy
  const validation = solution?.validation
  const passedCount = validation ? validation.checks.filter((c) => c.passed).length : 0
  const totalCount = validation ? validation.checks.length : 0

  return (
    <section className="jaipur-card rounded-2xl overflow-hidden flex flex-col h-full">
      <div className="jaipur-card-header px-5 py-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          {/* Image 6: Lotus Harmony Medallion */}
          <div className="h-10 w-10 rounded-xl overflow-hidden border border-[#e391b0] shadow-xs shrink-0 bg-[#f692cb]">
            <img
              src="/jaipur/06-lotus-hands.jpg"
              alt="Jaipur Lotus Harmony"
              className="h-full w-full object-cover object-center scale-125"
            />
          </div>
          <div>
            <h2 className="font-royal text-lg font-bold text-[#7a1837] leading-tight">
              Hard-Constraint Validation
            </h2>
            <p className="text-[11px] text-[#7c5647]">
              Independent verifier checking all compulsory rules
            </p>
          </div>
        </div>
        {validation && (
          <span
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 font-mono text-[11px] font-bold ${
              validation.all_passed
                ? 'bg-emerald-100 text-emerald-800 border border-emerald-300'
                : 'bg-red-100 text-red-800 border border-red-300'
            }`}
          >
            {passedCount}/{totalCount} {validation.all_passed ? 'PASS' : 'FAIL'}
          </span>
        )}
      </div>

      {!validation ? (
        <div className="flex-1 flex flex-col items-center justify-center px-6 py-8 text-center text-xs text-[#7c5647]">
          <div className="h-24 w-24 jharokha-frame overflow-hidden border-2 border-[#e49ab5] shadow-md mb-3">
            <img
              src="/jaipur/06-lotus-hands.jpg"
              alt="Lotus Harmony Verification"
              className="h-full w-full object-cover object-center scale-125"
            />
          </div>
          <p className="max-w-xs">
            Run Greedy or CP-SAT to inspect independent <strong className="text-[#7a1837]">PASS / FAIL</strong> verification for every hard constraint.
          </p>
        </div>
      ) : (
        <div className="divide-y divide-[#efddd0]">
          <div className="px-5 py-2 bg-[#fbf1e8]/80 text-[11px] text-[#7c5647] flex items-center justify-between">
            <span>Inspecting solver output</span>
            <span className="font-mono font-semibold text-[#5a1730]">{solution.solver_name}</span>
          </div>
          {validation.checks.map((check) => (
            <div
              key={check.id}
              className="px-5 py-3.5 flex items-start justify-between gap-3 hover:bg-[#fff3e8]/60 transition"
            >
              <div className="flex items-start gap-2.5 min-w-0">
                {check.passed ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : (
                  <XCircle className="h-4 w-4 text-red-600 shrink-0 mt-0.5" />
                )}
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-[#331a12]">{check.label}</div>
                  <div className="text-[11px] text-[#7c5647] mt-0.5">{check.detail}</div>
                  {!check.passed && check.violations?.length > 0 && (
                    <ul className="mt-2 space-y-0.5 text-[11px] font-mono text-red-800 bg-red-50/90 rounded-lg p-2 border border-red-200">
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
