import {
  ChartNoAxesCombined, FlaskConical, History as HistoryIcon, LayoutDashboard, Menu, MonitorPlay, ScanSearch,
  Settings as SettingsIcon, Smartphone, X,
} from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { Link, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { Empty, Loading, PageHeader, StatusMark, buttonClass } from './components/ui'
import { useLive, useRefreshOnFinish } from './lib/hooks'

const Overview = lazy(() => import('./pages/Overview'))
const Simulator = lazy(() => import('./pages/Simulator'))
const Control = lazy(() => import('./pages/Control'))
const Detection = lazy(() => import('./pages/Detection'))
const Traffic = lazy(() => import('./pages/Traffic'))
const HistoryPage = lazy(() => import('./pages/History'))
const ExperimentPage = lazy(() => import('./pages/ExperimentDetail'))
const SettingsPage = lazy(() => import('./pages/Settings'))

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/instagram', label: 'Instagram simulator', icon: Smartphone },
  { to: '/youtube', label: 'YouTube simulator', icon: MonitorPlay },
  { to: '/control', label: 'Experiment control', icon: FlaskConical },
  { to: '/detection', label: 'Bot detection', icon: ScanSearch },
  { to: '/traffic', label: 'Traffic analytics', icon: ChartNoAxesCombined },
  { to: '/history', label: 'Experiment history', icon: HistoryIcon },
  { to: '/settings', label: 'Settings', icon: SettingsIcon },
]

function LiveStatus() {
  const { data: live, isError } = useLive()
  if (isError) return <p className="text-sm text-suspicious">The lab server is not responding.</p>
  if (!live) return <p className="text-sm text-muted">Experiments run only against the mock platform on this machine.</p>
  const { total, planned, active } = live.progress
  const done = total - planned - active
  return (
    <Link to="/control" className="block rounded-md bg-raised p-3 text-sm hover:brightness-110">
      <StatusMark status={live.status} />
      <span className="mt-1 block truncate font-medium">{live.name}</span>
      <span className="mt-2 block h-1 overflow-hidden rounded-full bg-line">
        <span className="block h-full bg-linear-to-r from-human to-automated transition-[width] duration-500" style={{ width: `${(done / total) * 100}%` }} />
      </span>
      <span className="mt-1 block text-muted tabular-nums">{done} of {total} sessions</span>
    </Link>
  )
}

export default function App() {
  useRefreshOnFinish()
  const [menu, setMenu] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => { setMenu(false); window.scrollTo(0, 0) }, [pathname])
  const MenuIcon = menu ? X : Menu

  return (
    <div className="lg:grid lg:grid-cols-[15.5rem_minmax(0,1fr)]">
      <div className="z-20 bg-graphite max-lg:sticky max-lg:top-0 max-lg:border-b lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:border-r">
        <div className="flex items-center justify-between px-5 py-3 lg:pt-6 lg:pb-5">
          <Link to="/" className="flex items-center gap-2.5 text-[17px] leading-tight font-[680] font-stretch-expanded">
            <svg viewBox="0 0 20 16" className="h-4 w-5" aria-hidden>
              <path d="M1 2h11M1 8h6M1 14h17" strokeWidth="3" strokeLinecap="round" className="stroke-human" />
              <path d="M12 8h2" strokeWidth="3" strokeLinecap="round" className="stroke-automated" />
            </svg>
            ViewBot Lab
          </Link>
          <button type="button" className="p-2 lg:hidden" aria-expanded={menu} aria-label={menu ? 'Close menu' : 'Open menu'} onClick={() => setMenu(!menu)}>
            <MenuIcon size={20} />
          </button>
        </div>
        <div className={`${menu ? 'flex' : 'hidden'} flex-1 flex-col justify-between gap-6 px-3 pb-5 lg:flex`}>
          <nav aria-label="Main" className="grid gap-0.5">
            {NAV.map(({ to, label, icon: Icon }) => (
              <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) =>
                `flex items-center gap-3 rounded-md px-3 py-2 transition-colors duration-150 ${isActive
                  ? 'bg-linear-to-r from-human/20 to-automated/15 font-medium text-ink'
                  : 'text-muted hover:bg-raised hover:text-ink'}`}>
                <Icon size={18} aria-hidden />{label}
              </NavLink>
            ))}
          </nav>
          <div className="px-2"><LiveStatus /></div>
        </div>
      </div>
      <main className="mx-auto w-full max-w-[84rem] min-w-0 space-y-5 px-4 py-6 sm:px-8 lg:py-8">
        <Suspense fallback={<Loading />}>
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/instagram" element={<Simulator key="reels" platform="reels" />} />
            <Route path="/youtube" element={<Simulator key="video" platform="video" />} />
            <Route path="/control" element={<Control />} />
            <Route path="/detection" element={<Detection />} />
            <Route path="/traffic" element={<Traffic />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/history/:id" element={<ExperimentPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<>
              <PageHeader title="Page not found" />
              <Empty action={<Link to="/" className={buttonClass()}>Go to the overview</Link>}>There is nothing at this address.</Empty>
            </>} />
          </Routes>
        </Suspense>
      </main>
    </div>
  )
}
