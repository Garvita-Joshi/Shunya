import { useState } from 'react'
import { X } from 'lucide-react'
import AboutSection from '../components/home/AboutSection'
import CtaAndFooter from '../components/home/CtaAndFooter'
import HeroSection from '../components/home/HeroSection'
import HomeNavbar from '../components/home/HomeNavbar'
import HowItWorksSection from '../components/home/HowItWorksSection'
import ServicesSection from '../components/home/ServicesSection'
import WhyChooseSection from '../components/home/WhyChooseSection'

const INFO_MODAL_CONTENT = {
  help: {
    title: 'Help & Support',
    body: 'Need assistance setting up your wedding organisation, inviting relatives, or managing ceremony seating? Sign in to access your role-based Customer Support desk or reach our Jaipur hospitality team at concierge@shunya.in.',
  },
  privacy: {
    title: 'Privacy Policy',
    body: 'Shunya enforces strict multi-tenant data isolation so every organisation, couple, employee, and guest only sees wedding details and seating information they are explicitly authorised to access. Guest contact details and preferences are never shared across weddings.',
  },
  terms: {
    title: 'Terms & Conditions',
    body: 'By using Shunya, wedding organisations, couples, staff, and guests agree to provide accurate ceremony and RSVP details and respect role-based access boundaries across all managed wedding workspaces.',
  },
}

export default function HomePage({ onSignIn, onGetStarted }) {
  const [activeInfoKey, setActiveInfoKey] = useState(null)

  const handleScrollTo = (sectionId) => {
    const el = document.getElementById(sectionId)
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }

  const activeInfo = activeInfoKey ? INFO_MODAL_CONTENT[activeInfoKey] : null

  return (
    <div className="min-h-screen text-[#2c1810]">
      <HomeNavbar
        onScrollTo={handleScrollTo}
        onSignIn={onSignIn}
        onGetStarted={onGetStarted}
      />

      <main>
        <HeroSection
          onStartPlanning={onGetStarted}
          onExploreServices={() => handleScrollTo('services')}
        />
        <AboutSection />
        <ServicesSection />
        <HowItWorksSection />
        <WhyChooseSection />
      </main>

      <CtaAndFooter
        onGetStarted={onGetStarted}
        onScrollTo={handleScrollTo}
        onOpenInfoModal={setActiveInfoKey}
      />

      {/* Footer Info Modal (Help & Support, Privacy Policy, Terms & Conditions) */}
      {activeInfo && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#2c1810]/60 backdrop-blur-xs p-4"
          onClick={() => setActiveInfoKey(null)}
        >
          <div
            className="jaipur-card rounded-2xl max-w-lg w-full overflow-hidden shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="jaipur-card-header px-5 py-4 flex items-center justify-between">
              <h3 className="font-royal text-2xl font-bold text-[#7a1837]">{activeInfo.title}</h3>
              <button
                type="button"
                aria-label="Close dialog"
                onClick={() => setActiveInfoKey(null)}
                className="rounded-lg p-1 text-[#7c5647] hover:bg-[#fdf0f5] hover:text-[#7a1837] cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="p-5 space-y-4">
              <p className="text-xs sm:text-sm text-[#5c362c] leading-relaxed">{activeInfo.body}</p>
              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={() => setActiveInfoKey(null)}
                  className="rounded-xl bg-[#9f1d45] px-4 py-2 text-xs font-bold text-white hover:bg-[#7a1837] transition cursor-pointer"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
