import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { Menu, X } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { brand } from '@/config/brand'
import { useSession } from '@/lib/session'
import { cn } from '@/lib/utils'

const NAV = [
  { to: '/#how-it-works', label: 'How it works' },
  { to: '/#features', label: 'Features' },
  { to: '/#faq', label: 'FAQ' },
  { to: '/about', label: 'About' },
]

export function MarketingLayout() {
  const [open, setOpen] = useState(false)
  const { pathname, hash } = useLocation()
  const signedIn = !!useSession().data?.signed_in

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
            {signedIn ? (
              <Link to="/app" className="rounded-lg bg-brand px-3.5 py-2 text-sm font-medium text-brand-foreground transition-all hover:-translate-y-px hover:shadow-[0_6px_20px_-6px_var(--brand)]">
                Open app
              </Link>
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
            <Link to="/app" className="block rounded-lg bg-brand py-2.5 text-center text-sm font-medium text-brand-foreground">Open app</Link>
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
          <FooterCol title="Company" links={[['/about', 'About'], [`mailto:${brand.contactEmail}`, 'Contact'], ['/login', 'Log in']]} />
        </div>
        <div className="mx-auto flex max-w-6xl flex-col gap-2 border-t border-night-line px-4 py-6 text-xs sm:flex-row sm:justify-between sm:px-6">
          <span>© {new Date().getFullYear()} {brand.name}</span>
          <span>Built for small businesses in {brand.country}.</span>
        </div>
      </footer>
    </div>
  )
}

function FooterCol({ title, links }: { title: string; links: [string, string][] }) {
  return (
    <div>
      <h2 className="mb-3 text-sm font-medium text-night-ink">{title}</h2>
      <ul className="space-y-2 text-sm">
        {links.map(([to, label]) => (
          <li key={to}>
            {to.startsWith('mailto:')
              ? <a href={to} className={linkCls}>{label}</a>
              : <Link to={to} className={linkCls}>{label}</Link>}
          </li>
        ))}
      </ul>
    </div>
  )
}

const linkCls = cn('transition-colors hover:text-night-ink')
