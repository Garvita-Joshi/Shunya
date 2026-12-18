import {
  BellRing,
  CalendarDays,
  Cpu,
  Crown,
  Headphones,
  Radio,
  Sparkles,
  UserCheck,
  Users,
} from 'lucide-react'

const SERVICES = [
  {
    number: '01',
    icon: Crown,
    title: 'Wedding Planning & Management',
    desc: 'Oversee completed, ongoing, and upcoming weddings end-to-end with milestone tracking, venues, and dedicated ceremony plans.',
    color: 'from-[#9f1d45] to-[#c93b6b]',
  },
  {
    number: '02',
    icon: Sparkles,
    title: 'Smart Seating Arrangement',
    desc: 'Optimise banquet floor plans automatically with mathematical precision for families, VIPs, accessibility, and warm zones.',
    color: 'from-[#d97706] to-[#ea580c]',
  },
  {
    number: '03',
    icon: Users,
    title: 'Guest and Relative Management',
    desc: 'Organise family groups, personal invitations, RSVPs, comfort requirements, and table preferences in a single roster.',
    color: 'from-[#0d9488] to-[#059669]',
  },
  {
    number: '04',
    icon: CalendarDays,
    title: 'Wedding Calendar & Scheduling',
    desc: 'Maintain a central multi-wedding calendar detailing every function, date, time, venue, and assigned hospitality lead.',
    color: 'from-[#1f2a68] to-[#4f46e5]',
  },
  {
    number: '05',
    icon: UserCheck,
    title: 'Employee Coordination',
    desc: 'Assign team heads and members across functions, track individual schedules, work history, and on-ground responsibilities.',
    color: 'from-[#be185d] to-[#9f1d45]',
  },
  {
    number: '06',
    icon: Radio,
    title: 'Live Wedding Updates',
    desc: 'Handle surprise walk-ins, cancellations, seat locks, and venue changes in real time without disturbing seated guests.',
    color: 'from-[#b45309] to-[#d97706]',
  },
  {
    number: '07',
    icon: Headphones,
    title: 'Customer Support',
    desc: 'Resolve guest and couple concerns across seating, food, vendors, and schedules with direct coordinator messaging and status alerts.',
    color: 'from-[#0f766e] to-[#0d9488]',
  },
  {
    number: '08',
    icon: Cpu,
    title: 'Intelligent Event Management',
    desc: 'Combine transparent explanations, social relationship graphs, and instant notifications to run flawless large-scale events.',
    color: 'from-[#5b21b6] to-[#1f2a68]',
  },
]

export default function ServicesSection() {
  return (
    <section id="services" className="py-10 sm:py-14 scroll-mt-20">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 space-y-8">
        <div className="w-full flex justify-center">
          <div className="flex flex-col items-center justify-center text-center w-full max-w-3xl space-y-2.5 jaipur-card rounded-2xl px-6 sm:px-10 py-6">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#e5a3ba] bg-[#fdf0f5] px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-[#9f1d45]">
              <BellRing className="h-3 w-3 text-[#d97706]" /> Our Services
            </span>
            <h2 className="font-royal text-3xl sm:text-4xl font-bold text-[#7a1837]">
              Everything Your Celebration Needs Under One Roof
            </h2>
            <p className="text-xs sm:text-sm text-[#6e525b]">
              Purpose-built capabilities for wedding organisations, planners, couples, and guests.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-5">
          {SERVICES.map((srv) => {
            const Icon = srv.icon
            return (
              <article
                key={srv.title}
                className="jaipur-card rounded-2xl p-5 flex flex-col justify-between gap-4 hover:-translate-y-1 hover:shadow-[0_18px_36px_-14px_rgba(122,24,55,0.28)] transition-all duration-300 group"
              >
                <div className="space-y-3.5">
                  <div className="flex items-center justify-between">
                    <div
                      className={`h-11 w-11 rounded-xl bg-gradient-to-br ${srv.color} text-white flex items-center justify-center shadow-md group-hover:scale-105 transition-transform`}
                    >
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="font-mono text-xs font-bold text-[#cfa38a] group-hover:text-[#9f1d45] transition-colors">
                      {srv.number}
                    </span>
                  </div>
                  <h3 className="font-royal text-xl font-bold text-[#7a1837] leading-snug">
                    {srv.title}
                  </h3>
                  <p className="text-xs text-[#5c362c] leading-relaxed">{srv.desc}</p>
                </div>

                <div className="pt-3 border-t border-[#efdccb]/80 flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-[#9f1d45]/80">
                  <span>Shunya Suite</span>
                  <span>✦</span>
                </div>
              </article>
            )
          })}
        </div>
      </div>
    </section>
  )
}
