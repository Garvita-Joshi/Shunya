import { useEffect, useState } from 'react'
import {
  Building2,
  Heart,
  KeyRound,
  Lock,
  ShieldCheck,
  Sparkles,
  UserCheck,
  UserPlus,
  Users,
} from 'lucide-react'
import { fetchDemoAccounts, loginUser, registerUser, setStoredToken } from './platformApi'

const ROLE_META = {
  admin: { icon: ShieldCheck, badge: 'bg-[#1f2a68]/10 text-[#1f2a68] border-[#1f2a68]/25' },
  organisation: { icon: Building2, badge: 'bg-[#9f1d45]/10 text-[#9f1d45] border-[#9f1d45]/25' },
  employee: { icon: UserCheck, badge: 'bg-[#0d9488]/10 text-[#0f766e] border-[#0d9488]/25' },
  couple: { icon: Heart, badge: 'bg-[#d97706]/10 text-[#b45309] border-[#d97706]/30' },
  guest: { icon: Users, badge: 'bg-[#db2777]/10 text-[#be185d] border-[#db2777]/25' },
}

export default function AuthPortal({ onAuthenticated }) {
  const [mode, setMode] = useState('login') // 'login' | 'register'
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [phone, setPhone] = useState('')
  const [regRole, setRegRole] = useState('guest')
  const [invitationCode, setInvitationCode] = useState('SHARMA-F01-101')
  const [demoAccounts, setDemoAccounts] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetchDemoAccounts()
      .then((res) => setDemoAccounts(res.accounts || []))
      .catch(() => {})
  }, [])

  const performLogin = async (loginEmail, loginPassword) => {
    setLoading(true)
    setError(null)
    try {
      const res = await loginUser(loginEmail, loginPassword)
      setStoredToken(res.access_token)
      onAuthenticated(res.user)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (mode === 'login') {
      await performLogin(email, password)
    } else {
      setLoading(true)
      setError(null)
      try {
        const res = await registerUser({
          email,
          password,
          full_name: fullName,
          role: regRole,
          phone,
          invitation_code: regRole === 'guest' ? invitationCode : null,
        })
        setStoredToken(res.access_token)
        onAuthenticated(res.user)
      } catch (err) {
        setError(err.message)
      } finally {
        setLoading(false)
      }
    }
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      {/* Left: Sign In / Register Card */}
      <section className="lg:col-span-5 jaipur-card rounded-2xl overflow-hidden">
        <div className="jaipur-card-header px-5 py-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-[#9f1d45] to-[#c96228] text-[#fffaf2] flex items-center justify-center shadow-xs">
              <Lock className="h-4 w-4" />
            </div>
            <div>
              <h2 className="font-royal text-xl font-bold text-[#7a1837] leading-tight">
                {mode === 'login' ? 'Royal Platform Sign In' : 'Guest / Couple Registration'}
              </h2>
              <p className="text-[11px] text-[#7c5647]">
                Role-based access for Admins, Organisations, Staff, Couples &amp; Guests
              </p>
            </div>
          </div>
        </div>

        <div className="p-5 space-y-4">
          <div className="inline-flex rounded-xl border border-[#dfbda7] bg-[#f7e7da]/70 p-1 text-xs w-full">
            <button
              type="button"
              onClick={() => {
                setMode('login')
                setError(null)
              }}
              className={`flex-1 rounded-lg py-1.5 font-semibold transition cursor-pointer ${
                mode === 'login'
                  ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                  : 'text-[#6c4134] hover:text-[#7a1837]'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register')
                setError(null)
              }}
              className={`flex-1 rounded-lg py-1.5 font-semibold transition cursor-pointer ${
                mode === 'register'
                  ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                  : 'text-[#6c4134] hover:text-[#7a1837]'
              }`}
            >
              Register (Guest / Couple)
            </button>
          </div>

          {error && (
            <div className="rounded-xl border border-red-300 bg-red-50 px-3.5 py-2.5 text-xs text-red-800">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3 text-xs">
            {mode === 'register' && (
              <>
                <div>
                  <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                    Full Name
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g., Meera Sharma"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full rounded-xl border border-[#dfbfa8] bg-white px-3 py-2 text-xs text-[#3b1521] focus:border-[#9f1d45] focus:outline-none"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Account Role
                    </label>
                    <select
                      value={regRole}
                      onChange={(e) => setRegRole(e.target.value)}
                      className="w-full rounded-xl border border-[#dfbfa8] bg-white px-3 py-2 text-xs text-[#3b1521]"
                    >
                      <option value="guest">Relative / Guest</option>
                      <option value="couple">Bride / Groom</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Phone (Optional)
                    </label>
                    <input
                      type="text"
                      placeholder="+91 98290 ..."
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      className="w-full rounded-xl border border-[#dfbfa8] bg-white px-3 py-2 text-xs text-[#3b1521]"
                    />
                  </div>
                </div>
                {regRole === 'guest' && (
                  <div>
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Wedding Invitation Code
                    </label>
                    <input
                      type="text"
                      value={invitationCode}
                      onChange={(e) => setInvitationCode(e.target.value)}
                      className="w-full rounded-xl border border-[#dfbfa8] bg-white px-3 py-2 font-mono text-xs text-[#3b1521]"
                    />
                  </div>
                )}
              </>
            )}

            <div>
              <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                Email Address
              </label>
              <input
                type="email"
                required
                placeholder="name@royalbandhan.in"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-[#dfbfa8] bg-white px-3 py-2 text-xs text-[#3b1521] focus:border-[#9f1d45] focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                Password
              </label>
              <input
                type="password"
                required
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-[#dfbfa8] bg-white px-3 py-2 text-xs text-[#3b1521] focus:border-[#9f1d45] focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-4 py-2.5 text-xs font-bold text-[#fffaf2] shadow-md hover:brightness-105 disabled:opacity-50 transition cursor-pointer"
            >
              {mode === 'login' ? <KeyRound className="h-3.5 w-3.5" /> : <UserPlus className="h-3.5 w-3.5" />}
              {loading ? 'Authenticating...' : mode === 'login' ? 'Sign In to Workspace' : 'Create Account'}
            </button>
          </form>
        </div>
      </section>

      {/* Right: Quick Role Switcher for Testing all 5 RBAC Roles */}
      <section className="lg:col-span-7 jaipur-card rounded-2xl overflow-hidden">
        <div className="jaipur-card-header px-5 py-4 flex items-center justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-[#9f1d45]">
              <Sparkles className="h-3 w-3 text-[#d97706]" /> One-Click Role Testing
            </div>
            <h2 className="font-royal text-xl font-bold text-[#7a1837]">
              Sign In as Any Platform Role
            </h2>
          </div>
          <span className="rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2.5 py-0.5 text-[10px] font-bold text-[#9f1d45]">
            5 RBAC Roles Seeded
          </span>
        </div>

        <div className="p-5 grid grid-cols-1 sm:grid-cols-2 gap-3">
          {demoAccounts.map((acc) => {
            const meta = ROLE_META[acc.role] || ROLE_META.guest
            const Icon = meta.icon
            return (
              <div
                key={acc.email}
                className="rounded-xl border border-[#e6cbb8] bg-white/90 p-3.5 flex flex-col justify-between gap-3 hover:border-[#c93b6b] transition shadow-2xs"
              >
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase ${meta.badge}`}
                    >
                      <Icon className="h-3 w-3" />
                      {acc.role}
                    </span>
                    <span className="font-mono text-[10px] text-[#8a5a48]">{acc.password}</span>
                  </div>
                  <div className="text-xs font-bold text-[#3b1521]">{acc.label}</div>
                  <div className="font-mono text-[11px] text-[#7c5647]">{acc.email}</div>
                  <p className="text-[11px] text-[#6e525b] leading-snug">{acc.description}</p>
                </div>

                <button
                  type="button"
                  disabled={loading}
                  onClick={() => performLogin(acc.email, acc.password)}
                  className="w-full rounded-lg border border-[#e5a3ba] bg-[#fdf0f5] px-3 py-1.5 text-xs font-semibold text-[#9f1d45] hover:bg-[#9f1d45] hover:text-[#fffaf2] disabled:opacity-50 transition cursor-pointer"
                >
                  Sign in as {acc.role === 'couple' ? 'Bride / Groom' : acc.role}
                </button>
              </div>
            )
          })}
        </div>
      </section>
    </div>
  )
}
