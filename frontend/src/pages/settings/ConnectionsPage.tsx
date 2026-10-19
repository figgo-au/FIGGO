import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CircleCheck, Link2, LoaderCircle, Unlink } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/ui/button'
import { brand } from '@/config/brand'
import { api } from '@/lib/api'
import { linkButtonText, statusText, type Instagram } from '@/lib/connections'

// Settings > Connections (FIGG-4): link the business's Instagram, see whether it is
// linked, and disconnect it. Signing in happens on Instagram's own page. Afterwards Zernio
// sends the browser to our server, which records the result and sends it back here, so
// this page only ever reads the result from the server.

type Load =
  | { kind: 'loading' }
  | { kind: 'failed'; message: string }
  | { kind: 'ready'; instagram: Instagram }

function describe(error: unknown): string {
  if (error instanceof TypeError) return 'Could not reach the server. Is the backend running?'
  return error instanceof Error ? error.message : 'Something went wrong.'
}

export function ConnectionsPage() {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [busy, setBusy] = useState(false)
  // A failed button press. A failed Instagram sign-in comes from the server instead.
  const [actionError, setActionError] = useState<string | null>(null)

  const refresh = useCallback((signal?: AbortSignal) => {
    api<Instagram>('/api/connections/instagram', { signal })
      .then(instagram => setLoad({ kind: 'ready', instagram }))
      .catch((error: unknown) => {
        if (signal?.aborted) return          // the page went away; nobody to tell
        setLoad({ kind: 'failed', message: describe(error) })
      })
  }, [])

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
        '/api/connections/instagram/start', { method: 'POST' })
      window.location.assign(sign_in_url)    // off to Instagram; the busy state stays until then
    } catch (error) {
      setActionError(describe(error))
      setBusy(false)
      refresh()                              // the server recorded the failure too
    }
  }

  async function disconnect(handle: string | null) {
    const which = handle ? `@${handle}` : 'this Instagram account'
    if (!window.confirm(`Disconnect ${which}? ${brand.name} will stop posting to it.`)) return
    setBusy(true)
    setActionError(null)
    try {
      const instagram = await api<Instagram>('/api/connections/instagram/disconnect', { method: 'POST' })
      setLoad({ kind: 'ready', instagram })
    } catch (error) {
      setActionError(describe(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="flex min-h-svh justify-center bg-background px-4 py-12">
      <div className="w-full max-w-md">
        <Link to="/" className="inline-block rounded-md" aria-label={`${brand.name} home`}><Logo /></Link>
        <h1 className="mt-8 text-2xl font-semibold tracking-[-0.02em]">Connections</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          The accounts {brand.name} posts to. You sign in on Instagram’s own page: we never see
          your password.
        </p>

        <section aria-labelledby="instagram" className="mt-6 rounded-xl border bg-card p-5 shadow-sm">
          <h2 id="instagram" className="font-medium">Instagram</h2>

          {load.kind === 'loading' && <p className="mt-1 text-sm text-muted-foreground">Checking…</p>}
          {load.kind === 'failed' && <p role="alert" className="mt-1 text-sm text-destructive">{load.message}</p>}

          {load.kind === 'ready' && (
            <InstagramCard ig={load.instagram} error={actionError ?? load.instagram.error} busy={busy}
              onLink={() => void link()} onDisconnect={() => void disconnect(load.instagram.handle)} />
          )}
        </section>
      </div>
    </main>
  )
}

function InstagramCard({ ig, error, busy, onLink, onDisconnect }: {
  ig: Instagram; error: string | null; busy: boolean; onLink: () => void; onDisconnect: () => void
}) {
  const connected = ig.status === 'connected'
  const spinner = <LoaderCircle aria-hidden className="animate-spin" />
  return (
    <>
      <p role="status" className="mt-1 flex items-center gap-1.5 text-sm text-muted-foreground">
        {connected && <CircleCheck aria-hidden className="size-4 text-ok" />}
        {statusText(ig)}
      </p>
      {error && (
        <p role="alert" className="mt-3 rounded-md bg-error-soft px-3 py-2.5 text-sm text-destructive">{error}</p>
      )}
      <div className="mt-4">
        {connected ? (
          <Button variant="outline" className="h-10 px-4" disabled={busy} onClick={onDisconnect}>
            {busy ? spinner : <Unlink aria-hidden />}Disconnect
          </Button>
        ) : (
          <Button className="h-10 px-4" disabled={busy} onClick={onLink}>
            {busy ? spinner : <Link2 aria-hidden />}{linkButtonText(ig.status)}
          </Button>
        )}
      </div>
      {!connected && (
        <p className="mt-3 text-xs text-muted-foreground">
          Needs an Instagram professional account (Business or Creator). You can switch for free
          in Instagram’s settings.
        </p>
      )}
    </>
  )
}
