import { useState } from 'react'
import {
  ArrowLeft,
  Building2,
  CheckCircle2,
  Heart,
  KeyRound,
  Lock,
  Mail,
  Phone,
  ShieldCheck,
  Sparkles,
  UserCheck,
  Users,
} from 'lucide-react'
import {
  confirmPasswordReset,
  fetchDevLatestOtp,
  loginAdmin,
  loginEmployee,
  loginOrganisation,
  loginWithOtp,
  onboardCouple,
  onboardGuest,
  registerOrganisation,
  requestOtp,
  requestPasswordReset,
  validateInvitationCode,
} from './authV1Api'

const IS_DEV = Boolean(import.meta.env?.DEV)

const ROLE_TABS = [
  {
    id: 'organisation',
    label: 'Organisation',
    icon: Building2,
    subtitle: 'Manage weddings, functions, staff, and guest invitations',
  },
  {
    id: 'employee',
    label: 'Employee',
    icon: UserCheck,
    subtitle: 'Access your assigned weddings, schedules, and responsibilities',
  },
  {
    id: 'couple',
    label: 'Bride / Groom',
    icon: Heart,
    subtitle: 'Access your personal wedding dashboard and guest list',
  },
  {
    id: 'guest',
    label: 'Relative / Guest',
    icon: Users,
    subtitle: 'View your wedding invitation, table assignment, and RSVP',
  },
  {
    id: 'admin',
    label: 'Admin',
    icon: ShieldCheck,
    subtitle: 'Platform oversight, organisation approvals, and security controls',
  },
]

export default function AuthExperience({ onAuthenticated, initialTab = 'organisation', sessionNotice }) {
  const startInReset = initialTab === 'reset'
  const [activeTab, setActiveTab] = useState(startInReset ? 'organisation' : initialTab)
  const [showReset, setShowReset] = useState(startInReset)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [info, setInfo] = useState(null)

  // Admin & Org login state
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  // Organisation registration sub-mode
  const [orgMode, setOrgMode] = useState('login') // 'login' | 'register'
  const [orgName, setOrgName] = useState('')
  const [orgCode, setOrgCode] = useState('')
  const [ownerName, setOwnerName] = useState('')
  const [orgCity, setOrgCity] = useState('Jaipur')
  const [orgPhone, setOrgPhone] = useState('')

  // Employee login state
  const [employeeCode, setEmployeeCode] = useState('')
  const [employeePassword, setEmployeePassword] = useState('')

  // Bride/Groom & Guest OTP/Invitation state
  const [otpFlowMode, setOtpFlowMode] = useState('onboard') // 'onboard' | 'returning'
  const [accessCode, setAccessCode] = useState('')
  const [invitePreview, setInvitePreview] = useState(null)
  const [channel, setChannel] = useState('sms')
  const [destination, setDestination] = useState('')
  const [otpSent, setOtpSent] = useState(false)
  const [otpCode, setOtpCode] = useState('')
  const [devOtp, setDevOtp] = useState(null)
  const [fullName, setFullName] = useState('')

  // Inline Password Reset state
  const [resetMode, setResetMode] = useState('request') // 'request' | 'confirm'
  const [resetEmail, setResetEmail] = useState('')
  const [resetToken, setResetToken] = useState('')
  const [newPassword, setNewPassword] = useState('')

  const switchTab = (tabId) => {
    setActiveTab(tabId)
    setShowReset(false)
    setError(null)
    setInfo(null)
    setAccessCode('')
    setDestination('')
    setFullName('')
    setInvitePreview(null)
    setOtpSent(false)
    setOtpCode('')
    setDevOtp(null)
  }

  const openInlineReset = (mode = 'request') => {
    setShowReset(true)
    setResetMode(mode)
    setError(null)
    setInfo(null)
  }

  const closeInlineReset = () => {
    setShowReset(false)
    setError(null)
    setInfo(null)
  }

  const handleAdminSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const res = await loginAdmin(email, password)
      onAuthenticated(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleOrgSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    setInfo(null)
    try {
      if (orgMode === 'login') {
        const res = await loginOrganisation(email, password)
        onAuthenticated(res)
      } else {
        const res = await registerOrganisation({
          name: orgName,
          org_code: orgCode,
          owner_name: ownerName,
          email,
          password,
          city: orgCity,
          contact_phone: orgPhone || null,
        })
        setInfo(
          `Registered "${res.organisation.name}" (Code: ${res.organisation.org_code}). Status: PENDING_APPROVAL. Sign in to track approval status once ready.`
        )
        setOrgMode('login')
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleEmployeeSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const res = await loginEmployee(employeeCode, employeePassword)
      onAuthenticated(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleValidateInvitation = async () => {
    setLoading(true)
    setError(null)
    setInfo(null)
    try {
      const preview = await validateInvitationCode(accessCode)
      if (activeTab === 'couple' && !['bride', 'groom'].includes(preview.invite_type)) {
        throw new Error('This access code is for a guest. Please use the Relative / Guest portal.')
      }
      if (activeTab === 'guest' && preview.invite_type !== 'guest') {
        throw new Error('This access code is for a Bride or Groom. Please use the Bride / Groom portal.')
      }
      setInvitePreview(preview)
      if (preview.allowed_channels?.length && !preview.allowed_channels.includes(channel)) {
        setChannel(preview.allowed_channels[0])
      }
      setInfo(
        `Invitation verified for ${preview.intended_name} (${preview.invite_type.toUpperCase()}) · ${preview.wedding_title}`
      )
    } catch (err) {
      setInvitePreview(null)
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleSendOtp = async () => {
    setLoading(true)
    setError(null)
    setInfo(null)
    setDevOtp(null)
    try {
      let resolvedInvite = invitePreview
      if (otpFlowMode === 'onboard') {
        resolvedInvite = await validateInvitationCode(accessCode.trim())
        if (activeTab === 'couple' && !['bride', 'groom'].includes(resolvedInvite.invite_type)) {
          throw new Error('This access code is for a guest. Please use the Relative / Guest portal.')
        }
        if (activeTab === 'guest' && resolvedInvite.invite_type !== 'guest') {
          throw new Error('This access code is for a Bride or Groom. Please use the Bride / Groom portal.')
        }
        setInvitePreview(resolvedInvite)
      }
      const purpose =
        otpFlowMode === 'returning'
          ? 'otp_login'
          : activeTab === 'guest'
            ? 'guest_onboard'
            : `${resolvedInvite?.invite_type || 'bride'}_onboard`

      const cleanDest = destination.trim()
      const res = await requestOtp({
        destination: cleanDest,
        channel,
        purpose,
        access_code: otpFlowMode === 'onboard' ? accessCode.trim() : null,
      })
      setOtpSent(true)
      setOtpCode('')
      if (IS_DEV) {
        try {
          const latest = await fetchDevLatestOtp(cleanDest, channel)
          if (latest?.available && latest?.code) {
            setDevOtp(latest)
          }
        } catch {
          // Ignore dev-only OTP lookup errors when non-dev backend is active
        }
      }
      setInfo(
        `OTP sent via ${channel === 'sms' ? 'SMS' : 'Email'} to ${cleanDest} (expires in ${res.expires_in_minutes} min). Enter the 6-digit code below.`
      )
    } catch (err) {
      setOtpSent(false)
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleCompleteOtp = async (e) => {
    e.preventDefault()
    if (!otpSent) {
      await handleSendOtp()
      return
    }
    const cleanOtp = otpCode.trim()
    if (!cleanOtp) {
      setError('Please enter the 6-digit OTP printed in the backend terminal.')
      return
    }
    setLoading(true)
    setError(null)
    try {
      let res
      if (otpFlowMode === 'returning') {
        res = await loginWithOtp({ destination: destination.trim(), channel, otp_code: cleanOtp })
      } else if (activeTab === 'couple') {
        res = await onboardCouple({
          access_code: accessCode.trim(),
          destination: destination.trim(),
          channel,
          otp_code: cleanOtp,
          full_name: fullName.trim() || null,
        })
      } else {
        res = await onboardGuest({
          access_code: accessCode.trim(),
          destination: destination.trim(),
          channel,
          otp_code: cleanOtp,
          full_name: fullName.trim() || null,
        })
      }
      onAuthenticated(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handlePasswordResetSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    setInfo(null)
    try {
      if (resetMode === 'request' && activeTab !== 'employee') {
        const res = await requestPasswordReset(resetEmail)
        setInfo(res.message)
      } else {
        const res = await confirmPasswordReset(resetToken, newPassword)
        setInfo(res.message)
        setResetToken('')
        setNewPassword('')
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const currentTabMeta = ROLE_TABS.find((t) => t.id === activeTab) || ROLE_TABS[0]
  const isEmployeeReset = activeTab === 'employee'

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      {/* Left: Role Portal Selector */}
      <aside className="lg:col-span-4 jaipur-card rounded-2xl overflow-hidden">
        <div className="jaipur-card-header px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-[#9f1d45] to-[#c96228] text-[#fffaf2] flex items-center justify-center shadow-xs">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h2 className="font-royal text-xl font-bold text-[#7a1837] leading-tight">
                Select Your Portal
              </h2>
              <p className="text-[11px] text-[#7c5647]">
                Choose your Shunya role to continue
              </p>
            </div>
          </div>
        </div>

        <div className="p-4 space-y-2">
          {ROLE_TABS.map((tab) => {
            const Icon = tab.icon
            const active = activeTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => switchTab(tab.id)}
                className={`w-full text-left rounded-xl border px-4 py-3 transition flex items-center gap-3 cursor-pointer ${
                  active
                    ? 'border-[#9f1d45] bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                    : 'border-[#e6cab6] bg-[#fffaf4] text-[#4b231b] hover:bg-[#fdf0f5]'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="text-xs font-bold">{tab.label}</span>
              </button>
            )
          })}
        </div>
      </aside>

      {/* Right: Active Role Auth Form (with inline Forgot / Reset Password) */}
      <section className="lg:col-span-8 jaipur-card rounded-2xl overflow-hidden">
        <div className="jaipur-card-header px-6 py-4 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-[#fdf0f5] border border-[#e5a3ba] text-[#9f1d45] flex items-center justify-center">
              {showReset ? <KeyRound className="h-4 w-4" /> : <Lock className="h-4 w-4" />}
            </div>
            <div>
              <h2 className="font-royal text-2xl font-bold text-[#7a1837] leading-tight">
                {showReset
                  ? `${currentTabMeta.label} Password Reset`
                  : `${currentTabMeta.label} Sign In`}
              </h2>
              <p className="text-xs text-[#7c5647]">
                {showReset
                  ? isEmployeeReset
                    ? 'Use the one-time reset token issued by your Organisation admin'
                    : 'Recover access to your account securely'
                  : currentTabMeta.subtitle}
              </p>
            </div>
          </div>

          {showReset && (
            <button
              type="button"
              onClick={closeInlineReset}
              className="inline-flex items-center gap-1 rounded-xl border border-[#dfbfa8] bg-white px-3 py-1.5 text-xs font-semibold text-[#7a1837] hover:bg-[#fdf0f5] transition cursor-pointer shrink-0"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Back to Sign In
            </button>
          )}
        </div>

        <div className="p-6 space-y-4">
          {sessionNotice && (
            <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
              {sessionNotice}
            </div>
          )}
          {error && (
            <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-xs text-red-800 font-medium">
              {error}
            </div>
          )}
          {info && (
            <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900 flex items-start gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
              <span>{info}</span>
            </div>
          )}

          {/* INLINE PASSWORD RESET PANEL (inside Organisation, Employee, or Admin login) */}
          {showReset ? (
            <div className="space-y-4">
              {!isEmployeeReset && (
                <div className="inline-flex rounded-xl border border-[#dfbda7] bg-[#f7e7da]/70 p-1 text-xs w-full max-w-sm">
                  <button
                    type="button"
                    onClick={() => {
                      setResetMode('request')
                      setError(null)
                    }}
                    className={`flex-1 rounded-lg py-1.5 font-semibold cursor-pointer ${
                      resetMode === 'request'
                        ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0]'
                        : 'text-[#6c4134]'
                    }`}
                  >
                    Request Reset Link
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setResetMode('confirm')
                      setError(null)
                    }}
                    className={`flex-1 rounded-lg py-1.5 font-semibold cursor-pointer ${
                      resetMode === 'confirm'
                        ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0]'
                        : 'text-[#6c4134]'
                    }`}
                  >
                    Confirm Reset Token
                  </button>
                </div>
              )}

              <form onSubmit={handlePasswordResetSubmit} className="space-y-3">
                {!isEmployeeReset && resetMode === 'request' ? (
                  <>
                    <p className="text-xs text-[#7c5647]">
                      Enter your registered <strong>{currentTabMeta.label}</strong> email to receive a
                      single-use password reset token.
                    </p>
                    <label className="block text-xs max-w-md">
                      <span className="font-semibold text-[#5a2b20]">Registered Email</span>
                      <input
                        type="email"
                        required
                        value={resetEmail}
                        onChange={(e) => setResetEmail(e.target.value)}
                        placeholder={
                          activeTab === 'admin' ? 'admin@shunya.in' : 'owner@organisation.in'
                        }
                        className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                      />
                    </label>
                    <button
                      type="submit"
                      disabled={loading}
                      className="rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-5 py-2.5 text-xs font-bold text-[#fff8f0] cursor-pointer"
                    >
                      {loading ? 'Sending...' : 'Send Reset Link'}
                    </button>
                  </>
                ) : (
                  <>
                    {isEmployeeReset && (
                      <p className="text-xs text-[#7c5647] bg-[#fffaf4] border border-[#e6cab6] rounded-xl p-3">
                        Employee password resets are initiated by your <strong>Organisation Admin</strong>.
                        Paste the single-use reset token provided by your organisation to set a new password.
                      </p>
                    )}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <label className="block text-xs">
                        <span className="font-semibold text-[#5a2b20]">Single-Use Reset Token</span>
                        <input
                          required
                          value={resetToken}
                          onChange={(e) => setResetToken(e.target.value)}
                          placeholder="Paste reset token"
                          className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-mono"
                        />
                      </label>
                      <label className="block text-xs">
                        <span className="font-semibold text-[#5a2b20]">New Password</span>
                        <input
                          type="password"
                          required
                          value={newPassword}
                          onChange={(e) => setNewPassword(e.target.value)}
                          placeholder="Min 8 chars, upper, lower & digit"
                          className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                        />
                      </label>
                    </div>
                    <button
                      type="submit"
                      disabled={loading}
                      className="rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-5 py-2.5 text-xs font-bold text-[#fff8f0] cursor-pointer"
                    >
                      {loading ? 'Updating...' : 'Confirm New Password'}
                    </button>
                  </>
                )}
              </form>
            </div>
          ) : (
            <>
              {/* 1. ORGANISATION LOGIN / REGISTRATION */}
              {activeTab === 'organisation' && (
                <div className="space-y-4">
                  <div className="inline-flex rounded-xl border border-[#dfbda7] bg-[#f7e7da]/70 p-1 text-xs w-full max-w-sm">
                    <button
                      type="button"
                      onClick={() => {
                        setOrgMode('login')
                        setError(null)
                      }}
                      className={`flex-1 rounded-lg py-1.5 font-semibold cursor-pointer ${
                        orgMode === 'login'
                          ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0]'
                          : 'text-[#6c4134]'
                      }`}
                    >
                      Organisation Sign In
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setOrgMode('register')
                        setError(null)
                      }}
                      className={`flex-1 rounded-lg py-1.5 font-semibold cursor-pointer ${
                        orgMode === 'register'
                          ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0]'
                          : 'text-[#6c4134]'
                      }`}
                    >
                      Register Organisation
                    </button>
                  </div>

                  <form onSubmit={handleOrgSubmit} className="space-y-3.5">
                    {orgMode === 'register' && (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <label className="block text-xs">
                          <span className="font-semibold text-[#5a2b20]">Organisation Name</span>
                          <input
                            required
                            value={orgName}
                            onChange={(e) => setOrgName(e.target.value)}
                            placeholder="Royal Bandhan Events"
                            className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                          />
                        </label>
                        <label className="block text-xs">
                          <span className="font-semibold text-[#5a2b20]">
                            Unique Org Code (2–8 chars, e.g. RBE)
                          </span>
                          <input
                            required
                            value={orgCode}
                            onChange={(e) => setOrgCode(e.target.value.toUpperCase())}
                            placeholder="RBE"
                            maxLength={8}
                            className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs uppercase"
                          />
                        </label>
                        <label className="block text-xs">
                          <span className="font-semibold text-[#5a2b20]">Owner / Primary Admin Name</span>
                          <input
                            required
                            value={ownerName}
                            onChange={(e) => setOwnerName(e.target.value)}
                            placeholder="Meera Rathore"
                            className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                          />
                        </label>
                        <label className="block text-xs">
                          <span className="font-semibold text-[#5a2b20]">City</span>
                          <input
                            value={orgCity}
                            onChange={(e) => setOrgCity(e.target.value)}
                            placeholder="Jaipur"
                            className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                          />
                        </label>
                        <label className="block text-xs sm:col-span-2">
                          <span className="font-semibold text-[#5a2b20]">Contact Phone (Optional)</span>
                          <input
                            value={orgPhone}
                            onChange={(e) => setOrgPhone(e.target.value)}
                            placeholder="+919876543210"
                            className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                          />
                        </label>
                      </div>
                    )}

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <label className="block text-xs">
                        <span className="font-semibold text-[#5a2b20]">Organisation Email</span>
                        <input
                          type="email"
                          required
                          list={IS_DEV && orgMode === 'login' ? 'dev-org-emails' : undefined}
                          value={email}
                          onChange={(e) => setEmail(e.target.value)}
                          placeholder={orgMode === 'login' ? 'org@shunya.test' : 'owner@royalbandhan.in'}
                          className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                        />
                        {IS_DEV && orgMode === 'login' && (
                          <datalist id="dev-org-emails">
                            <option value="org@shunya.test">Royal Bandhan Events (Test Org · pw: 12345)</option>
                          </datalist>
                        )}
                      </label>
                      <label className="block text-xs">
                        <span className="font-semibold text-[#5a2b20]">Password</span>
                        <input
                          type="password"
                          required
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          placeholder={orgMode === 'login' ? '12345' : 'Min 8 chars, upper, lower & digit'}
                          className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                        />
                      </label>
                    </div>

                    {IS_DEV && orgMode === 'login' && (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e6cab6] bg-[#fffaf4] px-3 py-2 text-[11px] text-[#7c5647]">
                        <span>
                          Test ID: <code className="font-mono font-bold text-[#7a1837]">org@shunya.test</code> · Password:{' '}
                          <code className="font-mono font-bold text-[#7a1837]">12345</code>
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            setEmail('org@shunya.test')
                            setPassword('12345')
                          }}
                          className="font-bold text-[#9f1d45] hover:underline cursor-pointer"
                        >
                          Use Test ID
                        </button>
                      </div>
                    )}

                    {orgMode === 'register' && (
                      <p className="text-[11px] text-[#7c5647]">
                        New organisations begin in <strong>PENDING_APPROVAL</strong> status until approved by a Shunya Admin.
                      </p>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                      <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-5 py-2.5 text-xs font-bold text-[#fff8f0] shadow-xs disabled:opacity-60 cursor-pointer"
                      >
                        {loading
                          ? 'Please wait...'
                          : orgMode === 'login'
                            ? 'Sign In to Organisation'
                            : 'Submit Organisation Registration'}
                      </button>
                      {orgMode === 'login' && (
                        <button
                          type="button"
                          onClick={() => openInlineReset('request')}
                          className="text-xs font-semibold text-[#9f1d45] hover:underline cursor-pointer"
                        >
                          Forgot / Reset password?
                        </button>
                      )}
                    </div>
                  </form>
                </div>
              )}

              {/* 2. EMPLOYEE LOGIN */}
              {activeTab === 'employee' && (
                <form onSubmit={handleEmployeeSubmit} className="space-y-4">
                  <p className="text-xs text-[#7c5647] bg-[#fffaf4] border border-[#e6cab6] rounded-xl p-3">
                    Sign in with the unique <strong>Employee ID</strong> issued by your organisation
                    (format <code className="font-mono font-bold">ORGCODE-0001</code>).
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <label className="block text-xs">
                      <span className="font-semibold text-[#5a2b20]">Employee ID</span>
                      <input
                        required
                        list={IS_DEV ? 'dev-emp-ids' : undefined}
                        value={employeeCode}
                        onChange={(e) => setEmployeeCode(e.target.value.toUpperCase())}
                        placeholder="RBE-0001"
                        className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-mono uppercase"
                      />
                      {IS_DEV && (
                        <datalist id="dev-emp-ids">
                          <option value="RBE-0001">Aarav Sharma (Test Employee · pw: 12345)</option>
                        </datalist>
                      )}
                    </label>
                    <label className="block text-xs">
                      <span className="font-semibold text-[#5a2b20]">Password</span>
                      <input
                        type="password"
                        required
                        value={employeePassword}
                        onChange={(e) => setEmployeePassword(e.target.value)}
                        placeholder="12345"
                        className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                      />
                    </label>
                  </div>
                  {IS_DEV && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e6cab6] bg-[#fffaf4] px-3 py-2 text-[11px] text-[#7c5647]">
                      <span>
                        Test Employee ID: <code className="font-mono font-bold text-[#7a1837]">RBE-0001</code> · Password:{' '}
                        <code className="font-mono font-bold text-[#7a1837]">12345</code>
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setEmployeeCode('RBE-0001')
                          setEmployeePassword('12345')
                        }}
                        className="font-bold text-[#0f766e] hover:underline cursor-pointer"
                      >
                        Use Test ID
                      </button>
                    </div>
                  )}
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <button
                      type="submit"
                      disabled={loading}
                      className="rounded-xl bg-gradient-to-r from-[#0d9488] to-[#1f2a68] px-5 py-2.5 text-xs font-bold text-[#fff8f0] shadow-xs disabled:opacity-60 cursor-pointer"
                    >
                      {loading ? 'Signing in...' : 'Employee Sign In'}
                    </button>
                    <button
                      type="button"
                      onClick={() => openInlineReset('confirm')}
                      className="text-xs font-semibold text-[#0f766e] hover:underline cursor-pointer"
                    >
                      Forgot / Reset password?
                    </button>
                  </div>
                </form>
              )}

              {/* 3 & 4. BRIDE/GROOM AND GUEST INVITATION + OTP */}
              {(activeTab === 'couple' || activeTab === 'guest') && (
                <div className="space-y-4">
                  <div className="inline-flex rounded-xl border border-[#dfbda7] bg-[#f7e7da]/70 p-1 text-xs w-full max-w-md">
                    <button
                      type="button"
                      onClick={() => {
                        setOtpFlowMode('onboard')
                        setOtpSent(false)
                        setOtpCode('')
                        setDevOtp(null)
                        setInfo(null)
                        setError(null)
                      }}
                      className={`flex-1 rounded-lg py-1.5 font-semibold cursor-pointer ${
                        otpFlowMode === 'onboard'
                          ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0]'
                          : 'text-[#6c4134]'
                      }`}
                    >
                      {activeTab === 'couple' ? 'Accept Bride/Groom Invite' : 'Join Wedding with Access Code'}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setOtpFlowMode('returning')
                        setOtpSent(false)
                        setOtpCode('')
                        setDevOtp(null)
                        setInfo(null)
                        setError(null)
                      }}
                      className={`flex-1 rounded-lg py-1.5 font-semibold cursor-pointer ${
                        otpFlowMode === 'returning'
                          ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0]'
                          : 'text-[#6c4134]'
                      }`}
                    >
                      Returning OTP Sign In
                    </button>
                  </div>

                  {otpFlowMode === 'onboard' && (
                    <div className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-4 space-y-3">
                      <div className="flex flex-wrap items-end gap-2">
                        <label className="flex-1 min-w-[200px] block text-xs">
                          <span className="font-semibold text-[#5a2b20]">
                            {activeTab === 'couple'
                              ? 'Individual Bride / Groom Invitation Code'
                              : 'Individual Guest Wedding Access Code'}
                          </span>
                          <input
                            list={
                              IS_DEV
                                ? activeTab === 'couple'
                                  ? 'dev-couple-codes'
                                  : 'dev-guest-codes'
                                : undefined
                            }
                            value={accessCode}
                            onChange={(e) => {
                              setAccessCode(e.target.value.toUpperCase())
                              setInvitePreview(null)
                              if (otpSent) {
                                setOtpSent(false)
                                setOtpCode('')
                                setDevOtp(null)
                              }
                            }}
                            placeholder={
                              activeTab === 'couple' ? 'RBEBR-TEST-0001' : 'RBEGU-TEST-0001'
                            }
                            className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-mono uppercase"
                          />
                          {IS_DEV && activeTab === 'couple' && (
                            <datalist id="dev-couple-codes">
                              <option value="RBEBR-TEST-0001">Diya Kapoor (Bride · +919800004444)</option>
                              <option value="RBEGR-TEST-0001">Kabir Malhotra (Groom · +919800005555)</option>
                            </datalist>
                          )}
                          {IS_DEV && activeTab === 'guest' && (
                            <datalist id="dev-guest-codes">
                              <option value="RBEGU-TEST-0001">Rajesh Uncle (Guest · +919800003333)</option>
                            </datalist>
                          )}
                        </label>
                        <button
                          type="button"
                          disabled={loading || !accessCode.trim()}
                          onClick={handleValidateInvitation}
                          className="rounded-xl border border-[#9f1d45] bg-[#fdf0f5] px-4 py-2 text-xs font-bold text-[#9f1d45] hover:bg-[#9f1d45] hover:text-white transition disabled:opacity-50 cursor-pointer"
                        >
                          Verify Code
                        </button>
                      </div>

                      {invitePreview && (
                        <div className="rounded-lg bg-white border border-emerald-200 px-3 py-2 text-[11px] text-[#4b231b]">
                          <strong>{invitePreview.wedding_title}</strong> ({invitePreview.couple_names}) · Invited as{' '}
                          <span className="uppercase font-bold text-[#9f1d45]">{invitePreview.invite_type}</span> ·
                          Verify contact matching <code>{invitePreview.masked_destination}</code>
                        </div>
                      )}
                    </div>
                  )}

                  <form onSubmit={handleCompleteOtp} className="space-y-3">
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <label className="block text-xs">
                        <span className="font-semibold text-[#5a2b20]">Channel</span>
                        <select
                          value={channel}
                          onChange={(e) => {
                            setChannel(e.target.value)
                            setOtpSent(false)
                            setOtpCode('')
                            setDevOtp(null)
                            setInfo(null)
                            setError(null)
                          }}
                          className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                        >
                          <option value="sms">Phone (SMS OTP)</option>
                          <option value="email">Email OTP</option>
                        </select>
                      </label>
                      <label className="block text-xs sm:col-span-2">
                        <span className="font-semibold text-[#5a2b20] inline-flex items-center gap-1">
                          {channel === 'sms' ? <Phone className="h-3 w-3" /> : <Mail className="h-3 w-3" />}
                          {channel === 'sms' ? 'Phone Number' : 'Email Address'}
                        </span>
                        <div className="mt-1 flex gap-2">
                          <input
                            required
                            list={
                              IS_DEV
                                ? activeTab === 'couple'
                                  ? 'dev-couple-contacts'
                                  : 'dev-guest-contacts'
                                : undefined
                            }
                            value={destination}
                            onChange={(e) => {
                              setDestination(e.target.value)
                              if (otpSent) {
                                setOtpSent(false)
                                setOtpCode('')
                                setDevOtp(null)
                              }
                            }}
                            placeholder={
                              channel === 'sms'
                                ? activeTab === 'couple'
                                  ? '+919800001111'
                                  : '+919800003333'
                                : activeTab === 'couple'
                                  ? 'bride@shunya.test'
                                  : 'guest@shunya.test'
                            }
                            className="flex-1 rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                          />
                          {IS_DEV && activeTab === 'couple' && (
                            <datalist id="dev-couple-contacts">
                              {channel === 'sms' ? (
                                <>
                                  <option value="+919800001111">Ananya (Returning Bride)</option>
                                  <option value="+919800002222">Vikram (Returning Groom)</option>
                                  <option value="+919800004444">Diya (Invite RBEBR-TEST-0001)</option>
                                  <option value="+919800005555">Kabir (Invite RBEGR-TEST-0001)</option>
                                </>
                              ) : (
                                <>
                                  <option value="bride@shunya.test">Ananya (Returning Bride)</option>
                                  <option value="groom@shunya.test">Vikram (Returning Groom)</option>
                                  <option value="diya@shunya.test">Diya (Invite RBEBR-TEST-0001)</option>
                                  <option value="kabir@shunya.test">Kabir (Invite RBEGR-TEST-0001)</option>
                                </>
                              )}
                            </datalist>
                          )}
                          {IS_DEV && activeTab === 'guest' && (
                            <datalist id="dev-guest-contacts">
                              {channel === 'sms' ? (
                                <option value="+919800003333">Rajesh Uncle (Guest · Invite RBEGU-TEST-0001)</option>
                              ) : (
                                <option value="guest@shunya.test">Rajesh Uncle (Guest · Invite RBEGU-TEST-0001)</option>
                              )}
                            </datalist>
                          )}
                          <button
                            type="button"
                            disabled={
                              loading ||
                              !destination.trim() ||
                              (otpFlowMode === 'onboard' && !accessCode.trim())
                            }
                            onClick={handleSendOtp}
                            className="rounded-xl border border-[#c96228] bg-[#fff4ec] px-3.5 py-2 text-xs font-bold text-[#9f1d45] hover:bg-[#9f1d45] hover:text-white transition disabled:opacity-50 cursor-pointer shrink-0"
                          >
                            {otpSent ? 'Resend OTP' : 'Send OTP'}
                          </button>
                        </div>
                      </label>
                    </div>

                    {otpFlowMode === 'onboard' && (
                      <label className="block text-xs">
                        <span className="font-semibold text-[#5a2b20]">Your Display Name (Optional)</span>
                        <input
                          value={fullName}
                          onChange={(e) => setFullName(e.target.value)}
                          placeholder="Leave blank to use invited name"
                          className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                        />
                      </label>
                    )}

                    {otpSent && (
                      <div className="rounded-xl border border-[#e6cab6] bg-[#fffaf4] p-4 space-y-3">
                        {IS_DEV && devOtp?.available && devOtp?.code && (
                          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950">
                            <span>
                              Local Dev {devOtp.channel === 'email' ? 'Email' : 'SMS'} OTP:{' '}
                              <code className="font-mono font-bold text-[#7a1837] tracking-widest bg-white px-2 py-0.5 rounded border border-amber-300">
                                {devOtp.code}
                              </code>
                            </span>
                            <button
                              type="button"
                              onClick={() => setOtpCode(devOtp.code)}
                              className="rounded-lg bg-[#9f1d45] px-2.5 py-1 text-[11px] font-bold text-white hover:brightness-105 cursor-pointer"
                            >
                              Fill OTP
                            </button>
                          </div>
                        )}
                        <div className="flex flex-wrap items-end gap-3">
                          <label className="block text-xs w-56">
                            <span className="font-semibold text-[#5a2b20]">6-Digit OTP Code</span>
                            <input
                              required
                              autoFocus
                              inputMode="numeric"
                              value={otpCode}
                              onChange={(e) => setOtpCode(e.target.value)}
                              placeholder="Enter 6-digit OTP"
                              maxLength={8}
                              className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-mono tracking-widest"
                            />
                          </label>
                          <button
                            type="submit"
                            disabled={loading || !otpCode.trim()}
                            className="rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-5 py-2.5 text-xs font-bold text-[#fff8f0] shadow-xs disabled:opacity-60 cursor-pointer"
                          >
                            {loading
                              ? 'Verifying...'
                              : otpFlowMode === 'returning'
                                ? 'Verify & Sign In'
                                : 'Verify OTP & Join Wedding'}
                          </button>
                        </div>
                      </div>
                    )}
                    {IS_DEV && (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e6cab6] bg-[#fffaf4] px-3 py-2 text-[11px] text-[#7c5647]">
                        {activeTab === 'couple' ? (
                          <>
                            <span>
                              {otpFlowMode === 'returning' ? (
                                <>
                                  Test Bride: <code className="font-mono font-bold text-[#7a1837]">+919800001111</code> · Groom:{' '}
                                  <code className="font-mono font-bold text-[#7a1837]">+919800002222</code>
                                </>
                              ) : (
                                <>
                                  Test Invite: <code className="font-mono font-bold text-[#7a1837]">RBEBR-TEST-0001</code> · Phone:{' '}
                                  <code className="font-mono font-bold text-[#7a1837]">+919800004444</code>
                                </>
                              )}
                            </span>
                            <button
                              type="button"
                              onClick={() => {
                                setChannel('sms')
                                setOtpSent(false)
                                setOtpCode('')
                                setDevOtp(null)
                                setInfo(null)
                                setError(null)
                                if (otpFlowMode === 'returning') {
                                  setDestination('+919800001111')
                                } else {
                                  setAccessCode('RBEBR-TEST-0001')
                                  setDestination('+919800004444')
                                }
                              }}
                              className="font-bold text-[#9f1d45] hover:underline cursor-pointer"
                            >
                              Use Test ID
                            </button>
                          </>
                        ) : (
                          <>
                            <span>
                              {otpFlowMode === 'returning' ? (
                                <>
                                  Test Guest: <code className="font-mono font-bold text-[#7a1837]">+919800003333</code>
                                </>
                              ) : (
                                <>
                                  Test Code: <code className="font-mono font-bold text-[#7a1837]">RBEGU-TEST-0001</code> · Phone:{' '}
                                  <code className="font-mono font-bold text-[#7a1837]">+919800003333</code>
                                </>
                              )}
                            </span>
                            <button
                              type="button"
                              onClick={() => {
                                setChannel('sms')
                                setOtpSent(false)
                                setOtpCode('')
                                setDevOtp(null)
                                setInfo(null)
                                setError(null)
                                if (otpFlowMode === 'returning') {
                                  setDestination('+919800003333')
                                } else {
                                  setAccessCode('RBEGU-TEST-0001')
                                  setDestination('+919800003333')
                                }
                              }}
                              className="font-bold text-[#9f1d45] hover:underline cursor-pointer"
                            >
                              Use Test ID
                            </button>
                          </>
                        )}
                      </div>
                    )}
                  </form>
                </div>
              )}

              {/* 5. ADMIN LOGIN */}
              {activeTab === 'admin' && (
                <form onSubmit={handleAdminSubmit} className="space-y-4">
                  <p className="text-xs text-[#7c5647] bg-[#fffaf4] border border-[#e6cab6] rounded-xl p-3">
                    Platform Admin accounts are provisioned via secure server configuration. Public
                    admin registration is disabled.
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <label className="block text-xs">
                      <span className="font-semibold text-[#5a2b20]">Admin Email</span>
                      <input
                        type="email"
                        required
                        list={IS_DEV ? 'dev-admin-emails' : undefined}
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="admin@shunya.test"
                        className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                      />
                      {IS_DEV && (
                        <datalist id="dev-admin-emails">
                          <option value="admin@shunya.test">Shunya Test Admin (pw: 12345)</option>
                        </datalist>
                      )}
                    </label>
                    <label className="block text-xs">
                      <span className="font-semibold text-[#5a2b20]">Password</span>
                      <input
                        type="password"
                        required
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder="12345"
                        className="mt-1 w-full rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs"
                      />
                    </label>
                  </div>
                  {IS_DEV && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e6cab6] bg-[#fffaf4] px-3 py-2 text-[11px] text-[#7c5647]">
                      <span>
                        Test Admin ID: <code className="font-mono font-bold text-[#7a1837]">admin@shunya.test</code> · Password:{' '}
                        <code className="font-mono font-bold text-[#7a1837]">12345</code>
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setEmail('admin@shunya.test')
                          setPassword('12345')
                        }}
                        className="font-bold text-[#1f2a68] hover:underline cursor-pointer"
                      >
                        Use Test ID
                      </button>
                    </div>
                  )}
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <button
                      type="submit"
                      disabled={loading}
                      className="rounded-xl bg-gradient-to-r from-[#1f2a68] to-[#5b21b6] px-5 py-2.5 text-xs font-bold text-[#fff8f0] shadow-xs disabled:opacity-60 cursor-pointer"
                    >
                      {loading ? 'Signing in...' : 'Admin Sign In'}
                    </button>
                    <button
                      type="button"
                      onClick={() => openInlineReset('request')}
                      className="text-xs font-semibold text-[#1f2a68] hover:underline cursor-pointer"
                    >
                      Forgot / Reset password?
                    </button>
                  </div>
                </form>
              )}
            </>
          )}
        </div>
      </section>
    </div>
  )
}
