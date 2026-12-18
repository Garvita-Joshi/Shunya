import {
  Accessibility,
  Building2,
  Cpu,
  Flame,
  RefreshCw,
  ShieldAlert,
  Users,
} from 'lucide-react'

const REASONS = [
  {
    icon: Cpu,
    title: 'Greedy and OR-Tools CP-SAT Optimisation',
    desc: 'Benchmark fast heuristics side-by-side against Google OR-Tools CP-SAT for mathematically verified, optimal seating layouts.',
  },
  {
    icon: Users,
    title: 'Family Seating Preferences',
    desc: 'Keep multi-generational families and close friend circles seated together with zero avoidable family splits.',
  },
  {
    icon: Accessibility,
    title: 'Wheelchair Accessibility',
    desc: 'Guarantee accessible banquet tables with dedicated physical clearance space and wheelchair bay limits.',
  },
  {
    icon: Flame,
    title: 'Elderly Comfort',
    desc: 'Ensure grandparents and senior elders receive warm, draught-free tables near heaters and away from cold entrances.',
  },
  {
    icon: ShieldAlert,
    title: 'Conflict Management',
    desc: 'Enforce strict separation between conflicting guests while respecting delicate family diplomacy and VIP bonds.',
  },
  {
    icon: RefreshCw,
    title: 'Last-Minute Guest Reallocation',
    desc: 'Absorb unexpected walk-ins, cancellations, or offline tables with minimum disruption to already seated guests.',
  },
  {
    icon: Building2,
    title: 'Centralised Wedding Coordination',
    desc: 'Unite planners, function calendars, staff tasks, couples, guests, and customer support in one coordinated workspace.',
  },
]

export default function WhyChooseSection() {
  return (
    <section id="why-shunya" className="py-12 sm:py-16 scroll-mt-20">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="jaipur-card rounded-3xl p-7 sm:p-10 lg:p-12">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-10 items-center">
            {/* Left Heading + 7 Reasons Grid */}
            <div className="lg:col-span-8 space-y-6">
              <div className="space-y-2">
                <span className="inline-flex items-center rounded-full border border-[#e5a3ba] bg-[#fdf0f5] px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-[#9f1d45]">
                  Why Choose Shunya?
                </span>
                <h2 className="font-royal text-3xl sm:text-4xl font-bold text-[#7a1837] leading-tight">
                  Designed for Real Indian Wedding Complexity
                </h2>
                <p className="text-xs sm:text-sm text-[#6e525b] max-w-2xl">
                  Built on proven constraint-optimisation science so every guest feels welcomed, respected, and comfortable.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                {REASONS.map((item) => {
                  const Icon = item.icon
                  return (
                    <div
                      key={item.title}
                      className="rounded-2xl border border-[#e6cbb8] bg-white/90 p-4 flex items-start gap-3 hover:border-[#c93b6b]/60 hover:shadow-sm transition"
                    >
                      <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-[#fdf0f5] to-[#fff4e5] border border-[#e5a3ba] text-[#9f1d45] flex items-center justify-center shrink-0">
                        <Icon className="h-4 w-4" />
                      </div>
                      <div>
                        <h3 className="text-xs font-bold text-[#3b1521]">{item.title}</h3>
                        <p className="text-[11px] text-[#6e525b] mt-1 leading-relaxed">{item.desc}</p>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* Right Jaipur Art Column */}
            <div className="lg:col-span-4 space-y-4">
              <div className="rounded-2xl overflow-hidden border-2 border-[#e06a92] shadow-xl bg-[#f8b3ca] aspect-[3/4] group">
                <img
                  src="/jaipur/04-perfect-match.jpg"
                  alt="You Are My Perfect Match Jaipur Royal Art"
                  className="h-full w-full object-cover object-center group-hover:scale-105 transition-transform duration-500"
                />
              </div>
              <div className="rounded-2xl overflow-hidden border border-[#e6cbb8] bg-white/90 p-4 flex items-center gap-3.5 shadow-sm">
                <div className="h-14 w-14 rounded-xl overflow-hidden border border-[#dfbfa8] shrink-0">
                  <img
                    src="/jaipur/11-tabla-lotus.jpg"
                    alt="Celebration Tabla & Lotus Art"
                    className="h-full w-full object-cover"
                  />
                </div>
                <div>
                  <div className="font-royal text-lg font-bold text-[#7a1837] leading-tight">
                    Zero Guesswork Seating
                  </div>
                  <p className="text-[11px] text-[#6e525b] mt-0.5">
                    Every seat assignment respects hard rules and soft family preferences.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
