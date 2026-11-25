import { useEffect, useState, type ReactNode } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { Link2, LogOut, Package } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { buttonVariants } from '@/components/ui/button-variants'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import { myBusiness, type Business } from '@/lib/businessSetup'
import { cn } from '@/lib/utils'

// The frame for every page behind login: the menu in a sidebar, the page beside it. Not
// logged in: sent to log in. No business yet: sent to set it up. The page itself is given
// the business, so it never has to ask again.

const tab = ({ isActive }: { isActive: boolean }) => cn(
  'flex shrink-0 items-center gap-2 rounded-md px-3 py-2 font-medium',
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

  const logOutButton = (
    <button type="button" onClick={() => void logOut()}
      className={buttonVariants({ variant: 'outline', className: 'h-8 px-3' })}>
      <LogOut aria-hidden />Log out
    </button>
  )

  // A sidebar on the left on wider screens; on phones the same menu runs across the top.
  return (
    <div className="min-h-svh bg-background md:flex">
      <aside className="border-b bg-card md:sticky md:top-0 md:flex md:h-svh md:w-60 md:shrink-0 md:flex-col md:border-r md:border-b-0">
        <div className="flex items-center justify-between gap-3 px-4 py-3 md:px-5 md:py-5">
          <Link to="/products" className="rounded-md" aria-label={`${brand.name}: your products`}><Logo /></Link>
          <div className="md:hidden">{logOutButton}</div>
        </div>
        <nav aria-label="Main" className="flex gap-1 overflow-x-auto px-3 pb-3 text-sm md:flex-col md:pb-0">
          <NavLink to="/products" className={tab}><Package aria-hidden className="size-4" />Products</NavLink>
          <NavLink to="/settings/connections" className={tab}><Link2 aria-hidden className="size-4" />Connections</NavLink>
        </nav>
        <div className="hidden space-y-3 border-t p-4 text-sm md:mt-auto md:block">
          {business && <p className="truncate text-muted-foreground" title={business.name}>{business.name}</p>}
          {logOutButton}
        </div>
      </aside>
      <main className="mx-auto w-full max-w-5xl min-w-0 flex-1 px-4 py-8 md:px-8">
        {problem && <p role="alert" className="text-destructive">{problem}</p>}
        {!problem && !business && <p className="text-muted-foreground">Loading…</p>}
        {business && children(business)}
      </main>
    </div>
  )
}
