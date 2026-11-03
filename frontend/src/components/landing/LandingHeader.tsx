import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { LogOut, Menu, X } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { brand } from '@/config/brand'
import { NAV } from '@/content/landing'
import { api } from '@/lib/api'

// Who is logged in, from GET /api/auth/me (401 when nobody is). Login (FIG-6) brings people
// back to this page, so it says who they are, as the old home page did.
type Me = { email: string; name: string }

const pill = 'inline-flex items-center justify-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring'
export const solidPill = `${pill} bg-primary text-primary-foreground hover:bg-primary/90`
export const outlinePill = `${pill} border border-primary/25 bg-card/70 text-primary hover:bg-card`

export function LandingHeader() {
  const [open, setOpen] = useState(false)
  const [me, setMe] = useState<Me | null | undefined>(undefined)   // undefined: still asking

  useEffect(() => {
    const controller = new AbortController()
    api<Me>('/api/auth/me', { signal: controller.signal })
      .then(setMe)
      .catch(() => { if (!controller.signal.aborted) setMe(null) })
    return () => controller.abort()
  }, [])

  async function logOut() {
    await api('/api/auth/logout', { method: 'POST' }).catch(() => undefined)
    setMe(null)
  }

  const account = me === undefined ? null : me ? (
    <>
      <span className="text-sm text-muted-foreground">Logged in as <strong className="text-foreground">{me.name || me.email}</strong></span>
      <button type="button" onClick={() => void logOut()} className={outlinePill}>
        <LogOut className="size-4" aria-hidden="true" /> Log out
      </button>
    </>
  ) : (
    <>
      <Link to="/login" className={outlinePill}>Log in</Link>
      <Link to="/signup" className={solidPill}>Get started</Link>
    </>
  )

  return (
    <header className="sticky top-0 z-40 border-b border-border/60 bg-background/80 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <Link to="/" aria-label={`${brand.name} home`} className="rounded-md">
          <Logo size="large" className="font-display text-primary" />
        </Link>

        <nav aria-label="Main" className="hidden items-center gap-7 text-sm font-medium text-muted-foreground md:flex">
          {NAV.map(item => <a key={item.href} href={item.href} className="rounded-sm hover:text-foreground">{item.label}</a>)}
        </nav>

        <div className="hidden items-center gap-3 md:flex">{account}</div>

        <button type="button" className="grid size-10 place-items-center rounded-full text-foreground hover:bg-muted md:hidden"
          aria-label={open ? 'Close menu' : 'Open menu'} aria-expanded={open} aria-controls="landing-menu"
          onClick={() => setOpen(o => !o)}>
          {open ? <X className="size-5" aria-hidden="true" /> : <Menu className="size-5" aria-hidden="true" />}
        </button>
      </div>

      <div id="landing-menu" hidden={!open} className="border-t border-border/60 px-4 pb-5 md:hidden">
        <nav aria-label="Main" className="flex flex-col py-2">
          {NAV.map(item => (
            <a key={item.href} href={item.href} onClick={() => setOpen(false)}
              className="rounded-md px-2 py-3 font-medium text-foreground hover:bg-muted">{item.label}</a>
          ))}
        </nav>
        <div className="flex flex-wrap items-center gap-3">{account}</div>
      </div>
    </header>
  )
}
