import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { ShieldAlert } from 'lucide-react'
import {
  clearAccessToken,
  logoutV1,
  refreshAccessToken,
  setAccessToken,
} from './authV1Api'

const AuthContext = createContext(null)

export function defaultRouteForRole(role) {
  switch (role) {
    case 'admin':
      return '/dashboard/admin'
    case 'organisation':
      return '/dashboard/organisation'
    case 'employee':
      return '/dashboard/employee'
    case 'bride':
    case 'groom':
      return '/dashboard/couple'
    case 'guest':
      return '/dashboard/guest'
    default:
      return '/auth'
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [initializing, setInitializing] = useState(true)
  const [sessionNotice, setSessionNotice] = useState(null)

  const restoreSession = useCallback(async () => {
    try {
      const data = await refreshAccessToken()
      if (data?.user) {
        setUser(data.user)
        setSessionNotice(null)
      }
    } catch {
      clearAccessToken()
      setUser(null)
    } finally {
      setInitializing(false)
    }
  }, [])

  useEffect(() => {
    restoreSession()
  }, [restoreSession])

  const completeAuthentication = useCallback((authResponse) => {
    if (authResponse?.access_token) {
      setAccessToken(authResponse.access_token)
    }
    setUser(authResponse?.user || null)
    setSessionNotice(null)
  }, [])

  const signOut = useCallback(async (revokeAll = false) => {
    await logoutV1(revokeAll)
    setUser(null)
  }, [])

  const handleSessionExpired = useCallback((message) => {
    clearAccessToken()
    setUser(null)
    setSessionNotice(message || 'Your session has expired. Please sign in again.')
  }, [])

  const value = useMemo(
    () => ({
      user,
      initializing,
      sessionNotice,
      setSessionNotice,
      setUser,
      completeAuthentication,
      restoreSession,
      signOut,
      handleSessionExpired,
    }),
    [
      user,
      initializing,
      sessionNotice,
      completeAuthentication,
      restoreSession,
      signOut,
      handleSessionExpired,
    ]
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>.')
  return ctx
}

export function ProtectedRoute({ allowedRoles, children, onUnauthorized }) {
  const { user, initializing } = useAuth()

  if (initializing) {
    return (
      <div className="jaipur-card rounded-2xl p-8 text-center text-sm text-[#7c5647]">
        Verifying your Shunya session...
      </div>
    )
  }

  if (!user) {
    return (
      <div className="jaipur-card rounded-2xl p-8 text-center space-y-3">
        <ShieldAlert className="h-8 w-8 text-[#9f1d45] mx-auto" />
        <h3 className="font-royal text-xl font-bold text-[#7a1837]">Authentication Required</h3>
        <p className="text-xs text-[#7c5647]">Please sign in with your authorised Shunya role account.</p>
        {onUnauthorized && (
          <button
            type="button"
            onClick={onUnauthorized}
            className="rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-4 py-2 text-xs font-semibold text-[#fff8f0] cursor-pointer"
          >
            Go to Sign In
          </button>
        )}
      </div>
    )
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return (
      <div className="jaipur-card rounded-2xl p-8 text-center space-y-2 border border-red-200">
        <ShieldAlert className="h-8 w-8 text-red-700 mx-auto" />
        <h3 className="font-royal text-xl font-bold text-[#7a1837]">Access Restricted</h3>
        <p className="text-xs text-[#7c5647]">
          Your role (<span className="font-semibold uppercase">{user.role}</span>) is not authorised to view this workspace.
        </p>
      </div>
    )
  }

  return children
}
