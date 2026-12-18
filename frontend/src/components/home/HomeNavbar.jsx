import { useState } from 'react'
import { ArrowRight, LogIn, Menu, X } from 'lucide-react'

const NAV_LINKS = [
  { id: 'home', label: 'Home' },
  { id: 'about', label: 'About Us' },
  { id: 'services', label: 'Services' },
  { id: 'how-it-works', label: 'How It Works' },
  { id: 'contact', label: 'Contact Us' },
]

export default function HomeNavbar({ onScrollTo, onSignIn, onGetStarted }) {
  const [mobileOpen, setMobileOpen] = useState(false)

  const handleLinkClick = (id) => {
    setMobileOpen(false)
    onScrollTo(id)
  }

  return (
    <header className="sticky top-0 z-40">
      {/* Existing Shunya Jaipur ornamental top ribbon */}
      <div className="jaipur-ribbon h-1.5 w-full" />

      <div className="border-b border-[#d8b49b]/70 bg-[#fff8f1]/92 backdrop-blur-md shadow-[0_6px_24px_-12px_rgba(122,31,61,0.2)]">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 py-3 flex items-center justify-between gap-4">
          {/* Official Shunya Nimbu Mirchi Brand Logo */}
          <button
            type="button"
            onClick={() => handleLinkClick('home')}
            className="flex items-center gap-3 text-left cursor-pointer group"
          >
            <div className="relative h-11 w-9 jharokha-frame overflow-hidden border-2 border-[#d97706] shadow-md bg-[#a93b2d] shrink-0 ring-2 ring-[#f6c4d5]/60 group-hover:scale-105 transition-transform duration-300">
              <img
                src="/jaipur/09-nimbu-mirchi-logo.jpg"
                alt="Shunya Nimbu Mirchi Logo"
                className="h-full w-full object-cover object-center scale-105"
              />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-royal text-2xl font-bold tracking-tight text-[#7a1837] leading-none">
                  Shunya
                </span>
                <span className="hidden sm:inline-flex items-center rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2.5 py-0.5 text-[10px] font-bold text-[#9f1d45]">
                  Royal Shaadi Platform
                </span>
              </div>
              <p className="text-[11px] text-[#7c5647] mt-0.5 hidden sm:block">
                Indian Wedding Planning &amp; Intelligent Seating
              </p>
            </div>
          </button>

          {/* Desktop Navigation */}
          <nav aria-label="Primary navigation" className="hidden lg:flex items-center gap-1">
            {NAV_LINKS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => handleLinkClick(item.id)}
                className="rounded-lg px-3.5 py-2 text-xs font-semibold text-[#5c2635] hover:bg-[#fdf0f5] hover:text-[#9f1d45] transition cursor-pointer"
              >
                {item.label}
              </button>
            ))}
          </nav>

          {/* Desktop Auth CTAs */}
          <div className="hidden md:flex items-center gap-2.5">
            <button
              type="button"
              onClick={onSignIn}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#dfbfa8] bg-white/95 px-4 py-2 text-xs font-semibold text-[#7a1837] hover:bg-[#fdf0f5] hover:border-[#c93b6b] transition cursor-pointer"
            >
              <LogIn className="h-3.5 w-3.5" />
              Sign In
            </button>
            <button
              type="button"
              onClick={onGetStarted}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-4 py-2 text-xs font-bold text-[#fffaf2] shadow-md hover:brightness-105 hover:-translate-y-0.5 transition cursor-pointer"
            >
              Get Started
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>

          {/* Mobile Hamburger */}
          <button
            type="button"
            aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
            onClick={() => setMobileOpen((v) => !v)}
            className="lg:hidden rounded-xl border border-[#dfbfa8] bg-white/95 p-2 text-[#7a1837] hover:bg-[#fdf0f5] transition cursor-pointer"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="lg:hidden border-t border-[#efdccb] bg-[#fffaf4]/98 px-4 py-4 space-y-3">
            <div className="flex flex-col gap-1">
              {NAV_LINKS.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleLinkClick(item.id)}
                  className="w-full text-left rounded-xl px-3.5 py-2.5 text-xs font-semibold text-[#5c2635] hover:bg-[#fdf0f5] hover:text-[#9f1d45] transition cursor-pointer"
                >
                  {item.label}
                </button>
              ))}
            </div>
            <div className="pt-2 border-t border-[#efdccb] grid grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={() => {
                  setMobileOpen(false)
                  onSignIn()
                }}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#dfbfa8] bg-white px-3.5 py-2.5 text-xs font-semibold text-[#7a1837]"
              >
                <LogIn className="h-3.5 w-3.5" /> Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMobileOpen(false)
                  onGetStarted()
                }}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-3.5 py-2.5 text-xs font-bold text-[#fffaf2]"
              >
                Get Started <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>
    </header>
  )
}
