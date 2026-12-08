import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Logo } from '@/components/brand/Logo'
import { buttonVariants } from '@/components/ui/button-variants'
import { brand } from '@/config/brand'
import { api } from '@/lib/api'
import { myBusiness, type Business } from '@/lib/businessSetup'
import { fetchHealth } from '@/lib/health'

// Who is logged in, from GET /api/auth/me (401 when nobody is).
type Me = { email: string; name: string }

function Account() {
  const navigate = useNavigate()
  const [me, setMe] = useState<Me | null | undefined>(undefined)   // undefined: still asking
  // null: logged in but not set up yet. undefined: not known (or no database here).
  const [business, setBusiness] = useState<Business | null | undefined>(undefined)

  useEffect(() => {
    const controller = new AbortController()
    api<Me>('/api/auth/me', { signal: controller.signal })
      .then(person => {
        setMe(person)
        return myBusiness(controller.signal).then(setBusiness).catch(() => undefined)
      })
      .catch(() => { if (!controller.signal.aborted) setMe(null) })
    return () => controller.abort()
  }, [])

  async function logOut() {
    await api('/api/auth/logout', { method: 'POST' }).catch(() => undefined)
    navigate('/login', { replace: true })
  }

  if (me === undefined) return null
  if (me === null) {
    return (
      <div className="mt-6 flex flex-wrap gap-3">
        <Link to="/signup" className={buttonVariants({ className: 'h-10 px-4' })}>Create an account</Link>
        <Link to="/login" className={buttonVariants({ variant: 'outline', className: 'h-10 px-4' })}>Log in</Link>
      </div>
    )
  }
  return (
    <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-muted px-4 py-3">
      <p className="text-sm">
        Logged in as <strong>{me.name || me.email}</strong>
        {business && <> · {business.name}</>}
        {business === null && <> · <Link to="/setup" className="font-medium text-brand underline-offset-4 hover:underline">Set up your business</Link></>}
      </p>
      <div className="flex gap-2">
        {business && <Link to="/listings" className={buttonVariants({ className: 'h-9 px-3' })}>Open {brand.name}</Link>}
        <button type="button" onClick={() => void logOut()}
          className={buttonVariants({ variant: 'outline', className: 'h-9 px-3' })}>
          Log out
        </button>
      </div>
    </div>
  )
}

type ServerState =
  | { kind: 'checking' }
  | { kind: 'up' }
  | { kind: 'down'; reason: string }

function describe(error: unknown): string {
  if (error instanceof DOMException && error.name === 'TimeoutError') {
    return 'The server did not answer within 5 seconds.'
  }
  if (error instanceof TypeError) return 'Could not reach the server. Is the backend running?'
  return error instanceof Error ? error.message : 'Something went wrong.'
}

export function HomePage() {
  const [server, setServer] = useState<ServerState>({ kind: 'checking' })

  // The page starts in 'checking', so only "Try again" needs to put it back there.
  const check = useCallback((signal?: AbortSignal) => {
    fetchHealth(signal)
      .then(() => setServer({ kind: 'up' }))
      .catch((error: unknown) => {
        if (signal?.aborted) return          // the page went away; nobody to tell
        setServer({ kind: 'down', reason: describe(error) })
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    check(controller.signal)
    return () => controller.abort()
  }, [check])

  return (
    <main className="flex min-h-svh items-center justify-center bg-background px-4 py-12">
      <div className="w-full max-w-md rounded-xl border bg-card p-8 shadow-sm">
        {/* The FIGGO logo; its alt text ("FIGGO") is the heading's name for screen readers. */}
        <h1><Logo size="large" /></h1>
        <p className="mt-1 text-lg text-brand">{brand.tagline}</p>
        <p className="mt-4 text-muted-foreground">{brand.description}</p>

        <Account />

        <div className="mt-8 border-t pt-6" role="status" aria-live="polite">
          {server.kind === 'checking' && (
            <p className="text-muted-foreground">Checking the server…</p>
          )}
          {server.kind === 'up' && (
            <p className="flex items-start gap-2 text-ok">
              <span aria-hidden="true" className="mt-2 size-2.5 shrink-0 rounded-full bg-ok" />
              Server connected.
            </p>
          )}
          {server.kind === 'down' && (
            <div className="space-y-3">
              <p className="flex items-start gap-2 text-destructive">
                <span aria-hidden="true" className="mt-2 size-2.5 shrink-0 rounded-full bg-destructive" />
                {server.reason}
              </p>
              <button
                type="button"
                onClick={() => {
                  setServer({ kind: 'checking' })
                  check()
                }}
                className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-brand-foreground hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              >
                Try again
              </button>
            </div>
          )}
        </div>
      </div>
    </main>
  )
}
