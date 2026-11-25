import { useCallback, useEffect, useId, useState } from 'react'
import { CircleCheck, Link2, LoaderCircle, Unlink } from 'lucide-react'
import { AppLayout } from '@/components/AppLayout'
import { Button } from '@/components/ui/button'
import { brand } from '@/config/brand'
import { api } from '@/lib/api'
import {
  PLATFORMS, PLATFORM_HINT, PLATFORM_NAME, linkButtonText, statusText, type Connection, type Platform,
} from '@/lib/connections'

// Settings > Connections (FIGG-4; Facebook Pages since M4): link the business's Instagram
// and Facebook Page, see whether each is linked, and disconnect them. Signing in happens on
// the platform's own page. Afterwards Zernio sends the browser to our server, which records
// the result and sends it back here, so this page only ever reads the result from the
// server. Each platform is its own card: one failing never hides the other.

type Load =
  | { kind: 'loading' }
  | { kind: 'failed'; message: string }
  | { kind: 'ready'; connection: Connection }

function describe(error: unknown): string {
  if (error instanceof TypeError) return 'Could not reach the server. Is the backend running?'
  return error instanceof Error ? error.message : 'Something went wrong.'
}

export function ConnectionsPage() {
  return <AppLayout>{() => <Connections />}</AppLayout>
}

function Connections() {
  return (
    <div className="mx-auto max-w-md">
      <h1 className="text-2xl font-semibold tracking-[-0.02em]">Connections</h1>
      <p className="mt-2 text-sm text-muted-foreground">
        The accounts {brand.name} posts to. You sign in on Instagram’s and Facebook’s own pages:
        we never see your password.
      </p>
      {PLATFORMS.map(platform => <PlatformCard key={platform} platform={platform} />)}
    </div>
  )
}

function PlatformCard({ platform }: { platform: Platform }) {
  const name = PLATFORM_NAME[platform]
  const headingId = useId()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [busy, setBusy] = useState(false)
  // A failed button press. A failed sign-in comes from the server instead.
  const [actionError, setActionError] = useState<string | null>(null)

  const refresh = useCallback((signal?: AbortSignal) => {
    api<Connection>(`/api/connections/${platform}`, { signal })
      .then(connection => setLoad({ kind: 'ready', connection }))
      .catch((error: unknown) => {
        if (signal?.aborted) return          // the page went away; nobody to tell
        setLoad({ kind: 'failed', message: describe(error) })
      })
  }, [platform])

  useEffect(() => {
    const controller = new AbortController()
    refresh(controller.signal)
    return () => controller.abort()
  }, [refresh])

  async function link() {
    setBusy(true)
    setActionError(null)
    try {
      const { sign_in_url } = await api<{ sign_in_url: string }>(
        `/api/connections/${platform}/start`, { method: 'POST' })
      window.location.assign(sign_in_url)    // off to the platform; the busy state stays until then
    } catch (error) {
      setActionError(describe(error))
      setBusy(false)
      refresh()                              // the server recorded the failure too
    }
  }

  async function disconnect(handle: string | null) {
    const which = handle ? (platform === 'instagram' ? `@${handle}` : handle) : `this ${name} account`
    if (!window.confirm(`Disconnect ${which}? ${brand.name} will stop posting to it.`)) return
    setBusy(true)
    setActionError(null)
    try {
      const connection = await api<Connection>(`/api/connections/${platform}/disconnect`, { method: 'POST' })
      setLoad({ kind: 'ready', connection })
    } catch (error) {
      setActionError(describe(error))
    } finally {
      setBusy(false)
    }
  }

  const spinner = <LoaderCircle aria-hidden className="animate-spin" />
  return (
    <section aria-labelledby={headingId} className="mt-6 rounded-xl border bg-card p-5 shadow-sm">
      <h2 id={headingId} className="font-medium">{name}</h2>

      {load.kind === 'loading' && <p className="mt-1 text-sm text-muted-foreground">Checking…</p>}
      {load.kind === 'failed' && <p role="alert" className="mt-1 text-sm text-destructive">{load.message}</p>}

      {load.kind === 'ready' && (() => {
        const c = load.connection
        const connected = c.status === 'connected'
        const error = actionError ?? c.error
        return (
          <>
            <p role="status" className="mt-1 flex items-center gap-1.5 text-sm text-muted-foreground">
              {connected && <CircleCheck aria-hidden className="size-4 text-ok" />}
              {statusText(c, platform)}
            </p>
            {error && (
              <p role="alert" className="mt-3 rounded-md bg-error-soft px-3 py-2.5 text-sm text-destructive">{error}</p>
            )}
            <div className="mt-4">
              {connected ? (
                <Button variant="outline" className="h-10 px-4" disabled={busy} onClick={() => void disconnect(c.handle)}>
                  {busy ? spinner : <Unlink aria-hidden />}Disconnect
                </Button>
              ) : (
                <Button className="h-10 px-4" disabled={busy} onClick={() => void link()}>
                  {busy ? spinner : <Link2 aria-hidden />}{linkButtonText(c.status, platform)}
                </Button>
              )}
            </div>
            {!connected && <p className="mt-3 text-xs text-muted-foreground">{PLATFORM_HINT[platform]}</p>}
          </>
        )
      })()}
    </section>
  )
}
