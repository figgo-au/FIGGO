import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { LogOut, Monitor, Moon, MoreHorizontal, Sun } from 'lucide-react'
import { Loading, Notice } from '@/components/app/page'
import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/ui/button'
import { brand } from '@/config/brand'
import { LOGO_LINK, NAV, type NavItem } from '@/config/nav'
import { ApiError, api } from '@/lib/api'
import { getCredits, type Credits } from '@/lib/credits'
import { myBusiness, type Business } from '@/lib/businessSetup'
import { useAppTheme, type ThemeChoice } from '@/lib/theme'
import { cn } from '@/lib/utils'

// The frame for every page behind login (DESIGN.md, section 5). Phones first, because most
// owners will use FIGGO on one (Kalam, 7 Nov):
// - phones and tablets: a top bar (logo; the business's initial opens the account sheet:
//   theme and log out) and a tab bar along the bottom, in reach of a thumb;
// - desktops (lg, 1024px and up): a white sidebar with the menu in groups, the month's
//   picture credits, the theme and the account (FIGGO Pro, 9 Dec 2026).
// Not logged in: sent to log in. No business yet: sent to set it up. While it is open, the
// light or dark choice applies.
//
// It is a layout route (App.tsx): it stays on screen while the person moves between the
// pages inside it, and only the page in the middle (<Outlet />) changes. So the business is
// fetched once, when the person enters the app, not again on every page (7 Nov: each page
// used to draw its own frame, and each new frame asked the server again). Pages get it with
// useBusiness().

type Me = { email: string; name: string }

// The bottom bar holds at most this many; past that, the last tab is "More".
const MAX_TABS = 5
const ITEMS: NavItem[] = NAV.flatMap(group => group.items)
const TABS = ITEMS.length > MAX_TABS ? ITEMS.slice(0, MAX_TABS - 1) : ITEMS
const MORE = ITEMS.slice(TABS.length)

export function AppLayout() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [business, setBusiness] = useState<Business | null>(null)
  const [me, setMe] = useState<Me | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const credits = useCredits(pathname)
  // The page the account sheet was opened on: moving to another page closes it.
  const [sheetOpenOn, setSheetOpenOn] = useState<string | null>(null)
  const [theme, setTheme] = useAppTheme()

  // React Router makes a new `navigate` every time the address changes. An effect that
  // listed it would run again on every page, and fetch the business again: the very thing
  // this frame exists to avoid. An effect event always calls the current one without being
  // a reason to re-run.
  const sendTo = useEffectEvent((to: string) => navigate(to, { replace: true }))

  // Once, when the person enters the app.
  useEffect(() => {
    const controller = new AbortController()
    myBusiness(controller.signal)
      .then(found => {
        if (found) setBusiness(found)
        else sendTo('/setup')
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        if (error instanceof ApiError && error.status === 401) sendTo('/login')
        else setProblem(error instanceof Error ? error.message : 'Something went wrong.')
      })
    // Only for the "who's logged in" line; the page works without it.
    api<Me>('/api/auth/me', { signal: controller.signal }).then(setMe).catch(() => undefined)
    return () => controller.abort()
  }, [])

  // One function for the sheet's whole life: the sheet re-runs its set-up when it changes.
  const closeSheet = useCallback(() => setSheetOpenOn(null), [])

  async function logOut() {
    await api('/api/auth/logout', { method: 'POST' }).catch(() => undefined)
    navigate('/login', { replace: true })
  }

  const account = { business, me, credits, theme, onTheme: setTheme, onLogOut: () => void logOut() }

  return (
    <div className="min-h-dvh bg-background text-foreground lg:grid lg:grid-cols-[240px_minmax(0,1fr)]">
      <a href="#main" className="sr-only rounded-md bg-primary px-4 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50">
        Skip to content
      </a>

      <Sidebar {...account} />

      {/* Phones and tablets: the top bar. */}
      <header className="sticky top-0 z-30 border-b bg-card/90 pt-[env(safe-area-inset-top)] backdrop-blur-md lg:hidden">
        <div className="flex h-14 items-center justify-between gap-3 px-4 sm:px-6">
          <Link to={LOGO_LINK} aria-label={`${brand.name} home page`} className="rounded-md"><Logo /></Link>
          <button type="button" onClick={() => setSheetOpenOn(pathname)} aria-label="Your account and settings"
            aria-expanded={sheetOpenOn === pathname} aria-haspopup="dialog"
            className="rounded-full focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
            <Avatar name={business?.name} className="size-9" />
          </button>
        </div>
      </header>

      <main id="main" tabIndex={-1} className="min-w-0 pb-[calc(5.5rem+env(safe-area-inset-bottom))] outline-none lg:pb-0">
        {/* Keyed on the address, so each screen fades in as you move to it. */}
        <div key={screenKey(pathname)} className="page-enter mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-8 lg:px-10 lg:py-10">
          {problem && <Notice title={`${brand.name} couldn't open your business`} onRetry={() => window.location.reload()}>{problem}</Notice>}
          {!problem && !business && <Loading label="Opening your business…" />}
          {business && <Outlet context={business} />}
        </div>
      </main>

      <TabBar onMore={() => setSheetOpenOn(pathname)} />
      {sheetOpenOn === pathname && <AccountSheet {...account} onClose={closeSheet} />}
    </div>
  )
}

// The month's credits, for the sidebar's meter. Asked again on each page, since making a
// picture on one page uses them; a small request. Unknown (still asking, or the server
// couldn't say) is null, and the meter isn't shown: never a guessed 0.
function useCredits(pathname: string): Credits | null {
  const [credits, setCredits] = useState<Credits | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    getCredits(controller.signal).then(setCredits).catch(() => undefined)
    return () => controller.abort()
  }, [pathname])
  return credits
}

type AccountProps = {
  business: Business | null; me: Me | null; credits: Credits | null; theme: ThemeChoice
  onTheme: (choice: ThemeChoice) => void; onLogOut: () => void
}

// Desktop: white, with a line between it and the page. The page you're on is a soft leaf
// band with a green bar at its left edge and a green icon (the design lab's FIGGO Pro menu).
function Sidebar({ business, me, credits, theme, onTheme, onLogOut }: AccountProps) {
  return (
    <aside aria-label="App" className="sticky top-0 hidden h-dvh flex-col border-r bg-card lg:flex">
      {/* px-6: the logo starts where the menu's icons and labels do (12px to the boxes, 12px
          inside them), so the sidebar has one left edge. */}
      <div className="px-6 pt-6 pb-5">
        <Link to={LOGO_LINK} aria-label={`${brand.name} home page`} className="inline-flex rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring">
          <Logo className="h-8" />
        </Link>
      </div>

      <nav aria-label="Main" className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 py-1">
        {NAV.map((group, gi) => (
          <div key={group.title ?? gi}>
            {group.title && <p className="px-3 pb-1.5 text-[11px] font-semibold tracking-[0.08em] text-muted-foreground uppercase">{group.title}</p>}
            <ul className="space-y-0.5">
              {group.items.map(item => (
                <li key={item.to}>
                  <NavLink to={item.to}
                    className={({ isActive }) => cn(
                      'relative flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors',
                      'focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring',
                      isActive
                        ? 'bg-leaf-soft font-semibold text-foreground before:absolute before:top-1/2 before:-left-3 before:h-[18px] before:w-[3px] before:-translate-y-1/2 before:rounded-r-sm before:bg-leaf-ink [&_svg]:text-leaf-ink'
                        : 'text-muted-foreground hover:bg-muted hover:text-foreground',
                    )}>
                    <item.icon className="size-4 shrink-0" aria-hidden="true" />
                    {item.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      <div className="space-y-3 border-t p-4">
        {credits && <PictureCredits credits={credits} />}
        <ThemeSwitch value={theme} onChange={onTheme} />
        <div className="flex items-center gap-3 rounded-lg border bg-background px-3 py-2.5">
          <Avatar name={business?.name} className="size-9" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold" title={business?.name}>{business?.name ?? '…'}</p>
            {me && <p className="truncate text-xs text-muted-foreground" title={me.email}>{me.email}</p>}
          </div>
          <button type="button" onClick={onLogOut} aria-label="Log out" title="Log out"
            className="grid size-9 shrink-0 place-items-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring">
            <LogOut className="size-4" aria-hidden="true" />
          </button>
        </div>
      </div>
    </aside>
  )
}

// Pictures left this month, as a line and a bar (credits only, never money: Kalam, 8 Dec).
// The reel's seconds are on the screens that make reels.
function PictureCredits({ credits }: { credits: Credits }) {
  const { left, limit } = credits.pictures
  const share = limit ? Math.round((left / limit) * 100) : 0
  return (
    <div>
      <p className="flex items-baseline justify-between gap-2 text-xs text-muted-foreground">
        <span>Pictures this month</span>
        <span className="font-medium text-foreground tabular-nums">{left} left</span>
      </p>
      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted" role="meter" aria-label="Picture credits left this month"
        aria-valuemin={0} aria-valuemax={limit} aria-valuenow={left}>
        <div className={cn('h-full rounded-full', share > 20 ? 'bg-leaf-ink' : 'bg-fig')} style={{ width: `${share}%` }} />
      </div>
    </div>
  )
}

// Phones and tablets: the menu along the bottom, each tab at least 56px tall, above the
// phone's home bar.
function TabBar({ onMore }: { onMore: () => void }) {
  const tab = 'flex min-h-14 flex-col items-center justify-center gap-1 rounded-lg text-[11px] font-medium focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ring'
  const iconPill = 'grid h-8 w-14 place-items-center rounded-md transition-colors'
  return (
    <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 border-t bg-card/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-md lg:hidden">
      <ul className="mx-auto grid max-w-xl px-2 py-1.5" style={{ gridTemplateColumns: `repeat(${TABS.length + (MORE.length ? 1 : 0)}, minmax(0, 1fr))` }}>
        {TABS.map(item => (
          <li key={item.to}>
            <NavLink to={item.to} className={({ isActive }) => cn(tab, isActive ? 'text-foreground' : 'text-muted-foreground')}>
              {({ isActive }) => (<>
                <span className={cn(iconPill, isActive && 'bg-leaf-soft text-leaf-ink')}><item.icon className="size-5" aria-hidden="true" /></span>
                <span className={cn(isActive && 'font-semibold')}>{item.label}</span>
              </>)}
            </NavLink>
          </li>
        ))}
        {MORE.length > 0 && (
          <li>
            <button type="button" onClick={onMore} className={cn(tab, 'w-full text-muted-foreground')}>
              <span className={iconPill}><MoreHorizontal className="size-5" aria-hidden="true" /></span>More
            </button>
          </li>
        )}
      </ul>
    </nav>
  )
}

// Phones and tablets: the account, the theme, log out (and any menu entries the tab bar
// had no room for), in a sheet that rises from the bottom. Escape or a tap outside closes
// it; focus moves in when it opens and back when it closes; the page behind doesn't scroll.
function AccountSheet({ business, me, credits, theme, onTheme, onLogOut, onClose }: AccountProps & { onClose: () => void }) {
  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null
    panel.current?.focus()
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = overflow
      opener?.focus()
    }
  }, [onClose])

  return (
    <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Your account and settings">
      <button type="button" tabIndex={-1} aria-hidden="true" className="fade-in absolute inset-0 bg-black/40" onClick={onClose} />
      <div ref={panel} tabIndex={-1}
        className="slide-up absolute inset-x-0 bottom-0 mx-auto max-w-xl rounded-t-3xl border-t bg-card px-5 pt-3 pb-[calc(1.25rem+env(safe-area-inset-bottom))] shadow-lift outline-none">
        <div aria-hidden="true" className="mx-auto mb-4 h-1.5 w-10 rounded-full bg-border" />
        <div className="flex items-center gap-3">
          <Avatar name={business?.name} className="size-11 text-base" />
          <div className="min-w-0 flex-1">
            <p className="truncate font-semibold">{business?.name ?? '…'}</p>
            {me && <p className="truncate text-sm text-muted-foreground">{me.email}</p>}
          </div>
        </div>

        {credits && <div className="mt-5"><PictureCredits credits={credits} /></div>}

        {MORE.length > 0 && (
          <ul className="mt-5 space-y-1">
            {MORE.map(item => (
              <li key={item.to}>
                <NavLink to={item.to} className="flex min-h-12 items-center gap-3 rounded-md px-3 text-[15px] hover:bg-muted">
                  <item.icon className="size-5 text-muted-foreground" aria-hidden="true" />{item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        )}

        <p className="mt-6 mb-2 text-[11px] font-semibold tracking-[0.08em] text-muted-foreground uppercase">Appearance</p>
        <ThemeSwitch value={theme} onChange={onTheme} withLabels />

        <Button variant="outline" size="lg" className="mt-6 w-full" onClick={onLogOut}>
          <LogOut aria-hidden="true" />Log out
        </Button>
        <Button variant="ghost" size="lg" className="mt-1 w-full" onClick={onClose}>Close</Button>
      </div>
    </div>
  )
}

function Avatar({ name, className }: { name?: string; className?: string }) {
  return (
    <span aria-hidden="true" className={cn('grid shrink-0 place-items-center rounded-full bg-brand-gradient font-display text-sm font-semibold text-white', className)}>
      {(name ?? '?').slice(0, 1).toUpperCase()}
    </span>
  )
}

const THEMES: [ThemeChoice, typeof Sun, string][] = [['light', Sun, 'Light'], ['dark', Moon, 'Dark'], ['system', Monitor, 'Match device']]

function ThemeSwitch({ value, onChange, withLabels = false }:
  { value: ThemeChoice; onChange: (choice: ThemeChoice) => void; withLabels?: boolean }) {
  return (
    <div role="radiogroup" aria-label="Appearance" className="grid grid-cols-3 gap-1 rounded-lg bg-muted p-1">
      {THEMES.map(([choice, Icon, label]) => (
        <button key={choice} type="button" role="radio" aria-checked={value === choice} aria-label={label} title={label}
          onClick={() => onChange(choice)}
          className={cn('inline-flex items-center justify-center gap-1.5 rounded-md text-muted-foreground transition-colors hover:text-foreground',
            'focus-visible:outline-2 focus-visible:outline-ring', withLabels ? 'h-10 text-[13px] font-medium' : 'h-8',
            value === choice && 'bg-card text-foreground shadow-sm')}>
          <Icon className="size-4 shrink-0" aria-hidden="true" />
          {withLabels && <span className="truncate">{label}</span>}
        </button>
      ))}
    </div>
  )
}

// A listing's tabs (Details, Pictures, Reels, Chat) are one screen: switching tabs keeps the
// listing loaded instead of fading the whole page in again.
const screenKey = (pathname: string) => pathname.replace(/^(\/listings\/[^/]+)\/(pictures|reels|chat)\/?$/, '$1')
