import {
  CalendarCheck2,
  HeartHandshake,
  LayoutGrid,
  MessageCircleHeart,
  Users2,
} from 'lucide-react'

const ABOUT_PILLARS = [
  {
    icon: LayoutGrid,
    title: 'Centralised Wedding Management',
    desc: 'Bring venues, ceremonies, planners, timelines, and guest lists into one serene command centre.',
    accent: 'text-[#9f1d45] bg-[#fdf0f5] border-[#e5a3ba]',
  },
  {
    icon: HeartHandshake,
    title: 'Smart Seating Arrangements',
    desc: 'Honour family bonds, elderly warmth, wheelchair clearance, and delicate social dynamics automatically.',
    accent: 'text-[#d97706] bg-[#fff4e5] border-[#f3cfa0]',
  },
  {
    icon: Users2,
    title: 'Guest & Family Management',
    desc: 'Organise multi-generational households, RSVPs, invitations, and personal seating preferences effortlessly.',
    accent: 'text-[#0d9488] bg-[#e6f7f5] border-[#99dcd5]',
  },
  {
    icon: CalendarCheck2,
    title: 'Wedding Event Coordination',
    desc: 'Synchronise Mehendi, Haldi, Sangeet, Pheras, and Reception schedules with assigned staff teams.',
    accent: 'text-[#1f2a68] bg-[#eef0fb] border-[#c4caf0]',
  },
  {
    icon: MessageCircleHeart,
    title: 'Real-Time Communication',
    desc: 'Keep couples, event staff, and wedding guests connected with live updates and dedicated support.',
    accent: 'text-[#db2777] bg-[#fdf2f8] border-[#f5b8d8]',
  },
]

export default function AboutSection() {
  return (
    <section id="about" className="py-12 sm:py-16 scroll-mt-20">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="jaipur-card rounded-3xl p-7 sm:p-10 lg:p-12">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-10 items-center">
            {/* Left Visual Story */}
            <div className="lg:col-span-5 space-y-4">
              <div className="relative rounded-2xl overflow-hidden border-2 border-[#e6cbb8] shadow-xl aspect-[4/3] group">
                <img
                  src="/jaipur/05-dil-se-desi.jpg"
                  alt="Dil Se Desi Indian Wedding Spirit"
                  className="h-full w-full object-cover object-center group-hover:scale-105 transition-transform duration-500"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-[#4b1024]/75 via-transparent to-transparent" />
                <div className="absolute bottom-3.5 left-4 right-4 text-[#fffaf2]">
                  <div className="text-[10px] font-bold uppercase tracking-wider text-[#fde68a]">
                    Built for Modern Indian Weddings
                  </div>
                  <div className="font-royal text-xl font-bold leading-snug">
                    Warmth of Tradition, Intelligence of Engineering
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-2xl overflow-hidden border border-[#e6cbb8] h-28 shadow-sm">
                  <img
                    src="/jaipur/08-pink-arches.jpg"
                    alt="Jaipur Pink City Heritage Arches"
                    className="h-full w-full object-cover"
                  />
                </div>
                <div className="rounded-2xl border border-[#e6cbb8] bg-gradient-to-br from-[#fdf0f5] to-[#fff8ed] p-4 flex flex-col justify-center">
                  <div className="font-royal text-3xl font-bold text-[#7a1837] leading-none">
                    1 Platform
                  </div>
                  <p className="text-[11px] text-[#6e525b] mt-1.5 leading-snug">
                    Connecting Couples, Organisations, Employees &amp; Every Guest
                  </p>
                </div>
              </div>
            </div>

            {/* Right Narrative + 5 Pillars */}
            <div className="lg:col-span-7 space-y-6">
              <div className="space-y-2.5">
                <span className="inline-flex items-center rounded-full border border-[#e5a3ba] bg-[#fdf0f5] px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-[#9f1d45]">
                  About Shunya
                </span>
                <h2 className="font-royal text-3xl sm:text-4xl font-bold text-[#7a1837] leading-tight">
                  One Intelligent Wedding Platform Connecting Every Role
                </h2>
                <p className="text-sm text-[#5c362c] leading-relaxed">
                  Indian weddings are joyful orchestras of families, ceremonies, planners, and hospitality teams. Shunya unites{' '}
                  <strong className="text-[#7a1837]">couples, wedding organisations, on-ground employees, and cherished guests</strong>{' '}
                  inside one cohesive platform — turning complex logistics and last-minute changes into effortless grace.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                {ABOUT_PILLARS.map((item) => {
                  const Icon = item.icon
                  return (
                    <div
                      key={item.title}
                      className="rounded-2xl border border-[#e6cbb8] bg-white/88 p-4 hover:border-[#c93b6b]/60 hover:shadow-md transition-all duration-200"
                    >
                      <div className="flex items-start gap-3">
                        <div className={`h-9 w-9 rounded-xl border flex items-center justify-center shrink-0 ${item.accent}`}>
                          <Icon className="h-4 w-4" />
                        </div>
                        <div>
                          <h3 className="text-xs font-bold text-[#3b1521]">{item.title}</h3>
                          <p className="text-[11px] text-[#6e525b] mt-1 leading-relaxed">{item.desc}</p>
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
