import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, LogOut, Menu, X } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { buttonVariants } from '@/components/ui/button-variants'
import { brand } from '@/config/brand'
import { APP_HOME } from '@/config/nav'
import { NAV } from '@/content/landing'
import { api } from '@/lib/api'
import type { Me } from '@/lib/getStarted'

// Logged out: "Log in" and "Create an account". Logged in: the way into the app instead
// (Kalam, 7 Nov). Who is logged in comes from the landing page (lib/useMe.ts), which shares
// the answer with its own "Get started" buttons.

const solidPill = buttonVariants()
const outlinePill = buttonVariants({ variant: 'outline' })

export function LandingHeader({ me, onLoggedOut }: { me: Me | null | undefined; onLoggedOut: () => void }) {
  const [open, setOpen] = useState(false)

  async function logOut() {
    await api('/api/auth/logout', { method: 'POST' }).catch(() => undefined)
    onLoggedOut()
  }

  const account = me === undefined ? null : me ? (
    <>
      <button type="button" onClick={() => void logOut()} className={outlinePill} title={`Logged in as ${me.name || me.email}`}>
        <LogOut className="size-4" aria-hidden="true" /> Log out
      </button>
      <Link to={APP_HOME} className={solidPill}>
        Open {brand.name} <ArrowRight className="size-4" aria-hidden="true" />
      </Link>
    </>
  ) : (
    <>
      {/* Next to "Log in", the other way in (Kalam, 9 Dec 2026), as in the footer. Was
          "Get started", which now goes to log-in too when nobody is logged in. */}
      <Link to="/login" className={outlinePill}>Log in</Link>
      <Link to="/signup" className={solidPill}>Create an account</Link>
    </>
  )

  return (
    <header className="sticky top-0 z-40 border-b border-border/60 bg-background/80 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <Link to="/" aria-label={`${brand.name} home`} className="rounded-md">
          <Logo size="large" />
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
