import { useEffect, useState, type ReactNode } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { Logo } from '@/components/brand/Logo'
import { buttonVariants } from '@/components/ui/button-variants'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import { myBusiness, type Business } from '@/lib/businessSetup'
import { cn } from '@/lib/utils'

// The frame for every page behind login: the menu across the top, the page below. Not
// logged in: sent to log in. No business yet: sent to set it up. The page itself is given
// the business, so it never has to ask again.

const tab = ({ isActive }: { isActive: boolean }) => cn(
  'rounded-md px-3 py-1.5 font-medium',
  isActive ? 'bg-muted text-foreground' : 'text-muted-foreground hover:text-foreground')

export function AppLayout({ children }: { children: (business: Business) => ReactNode }) {
  const navigate = useNavigate()
  const [business, setBusiness] = useState<Business | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    myBusiness(controller.signal)
      .then(found => {
        if (found) setBusiness(found)
        else navigate('/setup', { replace: true })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        if (error instanceof ApiError && error.status === 401) navigate('/login', { replace: true })
        else setProblem(error instanceof Error ? error.message : 'Something went wrong.')
      })
    return () => controller.abort()
  }, [navigate])

  async function logOut() {
    await api('/api/auth/logout', { method: 'POST' }).catch(() => undefined)
    navigate('/login', { replace: true })
  }

  return (
    <div className="min-h-svh bg-background">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <Link to="/products" className="rounded-md" aria-label={`${brand.name}: your products`}><Logo /></Link>
          <nav aria-label="Main" className="flex gap-1 text-sm">
            <NavLink to="/products" className={tab}>Products</NavLink>
            <NavLink to="/settings/connections" className={tab}>Connections</NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            {business && <span className="hidden text-muted-foreground sm:inline">{business.name}</span>}
            <button type="button" onClick={() => void logOut()}
              className={buttonVariants({ variant: 'outline', className: 'h-8 px-3' })}>
              Log out
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8">
        {problem && <p role="alert" className="text-destructive">{problem}</p>}
        {!problem && !business && <p className="text-muted-foreground">Loading…</p>}
        {business && children(business)}
      </main>
    </div>
  )
}
