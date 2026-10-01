import { useEffect, useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useLocation } from 'react-router-dom'
import {
  BarChart3, Building2, CalendarDays, Home, Loader2, LogOut, Menu, MessageSquarePlus, Monitor, Moon, Sun, X,
} from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { useBusiness } from '@/lib/queries'
import { useSession, useSignOut } from '@/lib/session'
import { applyTheme, useTheme, type ThemeChoice } from '@/lib/theme'
import { cn } from '@/lib/utils'

const NAV = [
  { to: '/app', label: 'Home', icon: Home, end: true },
  { to: '/app/calendar', label: 'Calendar', icon: CalendarDays },
  { to: '/app/campaign', label: 'New campaign', icon: MessageSquarePlus },
  { to: '/app/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/app/business', label: 'Business', icon: Building2 },
]

/** Gate + frame for everything under /app: signed in, onboarded, then the shell. */
export function AppShell() {
  const session = useSession()
  const [menuOpen, setMenuOpen] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => setMenuOpen(false), [pathname])
  useEffect(() => {
    applyTheme()
    return () => document.documentElement.classList.remove('dark')
  }, [])

  if (session.isPending) {
    return <div className="grid min-h-dvh place-items-center"><Loader2 className="size-5 animate-spin text-muted-foreground" aria-label="Loading" /></div>
  }
  if (!session.data?.signed_in) return <Navigate to="/login" replace />
  if (session.data.needs_onboarding) return <Navigate to="/onboarding" replace />

  return (
    <div className="min-h-dvh bg-subtle lg:grid lg:grid-cols-[240px_1fr]">
      <aside className="sticky top-0 hidden h-dvh flex-col border-r bg-background lg:flex">
        <Sidebar />
      </aside>

      {/* Phones and tablets: a top bar with a slide-in panel holding the same sidebar. */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b bg-background/90 px-4 backdrop-blur lg:hidden">
        <Link to="/app"><Logo /></Link>
        <button className="inline-flex size-10 items-center justify-center rounded-md hover:bg-accent"
          aria-label="Open menu" aria-expanded={menuOpen} onClick={() => setMenuOpen(true)}>
          <Menu className="size-5" />
        </button>
      </header>
      {menuOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button className="absolute inset-0 bg-black/40" aria-label="Close menu" onClick={() => setMenuOpen(false)} />
          <div className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-background shadow-xl">
            <button className="absolute right-3 top-3 inline-flex size-9 items-center justify-center rounded-md hover:bg-accent"
              aria-label="Close menu" onClick={() => setMenuOpen(false)}><X className="size-4" /></button>
            <Sidebar />
          </div>
        </div>
      )}

      <main className="min-w-0"><Outlet /></main>
    </div>
  )
}

function Sidebar() {
  const business = useBusiness()
  const session = useSession()
  const signOut = useSignOut()
  const name = business.data?.profile.name

  return (
    <>
      <div className="flex h-16 items-center px-5"><Link to="/app"><Logo /></Link></div>
      <nav className="flex flex-1 flex-col gap-0.5 px-3 py-2" aria-label="App">
        {NAV.map(n => (
          <NavLink key={n.to} to={n.to} end={n.end}
            className={({ isActive }) => cn(
              'flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors',
              isActive ? 'bg-accent font-medium text-foreground' : 'text-muted-foreground hover:bg-accent/60 hover:text-foreground',
            )}>
            <n.icon className="size-4" aria-hidden />{n.label}
          </NavLink>
        ))}
      </nav>
      <div className="space-y-3 border-t p-3">
        <ThemeSwitch />
        <div className="flex items-center gap-3 rounded-md px-2 py-1.5">
          <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-soft text-xs font-semibold text-brand">
            {(name ?? '?').slice(0, 1).toUpperCase()}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{name ?? '…'}</p>
            <p className="truncate text-xs text-muted-foreground">{session.data?.open ? 'Local mode, no sign-in' : session.data?.email}</p>
          </div>
          <button onClick={signOut} className="inline-flex size-8 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground" aria-label="Log out" title="Log out">
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </>
  )
}

function ThemeSwitch() {
  const { choice, setChoice } = useTheme()
  const opts: [ThemeChoice, typeof Sun, string][] = [['light', Sun, 'Light'], ['dark', Moon, 'Dark'], ['system', Monitor, 'Match device']]
  return (
    <div role="radiogroup" aria-label="Appearance" className="grid grid-cols-3 gap-1 rounded-lg bg-muted p-1">
      {opts.map(([v, Icon, label]) => (
        <button key={v} role="radio" aria-checked={choice === v} title={label} aria-label={label}
          onClick={() => setChoice(v)}
          className={cn('inline-flex h-7 items-center justify-center rounded-md text-muted-foreground transition-colors',
            choice === v && 'bg-background text-foreground shadow-sm')}>
          <Icon className="size-3.5" />
        </button>
      ))}
    </div>
  )
}
