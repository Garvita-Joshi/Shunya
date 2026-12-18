import {
  CalendarPlus,
  HeartHandshake,
  LayoutGrid,
  PartyPopper,
  UserPlus,
  Users,
} from 'lucide-react'

const STEPS = [
  {
    step: '01',
    icon: UserPlus,
    title: 'Create your account',
    desc: 'Sign up or sign in cleanly based on your role — Couple, Wedding Organisation, Team Member, or Invited Guest.',
  },
  {
    step: '02',
    icon: HeartHandshake,
    title: 'Create or join a wedding',
    desc: 'Launch a new celebration workspace or join an existing wedding seamlessly with your invitation details.',
  },
  {
    step: '03',
    icon: Users,
    title: 'Add guests and relatives',
    desc: 'Build your guest roster with family groups, accessibility needs, elderly comfort, and special preferences.',
  },
  {
    step: '04',
    icon: CalendarPlus,
    title: 'Plan wedding functions',
    desc: 'Schedule Mehendi, Haldi, Sangeet, Pheras, and Reception venues, timings, and assigned staff responsibilities.',
  },
  {
    step: '05',
    icon: LayoutGrid,
    title: 'Organise seating and assignments',
    desc: 'Let Shunya’s optimisation engine craft balanced, conflict-free table plans and assign hospitality leads.',
  },
  {
    step: '06',
    icon: PartyPopper,
    title: 'Manage and enjoy your celebrations',
    desc: 'Track RSVPs, handle last-minute arrivals effortlessly, resolve guest queries, and celebrate stress-free.',
  },
]

export default function HowItWorksSection() {
  return (
    <section id="how-it-works" className="py-12 sm:py-16 scroll-mt-20">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="jaipur-card rounded-3xl overflow-hidden">
          <div className="jaipur-card-header px-6 sm:px-10 py-6 text-center space-y-2">
            <span className="inline-flex items-center rounded-full border border-[#e5a3ba] bg-[#fdf0f5] px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-[#9f1d45]">
              How Shunya Works
            </span>
            <h2 className="font-royal text-3xl sm:text-4xl font-bold text-[#7a1837]">
              Six Effortless Steps from Invitation to Celebration
            </h2>
            <p className="text-xs sm:text-sm text-[#6e525b] max-w-2xl mx-auto">
              A clear, guided journey designed for Indian weddings of every size and tradition.
            </p>
          </div>

          <div className="p-6 sm:p-10 bg-[#fffaf4]/70">
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              {STEPS.map((item) => {
                const Icon = item.icon
                return (
                  <div
                    key={item.step}
                    className="relative rounded-2xl border border-[#e6cbb8] bg-white/92 p-5 hover:border-[#d97706] hover:shadow-md transition-all duration-200 group"
                  >
                    <div className="flex items-center justify-between mb-3.5">
                      <div className="inline-flex items-center gap-2">
                        <span className="h-9 w-9 rounded-full bg-gradient-to-br from-[#9f1d45] to-[#d97706] text-[#fffaf2] font-mono text-xs font-bold flex items-center justify-center shadow-sm">
                          {item.step}
                        </span>
                        <span className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                          Step {Number(item.step)}
                        </span>
                      </div>
                      <div className="h-9 w-9 rounded-xl bg-[#fdf0f5] border border-[#e5a3ba]/70 text-[#9f1d45] flex items-center justify-center group-hover:bg-[#9f1d45] group-hover:text-white transition-colors">
                        <Icon className="h-4 w-4" />
                      </div>
                    </div>

                    <h3 className="font-royal text-xl font-bold text-[#3b1521]">{item.title}</h3>
                    <p className="mt-1.5 text-xs text-[#6e525b] leading-relaxed">{item.desc}</p>
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
