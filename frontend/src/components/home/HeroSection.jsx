import { ArrowRight, CalendarHeart, CheckCircle2, Compass, Sparkles, Users } from 'lucide-react'

export default function HeroSection({ onStartPlanning, onExploreServices }) {
  return (
    <section id="home" className="relative pt-8 pb-12 sm:pt-12 sm:pb-16">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="jaipur-card rounded-3xl overflow-hidden shadow-[0_24px_60px_-24px_rgba(92,28,36,0.3)]">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-0">
            {/* Left Content Column */}
            <div className="lg:col-span-7 p-7 sm:p-10 lg:p-12 flex flex-col justify-center space-y-6 bg-gradient-to-br from-[#fffaf4]/95 via-[#fff4ec]/90 to-[#fdf0f5]/85">
              <div className="inline-flex items-center gap-2 self-start rounded-full border border-[#e5a3ba] bg-[#fdf0f5] px-3.5 py-1.5 text-[11px] font-bold uppercase tracking-wider text-[#9f1d45] shadow-2xs">
                <Sparkles className="h-3.5 w-3.5 text-[#d97706]" />
                ✦ Royal Indian Wedding Management Platform ✦
              </div>

              <div className="space-y-4">
                <h1 className="font-royal text-4xl sm:text-5xl lg:text-[54px] font-bold tracking-tight text-[#7a1837] leading-[1.08]">
                  Your Dream Wedding, Beautifully Planned.{' '}
                  <span className="bg-gradient-to-r from-[#9f1d45] via-[#c93b6b] to-[#d97706] bg-clip-text text-transparent">
                    Perfectly Managed.
                  </span>
                </h1>
                <p className="text-sm sm:text-base text-[#5c362c] leading-relaxed max-w-xl">
                  From the first invitation to the final celebration, Shunya brings every wedding detail, guest and moment together in one place.
                </p>
              </div>

              {/* Primary & Secondary CTAs */}
              <div className="flex flex-wrap items-center gap-3.5 pt-1">
                <button
                  type="button"
                  onClick={onStartPlanning}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-6 py-3.5 text-sm font-bold text-[#fffaf2] shadow-[0_12px_28px_-10px_rgba(159,29,69,0.65)] hover:brightness-105 hover:-translate-y-0.5 transition-all duration-200 cursor-pointer"
                >
                  Start Planning
                  <ArrowRight className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={onExploreServices}
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-[#dfbfa8] bg-white/95 px-6 py-3.5 text-sm font-semibold text-[#7a1837] hover:bg-[#fdf0f5] hover:border-[#c93b6b] transition-all duration-200 cursor-pointer"
                >
                  <Compass className="h-4 w-4 text-[#d97706]" />
                  Explore Services
                </button>
              </div>

              {/* Trust Highlights Strip */}
              <div className="pt-4 border-t border-[#efdccb] grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div className="flex items-center gap-2.5 rounded-xl bg-white/80 border border-[#e6cbb8]/80 px-3 py-2.5">
                  <div className="h-8 w-8 rounded-lg bg-[#fdf0f5] text-[#9f1d45] flex items-center justify-center shrink-0">
                    <Users className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="font-bold text-[#3b1521]">5 Connected Roles</div>
                    <div className="text-[11px] text-[#7c5647]">Couples, Teams &amp; Guests</div>
                  </div>
                </div>
                <div className="flex items-center gap-2.5 rounded-xl bg-white/80 border border-[#e6cbb8]/80 px-3 py-2.5">
                  <div className="h-8 w-8 rounded-lg bg-[#fff4e5] text-[#d97706] flex items-center justify-center shrink-0">
                    <CheckCircle2 className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="font-bold text-[#3b1521]">CP-SAT Precision</div>
                    <div className="text-[11px] text-[#7c5647]">Conflict-Free Seating</div>
                  </div>
                </div>
                <div className="flex items-center gap-2.5 rounded-xl bg-white/80 border border-[#e6cbb8]/80 px-3 py-2.5">
                  <div className="h-8 w-8 rounded-lg bg-[#e6f7f5] text-[#0d9488] flex items-center justify-center shrink-0">
                    <CalendarHeart className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="font-bold text-[#3b1521]">Every Ceremony</div>
                    <div className="text-[11px] text-[#7c5647]">Mehendi to Reception</div>
                  </div>
                </div>
              </div>
            </div>

            {/* Right Visual Wedding Composition */}
            <div className="lg:col-span-5 relative min-h-[360px] lg:min-h-[520px] overflow-hidden bg-[#4b1024]">
              <img
                src="/jaipur/01-hawa-mahal.jpg"
                alt="Jaipur Palace Heritage Backdrop"
                className="absolute inset-0 h-full w-full object-cover object-center scale-105 opacity-75"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#3a0d1c]/90 via-[#6b1533]/45 to-[#1f2a68]/30" />

              {/* Layered Jharokha Wedding Art Collage */}
              <div className="relative h-full p-6 sm:p-8 flex flex-col justify-between gap-4">
                <div className="flex justify-end">
                  <div className="inline-flex items-center gap-1.5 rounded-full bg-black/35 backdrop-blur-md border border-[#fde68a]/40 px-3.5 py-1 text-[10px] font-bold uppercase tracking-wider text-[#fde6c8]">
                    ✦ Crafted for Grand Indian Celebrations ✦
                  </div>
                </div>

                {/* Center Arch Medallion Trio */}
                <div className="grid grid-cols-12 gap-3 items-end my-auto">
                  <div className="col-span-7 jharokha-frame overflow-hidden border-2 border-[#fde68a]/80 shadow-2xl bg-[#7a1837] aspect-[4/5] group">
                    <img
                      src="/jaipur/03-royal-elephant.jpg"
                      alt="Royal Indian Wedding Baraat Procession"
                      className="h-full w-full object-cover object-center group-hover:scale-105 transition-transform duration-500"
                    />
                  </div>
                  <div className="col-span-5 space-y-3">
                    <div className="rounded-2xl overflow-hidden border-2 border-[#f6c4d5]/80 shadow-xl aspect-square group">
                      <img
                        src="/jaipur/02-alta-hands.jpg"
                        alt="Bridal Alta Hands Celebration"
                        className="h-full w-full object-cover object-center group-hover:scale-105 transition-transform duration-500"
                      />
                    </div>
                    <div className="rounded-2xl overflow-hidden border-2 border-[#99f6e4]/70 shadow-xl aspect-[4/3] group">
                      <img
                        src="/jaipur/06-lotus-hands.jpg"
                        alt="Traditional Indian Wedding Rituals"
                        className="h-full w-full object-cover object-center group-hover:scale-105 transition-transform duration-500"
                      />
                    </div>
                  </div>
                </div>

                {/* Bottom Frosted Caption Card */}
                <div className="rounded-2xl bg-[#fffaf4]/92 backdrop-blur-md border border-[#e6cbb8] p-3.5 shadow-lg flex items-center justify-between gap-3">
                  <div>
                    <div className="font-royal text-base font-bold text-[#7a1837] leading-tight">
                      Seamless Hospitality at Any Scale
                    </div>
                    <div className="text-[11px] text-[#6e525b] mt-0.5">
                      Intimate 50-guest Sangeets to 2,000-guest Royal Receptions
                    </div>
                  </div>
                  <span className="shrink-0 rounded-xl bg-gradient-to-br from-[#9f1d45] to-[#d97706] px-2.5 py-1.5 font-mono text-[11px] font-bold text-white">
                    0 Splits
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
