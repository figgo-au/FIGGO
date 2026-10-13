import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { LogOut, Menu, X } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { APP_LINKS, Avatar, ProfileMenu, useProfile } from '@/components/ProfileMenu'
import { brand } from '@/config/brand'
import { useSignOut } from '@/lib/session'
import { cn } from '@/lib/utils'

const NAV = [
  { to: '/#how-it-works', label: 'How it works' },
  { to: '/#features', label: 'Features' },
  { to: '/#faq', label: 'FAQ' },
  { to: '/loss-calculator', label: 'Loss calculator' },
  { to: '/about', label: 'About' },
]

export function MarketingLayout() {
  const [open, setOpen] = useState(false)
  const { pathname, hash } = useLocation()
  const { signedIn, needsOnboarding, name, email } = useProfile()
  const signOut = useSignOut()

  // Close the phone menu on navigation, and honour #anchors across page changes.
  useEffect(() => {
    setOpen(false)
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth' })
    else window.scrollTo(0, 0)
  }, [pathname, hash])

  return (
    <div className="min-h-dvh bg-background">
      <header className="sticky top-0 z-40 border-b border-night-line bg-night/85 text-night-ink backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-8 px-4 sm:px-6">
          <Link to="/" aria-label={`${brand.name} home`}><Logo onDark /></Link>
          <nav className="hidden items-center gap-6 text-sm text-night-muted md:flex" aria-label="Main">
            {NAV.map(n => (
              <NavLink key={n.to} to={n.to} className="transition-colors hover:text-night-ink">{n.label}</NavLink>
            ))}
          </nav>
          <div className="ml-auto hidden items-center gap-2 md:flex">
            {signedIn ? <ProfileMenu /> : needsOnboarding ? (
              <Link to="/onboarding" className="rounded-lg bg-brand px-3.5 py-2 text-sm font-medium text-brand-foreground transition-all hover:-translate-y-px hover:shadow-[0_6px_20px_-6px_var(--brand)]">Finish setting up</Link>
            ) : <>
            <Link to="/login" className="rounded-md px-3 py-2 text-sm text-night-muted transition-colors hover:text-night-ink">
              Log in
            </Link>
            <Link to="/signup" className="rounded-lg bg-brand px-3.5 py-2 text-sm font-medium text-brand-foreground transition-all hover:-translate-y-px hover:shadow-[0_6px_20px_-6px_var(--brand)]">
              Get started
            </Link>
            </>}
          </div>
          <button
            className="ml-auto inline-flex size-10 items-center justify-center rounded-md text-night-ink md:hidden"
            aria-label={open ? 'Close menu' : 'Open menu'} aria-expanded={open} aria-controls="mobile-nav"
            onClick={() => setOpen(o => !o)}
          >
            {open ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
        </div>
        <div id="mobile-nav" hidden={!open} className="border-t border-night-line px-4 pb-5 animate-in fade-in slide-in-from-top-2 duration-200 md:hidden">
          <nav className="flex flex-col py-2 text-night-muted" aria-label="Main">
            {NAV.map(n => <Link key={n.to} to={n.to} className="py-3 text-base">{n.label}</Link>)}
          </nav>
          {signedIn ? (
            <div className="rounded-xl border border-night-line bg-white/5 p-2">
              <div className="flex items-center gap-3 px-2 py-2">
                <Avatar name={name} />
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium">{name ?? 'Your business'}</span>
                  {email && <span className="block truncate text-xs text-night-muted">{email}</span>}
                </span>
              </div>
              <div className="mt-1 border-t border-night-line pt-1">
                {APP_LINKS.map(l => (
                  <Link key={l.to} to={l.to} className="flex items-center gap-3 rounded-lg px-2 py-2.5 text-sm text-night-muted hover:bg-white/5 hover:text-night-ink">
                    <l.icon className="size-4" aria-hidden />{l.label}
                  </Link>
                ))}
                <button onClick={() => void signOut()} className="flex w-full items-center gap-3 rounded-lg px-2 py-2.5 text-left text-sm text-night-muted hover:bg-white/5 hover:text-night-ink">
                  <LogOut className="size-4" aria-hidden />Log out
                </button>
              </div>
            </div>
          ) : needsOnboarding ? (
            <Link to="/onboarding" className="block rounded-lg bg-brand py-2.5 text-center text-sm font-medium text-brand-foreground">Finish setting up</Link>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <Link to="/login" className="rounded-md border border-night-line py-2.5 text-center text-sm">Log in</Link>
              <Link to="/signup" className="rounded-lg bg-brand py-2.5 text-center text-sm font-medium text-brand-foreground">Get started</Link>
            </div>
          )}
        </div>
      </header>

      <main><Outlet /></main>

      <footer className="border-t border-night-line bg-night text-night-muted">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 md:grid-cols-[2fr_1fr_1fr]">
          <div className="space-y-3">
            <Logo onDark className="text-night-ink" />
            <p className="max-w-xs text-sm leading-relaxed">{brand.description}</p>
          </div>
          <FooterCol title="Product" links={[['/#how-it-works', 'How it works'], ['/#features', 'Features'], ['/#faq', 'FAQ']]} />
          <FooterCol title="Company" links={[['/about', 'About'], [`mailto:${brand.contactEmail}`, 'Contact'], signedIn ? ['/app', 'Dashboard'] : ['/login', 'Log in']]} />
        </div>
        <div className="mx-auto flex max-w-6xl flex-col gap-2 border-t border-night-line px-4 py-6 text-xs sm:flex-row sm:justify-between sm:px-6">
          <span>© {new Date().getFullYear()} {brand.name}</span>
          <span>Built for businesses in {brand.country}.</span>
        </div>
      </footer>
    </div>
  )
}

function FooterCol({ title, links }: { title: string; links: [string, string][] }) {
  return (
    <div>
      <h2 className="mb-3 text-sm font-medium text-night-ink">{title}</h2>
      <ul className="space-y-0.5 text-sm">
        {links.map(([to, label]) => (
          <li key={to}>
            {to.startsWith('mailto:')
              ? <a href={to} className={`${linkCls} inline-block py-1.5`}>{label}</a>
              : <Link to={to} className={`${linkCls} inline-block py-1.5`}>{label}</Link>}
          </li>
        ))}
      </ul>
    </div>
  )
}

const linkCls = cn('transition-colors hover:text-night-ink')
