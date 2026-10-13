import { useEffect, useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useLocation } from 'react-router-dom'
import {
  BarChart3, Building2, CalendarCheck, CalendarDays, Handshake, HandCoins, Inbox, ListChecks, Home, Loader2, LogOut, Menu, MessageSquarePlus, Monitor, Moon, PhoneCall, Settings, SquarePen, Sun, Users, X, Zap,
  type LucideIcon,
} from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { NotificationBell } from '@/components/crm/NotificationBell'
import { DayDrawer } from '@/components/DayDrawer'
import { useConversations } from '@/lib/crm/api'
import { useBusiness } from '@/lib/queries'
import { useSession, useSignOut } from '@/lib/session'
import { applyTheme, useTheme, type ThemeChoice } from '@/lib/theme'
import { cn } from '@/lib/utils'

interface NavItem { to: string; label: string; icon: LucideIcon; end?: boolean; realEstateOnly?: boolean; badge?: 'inbox' }
// Grouped the way an owner thinks about the week: the people asking, the marketing going
// out, how it's working. Real-estate-only screens are hidden for every other business.
const NAV: { title?: string; items: NavItem[] }[] = [
  { items: [{ to: '/app', label: 'Home', icon: Home, end: true }] },
  { title: 'Customers', items: [
    { to: '/app/inbox', label: 'Inbox', icon: Inbox, badge: 'inbox' },
    { to: '/app/contacts', label: 'Contacts', icon: Users },
    { to: '/app/calls', label: 'Calls', icon: PhoneCall },
    { to: '/app/bookings', label: 'Bookings', icon: CalendarCheck },
  ] },
  { title: 'Marketing', items: [
    { to: '/app/calendar', label: 'Calendar', icon: CalendarDays },
    { to: '/app/posts', label: 'Posts', icon: ListChecks },
    { to: '/app/new-post', label: 'New post', icon: SquarePen },
    { to: '/app/campaign', label: 'New campaign', icon: MessageSquarePlus },
    { to: '/app/flash', label: 'Flash offer', icon: Zap },
  ] },
  { title: 'Listings', items: [
    { to: '/app/listings', label: 'Listings', icon: Building2, realEstateOnly: true },
    { to: '/app/referrals', label: 'Referrals', icon: Handshake, realEstateOnly: true },
  ] },
  { title: 'Insights', items: [
    { to: '/app/analytics', label: 'Analytics', icon: BarChart3 },
    { to: '/app/recovery', label: 'Recovery', icon: HandCoins },
  ] },
  { items: [{ to: '/app/settings', label: 'Settings', icon: Settings }] },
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
      <aside className="sticky top-0 hidden h-dvh flex-col bg-night text-night-muted lg:flex">
        <Sidebar />
      </aside>

      {/* Phones and tablets: a top bar with a slide-in panel holding the same sidebar. */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b bg-background/90 px-4 backdrop-blur lg:hidden">
        <Link to="/" aria-label="Home page"><Logo /></Link>
        <span className="ml-auto mr-1"><NotificationBell /></span>
        <button className="inline-flex size-10 items-center justify-center rounded-md hover:bg-accent"
          aria-label="Open menu" aria-expanded={menuOpen} onClick={() => setMenuOpen(true)}>
          <Menu className="size-5" />
        </button>
      </header>
      {menuOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button className="absolute inset-0 bg-black/40 animate-in fade-in duration-300" aria-label="Close menu" onClick={() => setMenuOpen(false)} />
          <div className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-night text-night-muted shadow-xl animate-in slide-in-from-left duration-300">
            <button className="absolute right-3 top-3 inline-flex size-9 items-center justify-center rounded-md text-night-ink hover:bg-white/10"
              aria-label="Close menu" onClick={() => setMenuOpen(false)}><X className="size-4" /></button>
            <Sidebar />
          </div>
        </div>
      )}

      {/* Keyed on the path so each screen fades in as you move between them. */}
      <main className="min-w-0">
        <div key={pathname} className="animate-in fade-in slide-in-from-bottom-1 duration-300"><Outlet /></div>
      </main>
      <DayDrawer />
    </div>
  )
}

function Sidebar() {
  const business = useBusiness()
  const session = useSession()
  const signOut = useSignOut()
  const name = business.data?.profile.name
  const needsYou = useConversations({ status: 'needs_human' }).data?.counts.needs_human ?? 0

  return (
    <>
      <div className="flex h-16 items-center justify-between pl-5 pr-3">
        <Link to="/" aria-label="Home page" className="text-night-ink"><Logo onDark /></Link>
        <span className="hidden lg:block"><NotificationBell onDark /></span>
      </div>
      <nav className="flex flex-1 flex-col gap-0.5 overflow-y-auto px-3 py-2" aria-label="App">
        {NAV.map(g => ({ ...g, items: g.items.filter(n => !n.realEstateOnly || business.data?.profile.industry === 'real_estate') }))
          .filter(g => g.items.length > 0).map((group, gi) => (
          <div key={group.title ?? gi} className={cn(gi > 0 && 'mt-3')}>
            {group.title && <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-night-muted/70">{group.title}</p>}
            {group.items.map(n => (
          <NavLink key={n.to} to={n.to} end={n.end}
            className={({ isActive }) => cn(
              'group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-all duration-200',
              isActive ? 'bg-white/10 font-medium text-night-ink' : 'hover:translate-x-0.5 hover:bg-white/5 hover:text-night-ink',
            )}>
            {({ isActive }) => (<>
              {isActive && <span aria-hidden className="absolute -left-3 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-brand-bright animate-in fade-in zoom-in-50 duration-300" />}
              <n.icon className={cn('size-4 transition-colors', isActive && 'text-brand-bright')} aria-hidden />{n.label}
              {n.badge === 'inbox' && needsYou > 0 && <span className="ml-auto rounded-full bg-pop px-1.5 text-[11px] font-semibold tabular-nums text-pop-ink" aria-label={`${needsYou} need you`}>{needsYou}</span>}
            </>)}
          </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="space-y-3 border-t border-night-line p-3">
        <ThemeSwitch />
        <div className="flex items-center gap-3 rounded-md px-2 py-1.5">
          <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand-bright to-pop text-xs font-semibold text-white">
            {(name ?? '?').slice(0, 1).toUpperCase()}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-night-ink">{name ?? '…'}</p>
            <p className="truncate text-xs">{session.data?.open ? 'Local mode, no sign-in' : session.data?.email}</p>
          </div>
          <button onClick={signOut} className="inline-flex size-8 items-center justify-center rounded-md hover:bg-white/10 hover:text-night-ink" aria-label="Log out" title="Log out">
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
    <div role="radiogroup" aria-label="Appearance" className="grid grid-cols-3 gap-1 rounded-lg bg-white/5 p-1">
      {opts.map(([v, Icon, label]) => (
        <button key={v} role="radio" aria-checked={choice === v} title={label} aria-label={label}
          onClick={() => setChoice(v)}
          className={cn('inline-flex h-7 items-center justify-center rounded-md transition-colors hover:text-night-ink',
            choice === v && 'bg-white/15 text-night-ink shadow-sm')}>
          <Icon className="size-3.5" />
        </button>
      ))}
    </div>
  )
}
