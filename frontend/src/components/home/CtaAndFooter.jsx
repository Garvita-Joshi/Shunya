import { ArrowRight, Mail, MapPin, Phone, Sparkles } from 'lucide-react'

export default function CtaAndFooter({ onGetStarted, onScrollTo, onOpenInfoModal }) {
  return (
    <>
      {/* Call To Action Section */}
      <section className="py-12 sm:py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="relative rounded-3xl overflow-hidden border-2 border-[#e6cbb8] shadow-[0_24px_56px_-20px_rgba(92,28,36,0.45)]">
            <img
              src="/jaipur/10-turquoise-arch-bg.jpg"
              alt="Jaipur Turquoise Arch Palace Celebration Backdrop"
              className="absolute inset-0 h-full w-full object-cover object-center scale-105"
            />
            <div className="absolute inset-0 bg-gradient-to-r from-[#4b1024]/92 via-[#7a1837]/82 to-[#1f2a68]/82" />

            <div className="relative px-6 py-14 sm:px-12 sm:py-16 text-center max-w-3xl mx-auto space-y-5">
              <div className="inline-flex items-center gap-1.5 rounded-full bg-white/15 backdrop-blur-sm border border-[#fde68a]/40 px-3.5 py-1 text-[10px] font-bold uppercase tracking-wider text-[#fde6c8]">
                <Sparkles className="h-3 w-3 text-[#fde68a]" /> Begin Your Celebration Journey
              </div>
              <h2 className="font-royal text-3xl sm:text-5xl font-bold text-[#fffaf2] leading-tight">
                Every Celebration Deserves Perfect Planning.
              </h2>
              <p className="text-xs sm:text-sm text-[#fce4ec] max-w-xl mx-auto leading-relaxed">
                Bring your couple, wedding planners, staff teams, and guests together on Shunya for calm, joyful, impeccably organised celebrations.
              </p>
              <div className="pt-2">
                <button
                  type="button"
                  onClick={onGetStarted}
                  className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#d97706] via-[#f59e0b] to-[#d97706] px-7 py-3.5 text-sm font-extrabold text-[#3a0d1c] shadow-xl hover:brightness-105 hover:-translate-y-0.5 transition-all cursor-pointer"
                >
                  Enter Shunya
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Contact & Footer */}
      <footer id="contact" className="w-full pt-6 scroll-mt-20">
        <div className="jaipur-card w-full rounded-none border-x-0 border-b-0 overflow-hidden">
          <div className="jaipur-ribbon h-1 w-full" />

          <div className="mx-auto max-w-7xl px-6 sm:px-10 py-8 sm:py-10 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-12 gap-8">
              {/* Brand & About Column */}
              <div className="lg:col-span-4 space-y-3.5">
                <div className="flex items-center gap-3">
                  <div className="h-11 w-9 jharokha-frame overflow-hidden border-2 border-[#d97706] shadow-sm bg-[#a93b2d] shrink-0">
                    <img
                      src="/jaipur/09-nimbu-mirchi-logo.jpg"
                      alt="Shunya Logo"
                      className="h-full w-full object-cover"
                    />
                  </div>
                  <div>
                    <div className="font-royal text-2xl font-bold text-[#7a1837] leading-none">
                      Shunya
                    </div>
                    <div className="text-[11px] text-[#7c5647] mt-0.5">
                      Indian Wedding Planning &amp; Management Platform
                    </div>
                  </div>
                </div>
                <p className="text-xs text-[#5c362c] leading-relaxed">
                  Intelligent wedding management connecting couples, event organisations, hospitality staff, and guests — powered by Greedy and OR-Tools CP-SAT seating optimisation.
                </p>
              </div>

              {/* Navigation Links */}
              <div className="lg:col-span-3 space-y-2.5 text-xs">
                <h3 className="text-[11px] font-bold uppercase tracking-wider text-[#9f1d45]">
                  Explore Shunya
                </h3>
                <ul className="space-y-2 text-[#5c2635]">
                  <li>
                    <button
                      type="button"
                      onClick={() => onScrollTo('about')}
                      className="hover:text-[#9f1d45] font-medium transition cursor-pointer"
                    >
                      About Shunya
                    </button>
                  </li>
                  <li>
                    <button
                      type="button"
                      onClick={() => onScrollTo('services')}
                      className="hover:text-[#9f1d45] font-medium transition cursor-pointer"
                    >
                      Services
                    </button>
                  </li>
                  <li>
                    <button
                      type="button"
                      onClick={() => onScrollTo('how-it-works')}
                      className="hover:text-[#9f1d45] font-medium transition cursor-pointer"
                    >
                      How It Works
                    </button>
                  </li>
                  <li>
                    <button
                      type="button"
                      onClick={() => onScrollTo('why-shunya')}
                      className="hover:text-[#9f1d45] font-medium transition cursor-pointer"
                    >
                      Why Choose Shunya
                    </button>
                  </li>
                </ul>
              </div>

              {/* Support & Legal */}
              <div className="lg:col-span-2 space-y-2.5 text-xs">
                <h3 className="text-[11px] font-bold uppercase tracking-wider text-[#9f1d45]">
                  Support &amp; Legal
                </h3>
                <ul className="space-y-2 text-[#5c2635]">
                  <li>
                    <button
                      type="button"
                      onClick={() => onOpenInfoModal('help')}
                      className="hover:text-[#9f1d45] font-medium transition cursor-pointer"
                    >
                      Help &amp; Support
                    </button>
                  </li>
                  <li>
                    <button
                      type="button"
                      onClick={() => onOpenInfoModal('privacy')}
                      className="hover:text-[#9f1d45] font-medium transition cursor-pointer"
                    >
                      Privacy Policy
                    </button>
                  </li>
                  <li>
                    <button
                      type="button"
                      onClick={() => onOpenInfoModal('terms')}
                      className="hover:text-[#9f1d45] font-medium transition cursor-pointer"
                    >
                      Terms &amp; Conditions
                    </button>
                  </li>
                </ul>
              </div>

              {/* Contact Us */}
              <div className="lg:col-span-3 space-y-2.5 text-xs">
                <h3 className="text-[11px] font-bold uppercase tracking-wider text-[#9f1d45]">
                  Contact Us
                </h3>
                <ul className="space-y-2 text-[#5c2635]">
                  <li className="flex items-start gap-2">
                    <MapPin className="h-3.5 w-3.5 text-[#9f1d45] shrink-0 mt-0.5" />
                    <span>Pink City Studio, MI Road, Jaipur, Rajasthan</span>
                  </li>
                  <li className="flex items-center gap-2">
                    <Mail className="h-3.5 w-3.5 text-[#9f1d45] shrink-0" />
                    <a
                      href="mailto:concierge@shunya.in"
                      className="hover:text-[#9f1d45] font-mono text-[11px]"
                    >
                      concierge@shunya.in
                    </a>
                  </li>
                  <li className="flex items-center gap-2">
                    <Phone className="h-3.5 w-3.5 text-[#9f1d45] shrink-0" />
                    <span className="font-mono text-[11px]">+91 141 250 2026</span>
                  </li>
                </ul>
              </div>
            </div>

            <div className="border-t border-[#efdccb] bg-[#fffaf4]/80">
              <div className="mx-auto max-w-7xl px-6 sm:px-10 py-4 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#7c5647]">
                <span>&copy; {new Date().getFullYear()} Shunya — Royal Indian Wedding Management Platform.</span>
                <span className="font-royal text-sm font-semibold text-[#7a1837]">
                  ✦ Crafted with Tradition &amp; Precision ✦
                </span>
              </div>
            </div>
        </div>
      </footer>
    </>
  )
}
