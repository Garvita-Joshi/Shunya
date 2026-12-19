import { useEffect, useMemo, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  BarChart3,
  Beaker,
  Bell,
  Building2,
  Calendar,
  CalendarPlus,
  CheckCircle2,
  Cpu,
  Database,
  Heart,
  LifeBuoy,
  LogIn,
  LogOut,
  Play,
  Plus,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  UserCheck,
  Users,
  Zap,
} from 'lucide-react'
import {
  createEventConfiguration,
  fetchPhase1Scenarios,
  fetchPlatformSchema,
  solveGeneralisedEvent,
} from './api'
import AutoChatbot from './components/AutoChatbot'
import ComparisonTable from './components/ComparisonTable'
import ConstraintConfigurator from './components/ConstraintConfigurator'
import DatasetModal from './components/DatasetModal'
import DeveloperLabPanel from './components/DeveloperLabPanel'
import DiplomacyRulesPanel from './components/DiplomacyRulesPanel'
import GuestExplainDrawer from './components/GuestExplainDrawer'
import InputEditor from './components/InputEditor'
import Phase2Workspace from './components/Phase2Workspace'
import SeatingCanvas from './components/SeatingCanvas'
import HomePage from './pages/HomePage'
import AuthExperience from './auth/AuthExperience'
import { ProtectedRoute, defaultRouteForRole, useAuth } from './auth/AuthContext'
import {
  fetchNotificationsV1,
  fetchOrgWeddingSeatingV1,
  markAllNotificationsReadV1,
  markNotificationReadV1,
} from './auth/authV1Api'
import CoupleDashboardD from './dashboards/CoupleDashboardD'
import EmployeeDashboardD from './dashboards/EmployeeDashboardD'
import GuestDashboardD from './dashboards/GuestDashboardD'
import OrganisationDashboardD from './dashboards/OrganisationDashboardD'
import {
  loadSavedCustomDatasets,
  saveCustomDatasets,
  summarizeDataset,
} from './utils/datasetUtils'

function cloneProblem(p) {
  return JSON.parse(JSON.stringify(p))
}

export default function App() {
  const [phaseTab, setPhaseTab] = useState('event') // 'event' | 'live' | 'lab'
  const [scenarios, setScenarios] = useState([])
  const [platformSchema, setPlatformSchema] = useState(null)
  const [customDatasets, setCustomDatasets] = useState([])
  const [selectedDatasetId, setSelectedDatasetId] = useState('__active_event__')
  const [problem, setProblem] = useState(null)
  const [initialEventSnapshot, setInitialEventSnapshot] = useState(null)
  const [customLabProblem, setCustomLabProblem] = useState(null)

  const [eventForm, setEventForm] = useState({
    event_name: '',
    event_type: 'wedding',
    guest_count: 10,
    table_count: 2,
    default_table_capacity: 6,
    reserved_seats_default: 0,
    seed: 2026,
  })

  const [greedyResult, setGreedyResult] = useState(null)
  const [cpsatResult, setCpsatResult] = useState(null)
  const [activeView, setActiveView] = useState('cpsat')

  const [runningAction, setRunningAction] = useState(null) // 'create' | 'compare' | null
  const [error, setError] = useState(null)
  const [toast, setToast] = useState(null)
  const [isDatasetModalOpen, setIsDatasetModalOpen] = useState(false)
  const [explainedGuestId, setExplainedGuestId] = useState(null)
  const [labExplainContext, setLabExplainContext] = useState(null)

  // Used to hand off an active event dataset directly into Live-Event Reallocation
  const [pendingPhase2Dataset, setPendingPhase2Dataset] = useState(null)
  const [liveSessionInfo, setLiveSessionInfo] = useState({
    sessionId: null,
    problem: null,
    mode: 'lexicographic',
    timeLimit: 8.0,
  })
  const [pendingBotUpdate, setPendingBotUpdate] = useState(null)

  // Phase C4 RBAC Auth Context, Public Homepage Route & Protected Role Routing
  const {
    user: authUser,
    initializing: authInitializing,
    sessionNotice,
    completeAuthentication,
    setUser: setAuthUserState,
    signOut: signOutV1,
  } = useAuth()

  const detectPublicView = () => {
    if (typeof window === 'undefined') return 'home'
    const p = window.location.pathname
    if (p.startsWith('/auth') || p.startsWith('/dashboard')) return 'auth'
    return 'home'
  }
  const [publicView, setPublicView] = useState(detectPublicView)
  const [authInitialTab, setAuthInitialTab] = useState(() =>
    typeof window !== 'undefined' && window.location.pathname === '/auth/reset'
      ? 'reset'
      : 'organisation'
  )
  const [notifications, setNotifications] = useState([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [showNotifMenu, setShowNotifMenu] = useState(false)
  const [supportWeddings, setSupportWeddings] = useState([])
  const [defaultSupportWeddingId, setDefaultSupportWeddingId] = useState(null)

  const navigatePublic = (nextView, tab = 'organisation') => {
    setPublicView(nextView)
    if (nextView === 'auth') setAuthInitialTab(tab)
    if (typeof window !== 'undefined') {
      const targetPath =
        nextView === 'auth' ? (tab === 'reset' ? '/auth/reset' : '/auth') : '/'
      if (window.location.pathname !== targetPath) {
        window.history.pushState({}, '', targetPath)
      }
      window.scrollTo({ top: 0, behavior: 'smooth' })
    }
  }

  useEffect(() => {
    const onPopState = () => {
      setPublicView(detectPublicView())
      if (window.location.pathname === '/auth/reset') setAuthInitialTab('reset')
    }
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  const defaultTabForRole = (role) => {
    if (role === 'organisation') return 'org'
    if (role === 'employee') return 'employee'
    if (role === 'bride' || role === 'groom' || role === 'couple') return 'couple'
    if (role === 'guest') return 'guest'
    return 'event'
  }

  const refreshNotifications = async () => {
    if (!authUser) return
    try {
      const res = await fetchNotificationsV1()
      setNotifications(res.notifications || [])
      setUnreadCount(res.unread_count || 0)
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    if (authUser) {
      setPhaseTab(defaultTabForRole(authUser.role))
      refreshNotifications()
      if (typeof window !== 'undefined') {
        const target = defaultRouteForRole(authUser.role)
        if (!window.location.pathname.startsWith('/dashboard')) {
          window.history.pushState({}, '', target)
        }
      }
    }
  }, [authUser?.id, authUser?.role])

  const handleAuthenticated = (authResponse) => {
    const userObj = authResponse?.user || authResponse
    completeAuthentication(authResponse?.user ? authResponse : { user: userObj })
    setPhaseTab(defaultTabForRole(userObj.role))
    if (typeof window !== 'undefined') {
      window.history.pushState({}, '', defaultRouteForRole(userObj.role))
    }
    setToast(`Signed in as ${userObj.full_name} (${userObj.role}).`)
  }

  const authScopeKey = authUser
    ? `u${authUser.id}_o${authUser.organisation?.id || 'self'}`
    : ''

  const clearWorkspaceState = () => {
    setProblem(null)
    setInitialEventSnapshot(null)
    setSelectedDatasetId('__active_event__')
    setGreedyResult(null)
    setCpsatResult(null)
    setCustomLabProblem(null)
    setPendingPhase2Dataset(null)
    setPendingBotUpdate(null)
    setExplainedGuestId(null)
    setLabExplainContext(null)
    setError(null)
    setLiveSessionInfo({
      sessionId: null,
      problem: null,
      mode: 'lexicographic',
      timeLimit: 8.0,
    })
  }

  const handleSignOut = async () => {
    if (typeof window !== 'undefined') {
      window.localStorage.removeItem('shunya_platform_token')
    }
    await signOutV1(false)
    clearWorkspaceState()
    setCustomDatasets([])
    setNotifications([])
    setUnreadCount(0)
    setShowNotifMenu(false)
    navigatePublic('home')
    setToast('Signed out cleanly.')
  }

  const handleOpenWeddingInStudio = async (weddingId, targetMode = 'event') => {
    try {
      const res = await fetchOrgWeddingSeatingV1(weddingId)
      if (!res?.problem) return
      const loadedProb = cloneProblem(res.problem)
      if (targetMode === 'live') {
        setPendingPhase2Dataset({
          id: `wedding_${weddingId}`,
          weddingId,
          title: res.wedding?.title || loadedProb.name,
          source: 'Platform Wedding',
          createdAt: new Date().toISOString(),
          problem: loadedProb,
        })
        setPhaseTab('live')
      } else {
        setProblem(loadedProb)
        setInitialEventSnapshot(cloneProblem(loadedProb))
        setGreedyResult(null)
        setCpsatResult(null)
        setPhaseTab('event')
      }
      setToast(`Loaded "${res.wedding?.title}" into ${targetMode === 'live' ? 'Live-Event Reallocation' : 'Event Planning Studio'}.`)
    } catch (err) {
      setError(err.message)
    }
  }

  // Load internal solver schema & starter event ONLY for authorised approved roles
  // (including standalone Bride/Groom accounts who plan without a wedding organisation)
  const canUseSolverStudio =
    authUser &&
    (authUser.role === 'employee' ||
      Boolean(authUser.is_standalone_couple) ||
      (authUser.role === 'organisation' &&
        !['REJECTED', 'SUSPENDED'].includes(authUser.organisation?.approval_status)))

  // Isolate workspace & localStorage per authenticated user/organisation; NEVER auto-load sample wedding datasets.
  useEffect(() => {
    clearWorkspaceState()
    if (!authScopeKey) {
      setCustomDatasets([])
      return
    }
    setCustomDatasets(loadSavedCustomDatasets(authScopeKey))
  }, [authScopeKey])

  // Load schema & Developer Lab scenarios without creating or populating default event rosters.
  useEffect(() => {
    if (!canUseSolverStudio) return
    let cancelled = false
    async function init() {
      try {
        const [schemaRes, scRes] = await Promise.all([
          fetchPlatformSchema(),
          fetchPhase1Scenarios(),
        ])
        if (cancelled) return
        setPlatformSchema(schemaRes)
        setScenarios(scRes.scenarios || [])
      } catch (err) {
        if (!cancelled) setError(err.message)
      }
    }
    init()
    return () => {
      cancelled = true
    }
  }, [authScopeKey, canUseSolverStudio])

  useEffect(() => {
    if (!authScopeKey) return
    saveCustomDatasets(customDatasets, authScopeKey)
  }, [customDatasets, authScopeKey])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), 4200)
    return () => clearTimeout(timer)
  }, [toast])

  // Keep top Event Configuration bar synced whenever problem changes (uploads, resets, InputEditor edits)
  useEffect(() => {
    if (!problem) return
    setEventForm((prev) => ({
      ...prev,
      event_name: problem.name || prev.event_name,
      event_type: problem.event_config?.event_type || prev.event_type,
      guest_count: problem.guests?.length ?? prev.guest_count,
      table_count: problem.tables?.length ?? prev.table_count,
      default_table_capacity:
        problem.event_config?.default_table_capacity ??
        problem.tables?.[0]?.capacity ??
        prev.default_table_capacity,
      reserved_seats_default:
        problem.event_config?.reserved_seats_default ??
        problem.tables?.[0]?.reserved_seats ??
        prev.reserved_seats_default,
    }))
  }, [problem])

  const selectedCustom = customDatasets.find((d) => d.id === selectedDatasetId)
  const problemSummary = useMemo(() => summarizeDataset(problem), [problem])

  const handleCreateOrGenerateEvent = async (createMode) => {
    setRunningAction('create')
    setError(null)
    try {
      const nextSeed = createMode === 'realistic' ? Math.floor(Date.now() % 100000) : eventForm.seed
      const res = await createEventConfiguration({
        ...eventForm,
        guest_count: Math.max(1, Number(eventForm.guest_count) || 12),
        table_count: Math.max(1, Number(eventForm.table_count) || 2),
        default_table_capacity: Math.max(1, Number(eventForm.default_table_capacity) || 8),
        reserved_seats_default: Math.max(0, Number(eventForm.reserved_seats_default) || 0),
        mode: createMode,
        include_relationships: createMode === 'realistic',
        seed: nextSeed,
      })
      if (res?.problem) {
        setSelectedDatasetId('__active_event__')
        setProblem(cloneProblem(res.problem))
        setInitialEventSnapshot(cloneProblem(res.problem))
        setGreedyResult(null)
        setCpsatResult(null)
        setToast(
          createMode === 'realistic'
            ? `Generated mixed-constraint event "${res.problem.name}" (${res.problem.guests.length} guests, ${res.problem.tables.length} tables).`
            : `Created blank editable event "${res.problem.name}" (${res.problem.guests.length} guests, ${res.problem.tables.length} tables).`
        )
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setRunningAction(null)
    }
  }

  const loadCustomDataset = (datasetId) => {
    if (datasetId === '__active_event__' && initialEventSnapshot) {
      setSelectedDatasetId('__active_event__')
      setProblem(cloneProblem(initialEventSnapshot))
      setGreedyResult(null)
      setCpsatResult(null)
      setError(null)
      return
    }
    const custom = customDatasets.find((d) => d.id === datasetId)
    if (custom) {
      setSelectedDatasetId(custom.id)
      setProblem(cloneProblem(custom.problem))
      setGreedyResult(null)
      setCpsatResult(null)
      setError(null)
    }
  }

  const handleLoadNewDataset = ({ id, title, source, createdAt, problem: newProblem, targetPhase }) => {
    const entry = {
      id,
      title,
      source,
      createdAt,
      problem: cloneProblem(newProblem),
    }
    setCustomDatasets((prev) => [entry, ...prev])

    if (targetPhase === 'phase2') {
      setPhaseTab('live')
      setPendingPhase2Dataset(entry)
      setToast(`Loaded "${title}" (${newProblem.guests.length} guests) into Live-Event Reallocation.`)
    } else if (phaseTab === 'lab') {
      setCustomLabProblem(cloneProblem(newProblem))
      setToast(`Loaded "${title}" into Developer Mode Lab.`)
    } else {
      setPhaseTab('event')
      setSelectedDatasetId(entry.id)
      setProblem(cloneProblem(newProblem))
      setInitialEventSnapshot(cloneProblem(newProblem))
      setGreedyResult(null)
      setCpsatResult(null)
      setError(null)
      setToast(`Loaded "${title}" (${newProblem.guests.length} guests, ${newProblem.tables.length} tables).`)
    }
  }

  const handleDeleteCustomDataset = (datasetId) => {
    const remaining = customDatasets.filter((d) => d.id !== datasetId)
    setCustomDatasets(remaining)
    if (selectedDatasetId === datasetId) {
      setSelectedDatasetId('__active_event__')
      if (remaining[0]) {
        setSelectedDatasetId(remaining[0].id)
        setProblem(cloneProblem(remaining[0].problem))
      } else if (initialEventSnapshot) {
        setProblem(cloneProblem(initialEventSnapshot))
      }
      setGreedyResult(null)
      setCpsatResult(null)
    }
    setToast('Removed custom dataset from saved list.')
  }

  const handleSendCurrentToPhase2 = () => {
    if (!problem) return
    const activeSol =
      (activeView === 'cpsat'
        ? cpsatResult || greedyResult
        : greedyResult || cpsatResult) || null
    const entry = {
      id: selectedCustom ? selectedCustom.id : `event_${Date.now()}`,
      title: problem.name || 'Configured Event',
      source: selectedCustom ? selectedCustom.source : 'From Event Planning',
      createdAt: new Date().toISOString(),
      problem: cloneProblem(problem),
      assignments: activeSol?.assignments || null,
      heaterAssignments: activeSol?.heater_assignments || null,
    }
    if (!customDatasets.some((d) => d.id === entry.id)) {
      setCustomDatasets((prev) => [entry, ...prev])
    }
    setPhaseTab('live')
    setPendingPhase2Dataset(entry)
  }

  const handleReset = () => {
    if (selectedCustom) {
      loadCustomDataset(selectedCustom.id)
    } else if (initialEventSnapshot) {
      setProblem(cloneProblem(initialEventSnapshot))
      setGreedyResult(null)
      setCpsatResult(null)
      setError(null)
    }
  }

  const handleProblemChange = (nextProblem) => {
    setProblem(nextProblem)
    setGreedyResult(null)
    setCpsatResult(null)
    setError(null)
  }

  const handleResizeProblem = ({
    guestCount = problem?.guests?.length ?? 10,
    tableCount = problem?.tables?.length ?? 2,
    tableCapacity = eventForm.default_table_capacity || 10,
    reservedSeats = null,
    updateExistingCapacity = true,
    preserveName = false,
  }) => {
    if (!problem) return
    const targetGuests = Math.max(1, Number(guestCount) || 1)
    const targetTables = Math.max(1, Number(tableCount) || 1)
    const targetCap = Math.max(1, Number(tableCapacity) || 1)
    const targetReserved =
      reservedSeats !== null
        ? Math.max(0, Number(reservedSeats) || 0)
        : Math.max(0, Number(eventForm.reserved_seats_default) || 0)

    const nextGuests = []
    let maxGuestId = 100
    for (let i = 0; i < Math.min(targetGuests, problem.guests.length); i++) {
      const g = { ...problem.guests[i] }
      if (g.id > maxGuestId) maxGuestId = g.id
      nextGuests.push(g)
    }
    for (let i = nextGuests.length; i < targetGuests; i++) {
      maxGuestId += 1
      nextGuests.push({
        id: maxGuestId,
        name: `Guest ${i + 1}`,
        family_id: null,
        social_groups: [],
        elderly: false,
        wheelchair: false,
        vip_priority: 0,
        comfort_preferences: [],
        must_sit_with: [],
        conflicts: [],
      })
    }
    const validIds = new Set(nextGuests.map((g) => g.id))
    nextGuests.forEach((g) => {
      g.conflicts = (g.conflicts || []).filter((c) => validIds.has(c))
      g.must_sit_with = (g.must_sit_with || []).filter((c) => validIds.has(c))
    })

    const nextTables = []
    let maxTableId = 0
    for (let i = 0; i < Math.min(targetTables, problem.tables.length); i++) {
      const existing = problem.tables[i]
      const cap = updateExistingCapacity ? targetCap : existing.capacity
      const res =
        reservedSeats !== null
          ? Math.min(targetReserved, Math.max(0, cap - 1))
          : Math.min(existing.reserved_seats ?? 0, Math.max(0, cap - 1))
      const t = { ...existing, capacity: cap, reserved_seats: res }
      if (t.id > maxTableId) maxTableId = t.id
      nextTables.push(t)
    }
    for (let i = nextTables.length; i < targetTables; i++) {
      maxTableId += 1
      nextTables.push({
        id: maxTableId,
        name: `Table ${maxTableId}`,
        capacity: targetCap,
        reserved_seats: Math.min(targetReserved, Math.max(0, targetCap - 1)),
        near_heater: i < Math.max(1, Math.round(targetTables * 0.4)),
        draught_free: true,
        accessible: i < Math.max(1, Math.round(targetTables * 0.25)),
        zone: problem.tables?.[i % Math.max(1, problem.tables.length)]?.zone || 'Main Hall',
        facilities: [],
        distance_from_stage: Math.floor(i / 4) + 1,
        available: true,
      })
    }

    handleProblemChange({
      ...problem,
      name: preserveName
        ? problem.name
        : `Custom (${targetGuests} guests, ${targetTables} tables of ${targetCap})`,
      event_config: {
        ...(problem.event_config || {}),
        default_table_capacity: targetCap,
        reserved_seats_default: targetReserved,
      },
      guests: nextGuests,
      tables: nextTables,
    })
  }

  const handleAdjustTableResources = ({
    accessibleCount = null,
    heaterCount = null,
  }) => {
    if (!problem?.tables) return
    const availIds = problem.tables.filter((t) => t.available !== false).map((t) => t.id)
    const maxAvail = availIds.length
    const curAcc = problem.tables.filter((t) => t.available !== false && t.accessible).length
    const curHeat = problem.tables.filter((t) => t.available !== false && t.near_heater).length
    const nextAcc =
      accessibleCount !== null
        ? Math.max(0, Math.min(maxAvail, Number(accessibleCount) || 0))
        : curAcc
    const nextHeat =
      heaterCount !== null
        ? Math.max(0, Math.min(maxAvail, Number(heaterCount) || 0))
        : curHeat

    // Overlap accessible + near_heater on first min(nextAcc, nextHeat) tables so wheelchair + elderly group together
    const accSet = new Set(availIds.slice(0, nextAcc))
    const heatSet = new Set(availIds.slice(0, nextHeat))
    const nextTables = problem.tables.map((t) => {
      if (t.available === false) return t
      const isAcc = accSet.has(t.id)
      const isHeat = heatSet.has(t.id)
      const baseFacs = (t.facilities || []).filter((f) => f !== 'heater')
      return {
        ...t,
        accessible: isAcc,
        near_heater: isHeat,
        facilities: isHeat ? [...baseFacs, 'heater'] : baseFacs,
      }
    })
    handleProblemChange({
      ...problem,
      tables: nextTables,
    })
  }

  const handleRunGreedy = async () => {
    if (!problem) return
    setRunningAction('greedy')
    setError(null)
    try {
      const data = await runGreedySolver(problem)
      setGreedyResult(data.result)
      setActiveView('greedy')
    } catch (err) {
      setError(err.message)
    } finally {
      setRunningAction(null)
    }
  }

  const handleRunCpsat = async () => {
    if (!problem) return
    setRunningAction('cpsat')
    setError(null)
    try {
      const data = await runCpsatSolver(problem)
      setCpsatResult(data.result)
      setActiveView('cpsat')
    } catch (err) {
      setError(err.message)
    } finally {
      setRunningAction(null)
    }
  }

  const handleCompareBoth = async () => {
    if (!problem) return
    setRunningAction('compare')
    setError(null)
    try {
      const data = await solveGeneralisedEvent({
        problem,
        strategy: 'compare',
        mode: problem.event_config?.optimisation_mode || 'weighted',
      })
      setGreedyResult(data.greedy)
      setCpsatResult(data.cpsat)
      setActiveView('cpsat')
    } catch (err) {
      setError(err.message)
    } finally {
      setRunningAction(null)
    }
  }

  // Public Homepage & Auth Entry Point (strictly hides internal dashboards, solver & dev tools until signed in)
  if (authInitializing && publicView === 'auth') {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-[#7c5647]">
        Restoring your Shunya session...
      </div>
    )
  }

  if (!authUser) {
    if (publicView === 'auth') {
      return (
        <div className="min-h-screen text-[#2c1810] pb-14">
          <div className="jaipur-ribbon h-1.5 w-full" />
          <header className="sticky top-0 z-30 border-b border-[#d8b49b]/70 bg-[#fff8f1]/92 backdrop-blur-md shadow-[0_4px_20px_-10px_rgba(122,31,61,0.18)]">
            <div className="mx-auto max-w-7xl px-4 sm:px-6 py-3 flex items-center justify-between gap-4">
              <button
                type="button"
                onClick={() => navigatePublic('home')}
                className="flex items-center gap-3 text-left cursor-pointer"
              >
                <div className="h-11 w-9 jharokha-frame overflow-hidden border-2 border-[#d97706] shadow-md bg-[#a93b2d] shrink-0 ring-2 ring-[#f6c4d5]/60">
                  <img
                    src="/jaipur/09-nimbu-mirchi-logo.jpg"
                    alt="Shunya Nimbu Mirchi Logo"
                    className="h-full w-full object-cover object-center scale-105"
                  />
                </div>
                <div>
                  <span className="font-royal text-2xl font-bold tracking-tight text-[#7a1837] leading-none">
                    Shunya
                  </span>
                  <p className="text-[11px] text-[#7c5647] mt-0.5">
                    Indian Wedding Planning &amp; Management Platform
                  </p>
                </div>
              </button>

              <button
                type="button"
                onClick={() => navigatePublic('home')}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#dfbfa8] bg-white px-3.5 py-2 text-xs font-semibold text-[#7a1837] hover:bg-[#fdf0f5] transition cursor-pointer"
              >
                <ArrowLeft className="h-3.5 w-3.5" /> Back to Homepage
              </button>
            </div>
          </header>

          <main className="mx-auto max-w-7xl px-4 sm:px-6 pt-8">
            <AuthExperience
              initialTab={authInitialTab}
              sessionNotice={sessionNotice}
              onAuthenticated={handleAuthenticated}
            />
          </main>
        </div>
      )
    }

    return (
      <HomePage
        onSignIn={() => navigatePublic('auth', 'organisation')}
        onGetStarted={() => navigatePublic('auth', 'organisation')}
      />
    )
  }

  return (
    <div className="min-h-screen text-[#2c1810] pb-14">
      {/* Ornamental Jaipur Pink-City Top Ribbon */}
      <div className="jaipur-ribbon h-1.5 w-full" />

      {/* Sticky Royal Jaipur Header */}
      <header className="sticky top-0 z-30 border-b border-[#d8b49b]/70 bg-[#fff8f1]/90 backdrop-blur-md shadow-[0_4px_20px_-10px_rgba(122,31,61,0.18)]">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3">
          {/* Nimbu Mirchi Official Brand Logo + Mode Switcher */}
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-3">
              <div
                title="Shunya — Generalised Event Seating Optimisation Platform"
                className="relative h-12 w-10 jharokha-frame overflow-hidden border-2 border-[#d97706] shadow-md bg-[#a93b2d] shrink-0 ring-2 ring-[#f6c4d5]/60"
              >
                <img
                  src="/jaipur/09-nimbu-mirchi-logo.jpg"
                  alt="Shunya Nimbu Mirchi Logo"
                  className="h-full w-full object-cover object-center scale-105"
                />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="font-royal text-xl sm:text-2xl font-bold tracking-tight text-[#7a1837] leading-none">
                    Shunya · Event Seating Platform
                  </h1>
                  <span className="hidden md:inline-flex items-center rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2.5 py-0.5 text-[10px] font-bold text-[#9f1d45]">
                    Jaipur Edition · CP-SAT
                  </span>
                </div>
                <p className="text-[11px] text-[#7c5647] mt-0.5">
                  {phaseTab === 'event'
                    ? 'Event Planning · Generalised Constraint Optimisation & Explainability Studio'
                    : phaseTab === 'live'
                      ? 'Live-Event Reallocation · Social Graph, Venue Changes & Minimum Guest Disruption'
                      : 'Developer Mode · Deterministic Test Scenarios & Measured Benchmarks'}
                </p>
              </div>
            </div>

            <div className="inline-flex flex-wrap rounded-xl border border-[#dfbda7] bg-[#f7e7da]/80 p-1 text-xs">
              {authUser?.role === 'organisation' && (
                <button
                  type="button"
                  onClick={() => setPhaseTab('org')}
                  className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'org'
                      ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                      : 'text-[#6c4134] hover:text-[#7a1837]'
                    }`}
                >
                  <Building2 className="h-3.5 w-3.5" /> Organisation Hub
                </button>
              )}
              {authUser?.role === 'employee' && (
                <button
                  type="button"
                  onClick={() => setPhaseTab('employee')}
                  className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'employee'
                      ? 'bg-gradient-to-r from-[#0d9488] to-[#1f2a68] text-[#fff8f0] shadow-xs'
                      : 'text-[#6c4134] hover:text-[#0f766e]'
                    }`}
                >
                  <UserCheck className="h-3.5 w-3.5" /> Employee Workspace
                </button>
              )}
              {['bride', 'groom', 'couple'].includes(authUser?.role) && (
                <button
                  type="button"
                  onClick={() => setPhaseTab('couple')}
                  className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'couple'
                      ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                      : 'text-[#6c4134] hover:text-[#7a1837]'
                    }`}
                >
                  <Heart className="h-3.5 w-3.5" /> My Wedding ({authUser.role})
                </button>
              )}
              {authUser?.role === 'guest' && (
                <button
                  type="button"
                  onClick={() => setPhaseTab('guest')}
                  className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'guest'
                      ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                      : 'text-[#6c4134] hover:text-[#7a1837]'
                    }`}
                >
                  <Sparkles className="h-3.5 w-3.5" /> My Invitation &amp; Seat
                </button>
              )}

              {canUseSolverStudio && (
                <>
                  <button
                    type="button"
                    onClick={() => setPhaseTab('event')}
                    className={`rounded-lg px-3.5 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'event'
                        ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                        : 'text-[#6c4134] hover:text-[#7a1837]'
                      }`}
                  >
                    Event Planning
                  </button>
                  <button
                    type="button"
                    onClick={() => setPhaseTab('live')}
                    className={`rounded-lg px-3.5 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'live'
                        ? 'bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] text-[#fff8f0] shadow-xs'
                        : 'text-[#6c4134] hover:text-[#7a1837]'
                      }`}
                  >
                    Live-Event Reallocation
                  </button>
                </>
              )}

              {!authUser && (
                <button
                  type="button"
                  onClick={() => setPhaseTab('lab')}
                  className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-semibold transition cursor-pointer ${phaseTab === 'lab'
                      ? 'bg-gradient-to-r from-[#1f2a68] to-[#5b21b6] text-[#fff8f0] shadow-xs'
                      : 'text-[#6c4134] hover:text-[#1f2a68]'
                    }`}
                >
                  <Beaker className="h-3.5 w-3.5" />
                  Developer Mode · Lab
                </button>
              )}
            </div>
          </div>

          {/* Right: Role Sign In / User Pill & Notifications */}
          <div className="flex items-center gap-2 relative">
            {!authUser ? (
              <button
                type="button"
                onClick={() => setPhaseTab(phaseTab === 'portal' ? 'event' : 'portal')}
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-3.5 py-2 text-xs font-bold text-[#fffaf2] shadow-sm hover:brightness-105 transition cursor-pointer"
              >
                <LogIn className="h-3.5 w-3.5" />
                {phaseTab === 'portal' ? 'Back to Solver' : 'Sign In · Role Portal'}
              </button>
            ) : (
              <>
                {/* Notifications Bell */}
                <button
                  type="button"
                  onClick={() => {
                    setShowNotifMenu((v) => !v)
                    refreshNotifications()
                  }}
                  aria-label="Notifications"
                  className="relative rounded-xl border border-[#dfbda7] bg-white px-2.5 py-2 text-[#7a1837] hover:bg-[#fdf0f5] transition cursor-pointer"
                >
                  <Bell className="h-4 w-4" />
                  {unreadCount > 0 && (
                    <span className="absolute -top-1 -right-1 h-4 min-w-[16px] rounded-full bg-[#db2777] px-1 text-[9px] font-bold text-white flex items-center justify-center">
                      {unreadCount}
                    </span>
                  )}
                </button>

                {showNotifMenu && (
                  <div className="absolute right-0 top-12 z-50 w-80 rounded-2xl border border-[#d8b49b] bg-[#fffaf4] shadow-2xl overflow-hidden text-xs">
                    <div className="jaipur-card-header px-4 py-2.5 flex items-center justify-between">
                      <span className="font-bold text-[#7a1837]">Notifications ({unreadCount} unread)</span>
                      <button
                        type="button"
                        onClick={async () => {
                          await markAllNotificationsReadV1()
                          refreshNotifications()
                        }}
                        className="text-[10px] font-semibold text-[#9f1d45] hover:underline cursor-pointer"
                      >
                        Mark all read
                      </button>
                    </div>
                    <div className="divide-y divide-[#efdccb] max-h-72 overflow-y-auto">
                      {notifications.length === 0 ? (
                        <div className="p-4 text-center text-[#7c5647]">No notifications yet.</div>
                      ) : (
                        notifications.map((n) => (
                          <button
                            key={n.id}
                            type="button"
                            onClick={async () => {
                              await markNotificationReadV1(n.id)
                              refreshNotifications()
                              setShowNotifMenu(false)
                            }}
                            className={`w-full text-left px-4 py-2.5 hover:bg-[#fdf0f5] transition cursor-pointer ${
                              !n.is_read ? 'bg-[#fdf0f5]/60' : 'bg-white'
                            }`}
                          >
                            <div className="font-bold text-[#3b1521]">{n.title}</div>
                            <div className="text-[11px] text-[#6e525b] mt-0.5">{n.message}</div>
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                )}

                <div className="hidden sm:flex items-center gap-2 rounded-xl border border-[#dfbda7] bg-white px-3 py-1.5 text-xs">
                  <span className="rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2 py-0.5 text-[10px] font-bold uppercase text-[#9f1d45]">
                    {authUser.role}
                  </span>
                  <span className="font-semibold text-[#3b1521] max-w-[140px] truncate">
                    {authUser.full_name}
                  </span>
                </div>

                <button
                  type="button"
                  onClick={handleSignOut}
                  className="inline-flex items-center gap-1 rounded-xl border border-[#dfbda7] bg-white px-3 py-2 text-xs font-semibold text-[#7a1837] hover:bg-red-50 hover:text-red-700 transition cursor-pointer"
                >
                  <LogOut className="h-3.5 w-3.5" /> Sign Out
                </button>
              </>
            )}
          </div>

        </div>
      </header>

      {/* Main Content Container */}
      <main className="mx-auto max-w-7xl px-4 sm:px-6 pt-6 space-y-6">
        {/* Success Toast */}
        {toast && (
          <div className="rounded-xl border border-emerald-300 bg-emerald-50/95 backdrop-blur-sm px-4 py-2.5 text-xs text-emerald-950 flex items-center justify-between shadow-sm">
            <span className="inline-flex items-center gap-2 font-medium">
              <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
              {toast}
            </span>
            <button
              type="button"
              onClick={() => setToast(null)}
              className="text-emerald-700 hover:text-emerald-950 font-semibold text-[11px]"
            >
              Dismiss
            </button>
          </div>
        )}

        {phaseTab === 'portal' ? (
          <AuthExperience
            initialTab={authInitialTab}
            sessionNotice={sessionNotice}
            onAuthenticated={handleAuthenticated}
          />
        ) : phaseTab === 'org' || phaseTab === 'org_calendar' ? (
          <ProtectedRoute allowedRoles={['organisation']} onUnauthorized={() => navigatePublic('auth', 'organisation')}>
            <OrganisationDashboardD
              key={phaseTab}
              initialTab={phaseTab === 'org_calendar' ? 'calendar' : 'weddings'}
              onOpenWeddingInStudio={handleOpenWeddingInStudio}
              onAnnouncementPublished={refreshNotifications}
            />
          </ProtectedRoute>
        ) : phaseTab === 'employee' ? (
          <ProtectedRoute allowedRoles={['employee']} onUnauthorized={() => navigatePublic('auth', 'employee')}>
            <EmployeeDashboardD
              onOpenWeddingInStudio={handleOpenWeddingInStudio}
              onUserUpdated={(updated) => setAuthUserState(updated)}
            />
          </ProtectedRoute>
        ) : phaseTab === 'couple' || phaseTab === 'couple_seating' ? (
          <ProtectedRoute allowedRoles={['bride', 'groom', 'couple']} onUnauthorized={() => navigatePublic('auth', 'couple')}>
            <CoupleDashboardD
              user={authUser}
              onOpenWeddingInStudio={handleOpenWeddingInStudio}
              onAnnouncementPublished={refreshNotifications}
            />
          </ProtectedRoute>
        ) : phaseTab === 'guest' ? (
          <ProtectedRoute allowedRoles={['guest']} onUnauthorized={() => navigatePublic('auth', 'guest')}>
            <GuestDashboardD
              user={authUser}
            />
          </ProtectedRoute>
        ) : phaseTab === 'live' ? (
          <Phase2Workspace
            key={authScopeKey || 'anon'}
            customDatasets={customDatasets}
            onOpenDatasetModal={() => setIsDatasetModalOpen(true)}
            pendingDataset={pendingPhase2Dataset}
            onConsumePendingDataset={() => setPendingPhase2Dataset(null)}
            preEventProblem={problem}
            preEventAssignments={
              (activeView === 'cpsat'
                ? cpsatResult?.assignments || greedyResult?.assignments
                : greedyResult?.assignments || cpsatResult?.assignments) || null
            }
            preEventHeaters={
              (activeView === 'cpsat'
                ? cpsatResult?.heater_assignments || greedyResult?.heater_assignments
                : greedyResult?.heater_assignments || cpsatResult?.heater_assignments) || null
            }
            onSessionSync={setLiveSessionInfo}
            externalBotUpdate={pendingBotUpdate}
            onConsumeExternalBotUpdate={() => setPendingBotUpdate(null)}
          />
        ) : phaseTab === 'lab' ? (
          <DeveloperLabPanel
            scenarios={scenarios}
            customLabProblem={customLabProblem}
            onOpenDatasetModal={() => setIsDatasetModalOpen(true)}
            onSelectGuestExplain={(gid, ctx) => {
              setLabExplainContext({ ...ctx, guestId: gid })
            }}
          />
        ) : !problem ? (
          <div className="min-h-[62vh] flex items-center justify-center py-10 px-4">
            <section className="jaipur-card w-full max-w-md rounded-2xl overflow-hidden shadow-md">
              <div className="p-6 sm:p-7 text-center space-y-4">
                <div className="mx-auto h-12 w-12 rounded-xl border border-[#d97706] shadow-xs bg-[#fdf0f5] flex items-center justify-center">
                  <Database className="h-5 w-5 text-[#9f1d45]" />
                </div>
                <div className="space-y-1.5">
                  <h2 className="font-royal text-xl font-bold text-[#7a1837]">
                    Your Seating Workspace Is Ready
                  </h2>
                  <p className="text-xs text-[#6e525b] leading-relaxed">
                    New workspaces start empty with zero sample guests or tables. Upload your CSV/JSON roster or open a saved wedding from your dashboard.
                  </p>
                </div>
                <div className="pt-1 flex justify-center">
                  <button
                    type="button"
                    onClick={() => setIsDatasetModalOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c23b5a] px-5 py-2.5 text-xs font-bold text-[#fff8f0] shadow-xs hover:opacity-95 transition cursor-pointer"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    Upload CSV / JSON Dataset
                  </button>
                </div>
              </div>
            </section>
          </div>
        ) : (
          <>
            {/* Hawa Mahal Royal Hero + Generalised Event Configuration Studio */}
            <section className="jaipur-card rounded-2xl overflow-hidden">
              {/* Image 1: Hawa Mahal Panoramic Palace Banner */}
              <div className="relative h-44 sm:h-48 w-full overflow-hidden border-b border-[#e2bfa9]">
                <img
                  src="/jaipur/01-hawa-mahal.jpg"
                  alt="Jaipur Hawa Mahal Royal Banner"
                  className="h-full w-full object-cover object-[center_26%] scale-[1.03]"
                />
                <div className="absolute inset-0 bg-gradient-to-r from-[#4b1024]/90 via-[#7a1837]/68 to-[#1f2a68]/30" />
                <div className="absolute inset-0 bg-gradient-to-t from-[#3a0d1c]/80 via-transparent to-transparent" />

                <div className="absolute inset-0 p-5 sm:p-6 flex flex-col justify-between">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider border backdrop-blur-sm bg-white/20 text-[#fff6ec] border-white/35">
                        <Database className="h-3 w-3" />
                        {(problem?.event_config?.event_type || 'wedding').replace('_', ' ')} Event
                      </span>
                      {problemSummary && (
                        <span className="font-mono text-[11px] text-[#f9d7e3]">
                          {problemSummary.guestCount} guests &middot; {problemSummary.tableCount} tables &middot; {problemSummary.allocatableSeats} allocatable seats
                        </span>
                      )}
                    </div>

                    <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full bg-black/25 backdrop-blur-sm border border-[#f5c89b]/40 px-3 py-1 text-[10px] font-semibold tracking-wider uppercase text-[#fde6c8]">
                      ✦ Unified Multi-Constraint Optimisation Engine ✦
                    </span>
                  </div>

                  <div className="flex flex-wrap items-end justify-between gap-4">
                    <div className="min-w-0 max-w-2xl">
                      <h2 className="font-royal text-2xl sm:text-3xl font-bold text-[#fffaf2] drop-shadow-xs truncate">
                        {problem?.name || 'Configure Your Event...'}
                      </h2>
                      <p className="text-xs text-[#fce4ec] mt-1">
                        Simultaneous capacity, reserved buffers, mandatory sit-together pairs, accessibility, thermal comfort, social circles &amp; conflicts.
                      </p>
                    </div>

                    {/* Saved Custom Datasets Switcher + Live Reallocation Handoff */}
                    <div className="flex flex-wrap items-center gap-2">
                      {customDatasets.length > 0 && (
                        <select
                          aria-label="Saved imported datasets"
                          value={selectedDatasetId}
                          onChange={(e) => loadCustomDataset(e.target.value)}
                          className="rounded-xl border border-[#f0c5a8]/70 bg-[#fffaf4]/95 px-3 py-2 text-xs font-medium text-[#3b1c14] focus:border-[#d97706] focus:outline-none max-w-xs shadow-sm"
                        >
                          <option value="__active_event__">Active Configured Event</option>
                          <optgroup label="Imported / Saved Events">
                            {customDatasets.map((d) => (
                              <option key={d.id} value={d.id}>
                                ★ {d.title} ({d.problem.guests.length}g / {d.problem.tables.length}t)
                              </option>
                            ))}
                          </optgroup>
                        </select>
                      )}

                      {selectedCustom && (
                        <button
                          type="button"
                          onClick={() => handleDeleteCustomDataset(selectedCustom.id)}
                          title="Delete saved dataset"
                          className="inline-flex items-center gap-1 rounded-xl border border-red-300/80 bg-red-50/95 px-2.5 py-2 text-xs font-medium text-red-700 hover:bg-red-100 transition cursor-pointer"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={handleReset}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-white/40 bg-white/90 px-3 py-2 text-xs font-semibold text-[#5a2232] hover:bg-white transition cursor-pointer shadow-xs"
                      >
                        <RotateCcw className="h-3.5 w-3.5" /> Reset
                      </button>

                      <button
                        type="button"
                        onClick={handleSendCurrentToPhase2}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-[#d97706] border border-[#fde68a]/50 px-3.5 py-2 text-xs font-bold text-[#fffaf2] hover:bg-[#b45309] transition cursor-pointer shadow-xs"
                        title="Send this event roster to Live-Event Reallocation"
                      >
                        Open in Live-Event Reallocation <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              </div>

              {/* Event Configuration Workflow Controls */}
              <div className="border-b border-[#efdccb] bg-[#fffaf4] px-4 sm:px-5 py-3.5">
                <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-12 gap-2.5 items-end">
                  <div className="col-span-2 sm:col-span-2 lg:col-span-4">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Event Name
                    </label>
                    <input
                      type="text"
                      value={eventForm.event_name}
                      onChange={(e) => {
                        const nextName = e.target.value
                        setEventForm({ ...eventForm, event_name: nextName })
                        if (problem) {
                          setProblem({
                            ...problem,
                            name: nextName,
                            event_config: { ...(problem.event_config || {}), event_name: nextName },
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#3b1521]"
                    />
                  </div>
                  <div className="col-span-2 sm:col-span-2 lg:col-span-3">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Event Type
                    </label>
                    <select
                      value={eventForm.event_type}
                      onChange={(e) => {
                        const nextType = e.target.value
                        setEventForm({ ...eventForm, event_type: nextType })
                        if (problem) {
                          setProblem({
                            ...problem,
                            event_config: { ...(problem.event_config || {}), event_type: nextType },
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2 py-1.5 text-xs font-semibold text-[#3b1521]"
                    >
                      {(platformSchema?.event_types || [
                        { id: 'wedding', label: 'Wedding Ceremony' },
                        { id: 'reception', label: 'Wedding Reception / Banquet' },
                        { id: 'conference', label: 'Conference / Summit' },
                        { id: 'corporate_event', label: 'Corporate Gala / Offsite' },
                        { id: 'custom', label: 'Custom Event' },
                      ]).map((et) => (
                        <option key={et.id} value={et.id}>
                          {et.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="lg:col-span-1">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Guests
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={1000}
                      value={eventForm.guest_count}
                      onChange={(e) => {
                        const raw = e.target.value
                        setEventForm((prev) => ({ ...prev, guest_count: raw }))
                        const parsed = parseInt(raw, 10)
                        if (raw !== '' && !Number.isNaN(parsed) && parsed >= 1) {
                          handleResizeProblem({
                            guestCount: Math.min(1000, parsed),
                            updateExistingCapacity: false,
                            preserveName: true,
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2 py-1.5 font-mono text-xs font-semibold text-[#3b1521]"
                    />
                  </div>
                  <div className="lg:col-span-1">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Tables
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={200}
                      value={eventForm.table_count}
                      onChange={(e) => {
                        const raw = e.target.value
                        setEventForm((prev) => ({ ...prev, table_count: raw }))
                        const parsed = parseInt(raw, 10)
                        if (raw !== '' && !Number.isNaN(parsed) && parsed >= 1) {
                          handleResizeProblem({
                            tableCount: Math.min(200, parsed),
                            tableCapacity: Math.max(1, Number(eventForm.default_table_capacity) || 10),
                            updateExistingCapacity: false,
                            preserveName: true,
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2 py-1.5 font-mono text-xs font-semibold text-[#3b1521]"
                    />
                  </div>
                  <div className="lg:col-span-2">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Seats / Table
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={40}
                      value={eventForm.default_table_capacity}
                      onChange={(e) => {
                        const raw = e.target.value
                        setEventForm((prev) => ({ ...prev, default_table_capacity: raw }))
                        const parsed = parseInt(raw, 10)
                        if (raw !== '' && !Number.isNaN(parsed) && parsed >= 1) {
                          handleResizeProblem({
                            tableCapacity: Math.min(40, parsed),
                            updateExistingCapacity: true,
                            preserveName: true,
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2 py-1.5 font-mono text-xs font-semibold text-[#3b1521]"
                    />
                  </div>
                  <div className="lg:col-span-1">
                    <label className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#7a1837]">
                      Reserved
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={20}
                      value={eventForm.reserved_seats_default}
                      onChange={(e) => {
                        const raw = e.target.value
                        setEventForm((prev) => ({ ...prev, reserved_seats_default: raw }))
                        const parsed = parseInt(raw, 10)
                        if (raw !== '' && !Number.isNaN(parsed) && parsed >= 0) {
                          handleResizeProblem({
                            reservedSeats: Math.min(20, parsed),
                            updateExistingCapacity: false,
                            preserveName: true,
                          })
                        }
                      }}
                      className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2 py-1.5 font-mono text-xs font-semibold text-[#3b1521]"
                    />
                  </div>
                </div>

                {/* Venue Priority Resource Counts: Accessible & Heater Tables */}
                {problem && (
                  <div className="mt-2.5 pt-2.5 border-t border-[#efdccb]/80 flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-3 text-xs">
                      <label className="inline-flex items-center gap-2">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-[#1f2a68]">
                          Access Tables (Wheelchair)
                        </span>
                        <input
                          type="number"
                          min={0}
                          max={problem.tables.filter((t) => t.available !== false).length}
                          value={problem.tables.filter((t) => t.available !== false && t.accessible).length}
                          onChange={(e) =>
                            handleAdjustTableResources({ accessibleCount: e.target.value })
                          }
                          className="w-16 rounded-lg border border-[#c7cdf0] bg-white px-2 py-1 font-mono text-xs font-semibold text-[#1f2a68]"
                        />
                      </label>

                      <label className="inline-flex items-center gap-2">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-[#9a3412]">
                          Heater Tables (Elderly)
                        </span>
                        <input
                          type="number"
                          min={0}
                          max={problem.tables.filter((t) => t.available !== false).length}
                          value={problem.tables.filter((t) => t.available !== false && t.near_heater).length}
                          onChange={(e) =>
                            handleAdjustTableResources({ heaterCount: e.target.value })
                          }
                          className="w-16 rounded-lg border border-[#fed7aa] bg-white px-2 py-1 font-mono text-xs font-semibold text-[#9a3412]"
                        />
                      </label>
                    </div>
                    <span className="text-[11px] font-medium text-[#7c5647]">
                      Priority: <strong className="text-[#7a1837]">Wheelchair</strong> &rarr;{' '}
                      <strong className="text-[#9a3412]">Elderly + Heater</strong> &rarr;{' '}
                      <strong className="text-[#6d28d9]">Family</strong> &rarr;{' '}
                      <strong className="text-[#1f2a68]">Diplomacy</strong>
                    </span>
                  </div>
                )}
              </div>

              {/* KPI Overview Strip */}
              {problemSummary && (
                <div className="p-4 sm:p-5 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 bg-[#fffaf4]/70">
                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48] flex items-center gap-1">
                      <Users className="h-3 w-3 text-[#b5335d]" /> Guests
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">
                      {problemSummary.guestCount}
                      <span className="text-[11px] font-normal text-[#8c6454]">
                        {' '}({problemSummary.vipCount} VIP)
                      </span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      Allocatable Seats
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">
                      {problemSummary.allocatableSeats}
                      <span className="text-[11px] font-normal text-[#8c6454]">
                        {' '}({problemSummary.reservedSeats} res.)
                      </span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      <span>Capacity Fill</span>
                      <span className="font-mono text-[#5c2635]">{problemSummary.utilizationPct}%</span>
                    </div>
                    <div className="mt-2.5 h-2 w-full rounded-full bg-[#f0dfd2] overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all ${problemSummary.totalSpaceRequired > problemSummary.allocatableSeats
                            ? 'bg-red-600'
                            : problemSummary.utilizationPct > 90
                              ? 'bg-amber-500'
                              : 'bg-gradient-to-r from-[#b5335d] to-[#d97706]'
                          }`}
                        style={{ width: `${problemSummary.utilizationPct}%` }}
                      />
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      Families / Circles
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#1f2a68]">
                      {problemSummary.familyCount}
                      <span className="text-[#c59d8a] font-normal"> / </span>
                      <span className="text-[#047857]">{problemSummary.socialGroupCount}</span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      Elderly / Wheelchair
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#3b1521]">
                      {problemSummary.elderlyCount}
                      <span className="text-[#c59d8a] font-normal"> / </span>
                      <span className="text-[#1f2a68]">{problemSummary.wheelchairCount}</span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#e6cbb8] bg-white/85 px-3.5 py-2.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
                      Conflicts / Sit-With
                    </div>
                    <div className="mt-1 font-mono text-lg font-bold text-[#b91c1c]">
                      {problemSummary.conflictPairs}
                      <span className="text-[#c59d8a] font-normal"> / </span>
                      <span className="text-[#6d28d9]">{problemSummary.mandatoryGroupCount}</span>
                    </div>
                  </div>
                </div>
              )}
            </section>

            {error && (
              <div className="rounded-xl border border-red-300 bg-red-50/95 px-4 py-3 text-xs text-red-800 flex items-center gap-2 shadow-xs">
                <ShieldAlert className="h-4 w-4 shrink-0 text-red-600" />
                <span>
                  <strong>Error:</strong> {error}
                </span>
              </div>
            )}

            {cpsatResult?.status === 'INFEASIBLE' && (
              <div className="rounded-xl border border-red-300 bg-red-50/95 px-4 py-3 text-xs text-red-900 flex items-start gap-2.5 shadow-xs">
                <ShieldAlert className="h-4 w-4 shrink-0 text-red-600 mt-0.5" />
                <div>
                  <p className="font-bold">CP-SAT Proved This Event Configuration Infeasible</p>
                  <p className="mt-0.5 text-red-800">
                    {cpsatResult.infeasibility_reason ||
                      'Hard constraints conflict under current allocatable seats, accessibility bays, or mandatory sit-together links.'}
                  </p>
                </div>
              </div>
            )}

            {/* 1a. Configurable Constraint Rules & Objective Engine */}
            {problem && problemSummary && (
              <ConstraintConfigurator
                problem={problem}
                summary={problemSummary}
                schema={platformSchema}
                onChangeConstraints={(nextConstraints) =>
                  handleProblemChange({ ...problem, constraints: nextConstraints })
                }
                onChangeWeights={(nextWeights) =>
                  handleProblemChange({ ...problem, weights: nextWeights })
                }
                onChangeMode={(nextMode) =>
                  handleProblemChange({
                    ...problem,
                    event_config: { ...(problem.event_config || {}), optimisation_mode: nextMode },
                  })
                }
                onChangeEventConfig={(nextEvCfg) =>
                  handleProblemChange({
                    ...problem,
                    event_config: nextEvCfg,
                  })
                }
              />
            )}

            {/* 1a-ii. Sparse Seating Diplomacy & Protocol Rules */}
            {problem && (
              <DiplomacyRulesPanel
                problem={problem}
                onChangeProblem={handleProblemChange}
              />
            )}

            {/* 1b. Find the Perfect Match — Full-Width Horizontal Strip (Image 4: Perfect Match) */}
            <section className="jaipur-card rounded-2xl p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-5">
              <div className="flex items-center gap-4 min-w-0">
                {/* Image 4: Vintage Jaipur Tiger Matchbox Art */}
                <div className="h-20 w-16 shrink-0 rounded-xl overflow-hidden border-2 border-[#e06a92] shadow-md bg-[#f8b3ca]">
                  <img
                    src="/jaipur/04-perfect-match.jpg"
                    alt="You Are My Perfect Match Jaipur Art"
                    className="h-full w-full object-cover object-center"
                  />
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2.5">
                    <Cpu className="h-5 w-5 text-[#9f1d45] shrink-0" />
                    <h2 className="font-royal text-2xl sm:text-3xl font-bold tracking-tight text-[#7a1837]">
                      Find the Perfect Match
                    </h2>
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3 shrink-0">
                <button
                  type="button"
                  onClick={() => setIsDatasetModalOpen(true)}
                  className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#e5a3ba] bg-[#fdf0f5] px-4 py-2.5 text-xs font-semibold text-[#9f1d45] hover:bg-[#fae0ea] transition cursor-pointer"
                >
                  <Upload className="h-3.5 w-3.5" />
                  Upload Dataset
                  {customDatasets.length > 0 && (
                    <span className="ml-0.5 rounded-full bg-[#9f1d45]/15 px-1.5 py-0.2 text-[10px] font-mono font-bold text-[#9f1d45]">
                      {customDatasets.length}
                    </span>
                  )}
                </button>

                <button
                  type="button"
                  disabled={!problem || runningAction !== null}
                  onClick={handleCompareBoth}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#9f1d45] via-[#be315a] to-[#c96228] px-5 py-2.5 text-xs font-bold text-[#fffaf2] shadow-md hover:brightness-105 disabled:opacity-50 transition cursor-pointer"
                >
                  <Sparkles className="h-4 w-4 text-[#fde68a]" />
                  {runningAction === 'compare'
                    ? 'Running Greedy & CP-SAT...'
                    : 'Compare Both Solvers'}
                </button>
              </div>
            </section>

            {/* 2. Seating Visualisation */}
            {problem && (
              <SeatingCanvas
                problem={problem}
                greedy={greedyResult}
                cpsat={cpsatResult}
                activeView={activeView}
                onSelectView={setActiveView}
                onInspectGuest={(gid) => setExplainedGuestId(gid)}
              />
            )}

            {/* 3. Interactive Dataset & Input Editor */}
            {problem && (
              <InputEditor
                problem={problem}
                onChangeProblem={handleProblemChange}
                onResizeProblem={handleResizeProblem}
                onOpenDatasetModal={() => setIsDatasetModalOpen(true)}
              />
            )}
          </>
        )}

      </main>

      {/* Global Upload / Load Dataset Modal */}
      <DatasetModal
        isOpen={isDatasetModalOpen}
        onClose={() => setIsDatasetModalOpen(false)}
        activePhase={phaseTab === 'live' ? 'phase2' : 'phase1'}
        onLoadDataset={handleLoadNewDataset}
      />

      {/* Phase 4A WHY Engine & Counterfactual Side Drawer */}
      <GuestExplainDrawer
        isOpen={
          (explainedGuestId !== null && phaseTab === 'event') ||
          (labExplainContext !== null && phaseTab === 'lab')
        }
        onClose={() => {
          setExplainedGuestId(null)
          setLabExplainContext(null)
        }}
        problem={phaseTab === 'lab' && labExplainContext ? labExplainContext.problem : problem}
        assignments={
          phaseTab === 'lab' && labExplainContext
            ? labExplainContext.solution?.assignments || {}
            : (activeView === 'cpsat' ? cpsatResult : greedyResult)?.assignments || {}
        }
        guestId={
          phaseTab === 'lab' && labExplainContext ? labExplainContext.guestId : explainedGuestId
        }
        solverName={
          phaseTab === 'lab' && labExplainContext
            ? labExplainContext.solverName
            : activeView === 'cpsat'
              ? 'CP-SAT'
              : 'Greedy'
        }
        solverStatus={
          phaseTab === 'lab' && labExplainContext
            ? labExplainContext.solution?.status || 'UNKNOWN'
            : (activeView === 'cpsat' ? cpsatResult : greedyResult)?.status || 'UNKNOWN'
        }
        heaterAssignments={
          phaseTab === 'lab' && labExplainContext
            ? labExplainContext.solution?.heater_assignments || []
            : (activeView === 'cpsat' ? cpsatResult : greedyResult)?.heater_assignments || []
        }
        mode="weighted"
        onSelectGuest={(gid) => {
          if (phaseTab === 'lab' && labExplainContext) {
            setLabExplainContext({ ...labExplainContext, guestId: gid })
          } else {
            setExplainedGuestId(gid)
          }
        }}
      />

      {/* Background-Removed Jaipur Auto-Rickshaw Live Allocation & Diplomacy Chatbot (preserved untouched) */}
      {authUser?.role !== 'guest' && (
        <AutoChatbot
          liveSessionId={liveSessionInfo.sessionId}
          liveProblem={liveSessionInfo.problem}
          fallbackProblem={problem}
          fallbackAssignments={
            (activeView === 'cpsat'
              ? cpsatResult?.assignments || greedyResult?.assignments
              : greedyResult?.assignments || cpsatResult?.assignments) || null
          }
          liveMode={liveSessionInfo.mode}
          timeLimitSeconds={liveSessionInfo.timeLimit}
          onChatbotExecuted={(botRes) => {
            if (botRes.latest_event_result || botRes.initialised_session) {
              setPhaseTab('live')
              setPendingBotUpdate(botRes)
            }
          }}
        />
      )}
    </div>
  )
}
