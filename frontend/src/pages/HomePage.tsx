import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { buttonVariants } from '@/components/ui/button-variants'
import { brand } from '@/config/brand'
import { fetchHealth } from '@/lib/health'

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
        <h1 className="text-3xl font-semibold tracking-tight text-foreground">{brand.name}</h1>
        <p className="mt-1 text-lg text-brand">{brand.tagline}</p>
        <p className="mt-4 text-muted-foreground">{brand.description}</p>

        <Link to="/signup" className={buttonVariants({ className: 'mt-6 h-10 px-4' })}>
          Create an account
        </Link>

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
