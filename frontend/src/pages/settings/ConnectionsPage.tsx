import { useCallback, useEffect, useId, useState } from 'react'
import { CircleCheck, Link2, LoaderCircle, Unlink } from 'lucide-react'
import { Notice, PageHeader, Panel } from '@/components/app/page'
import { FacebookMark, InstagramMark } from '@/components/landing/SocialMarks'
import { Button } from '@/components/ui/button'
import { Pill } from '@/components/ui/pill'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import {
  PLATFORMS, PLATFORM_HINT, PLATFORM_NAME, linkButtonText, pageDetail, statusText,
  type Connection, type FacebookPage, type Platform,
} from '@/lib/connections'

// Settings > Connections (FIGG-4; Facebook Pages since M4): link the business's Instagram
// and Facebook Page, see whether each is linked, and disconnect them. Signing in happens on
// the platform's own page. Afterwards Zernio sends the browser to our server, which records
// the result and sends it back here, so this page only ever reads the result from the
// server. Each platform is its own card: one failing never hides the other.
// Facebook: after signing in, the owner chooses the Page here, on FIGGO's own list
// (PagePicker), so they never see Zernio's screen.

type Load =
  | { kind: 'loading' }
  | { kind: 'failed'; message: string }
  | { kind: 'ready'; connection: Connection }

function describe(error: unknown): string {
  if (error instanceof TypeError) return 'Could not reach the server. Is the backend running?'
  return error instanceof Error ? error.message : 'Something went wrong.'
}

const MARK = { instagram: InstagramMark, facebook: FacebookMark } as const

export function ConnectionsPage() {
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader eyebrow="Settings" title="Connections"
        description={`The accounts ${brand.name} posts to. You sign in on Instagram’s and Facebook’s own pages: we never see your password.`} />
      <div className="space-y-5">
        {PLATFORMS.map(platform => <PlatformCard key={platform} platform={platform} />)}
      </div>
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
  const Mark = MARK[platform]
  const linked = load.kind === 'ready' && load.connection.status === 'connected'
  return (
    <Panel>
      {/* One group per platform, named after it, so a screen reader hears "Instagram" first. */}
      <div role="group" aria-labelledby={headingId} className="flex items-start gap-4">
        <Mark className="size-11 shrink-0" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id={headingId} className="text-lg font-semibold">{name}</h2>
            {linked && <Pill tone="good"><CircleCheck aria-hidden="true" />Linked</Pill>}
          </div>

          {load.kind === 'loading' && <p className="mt-1 text-sm text-muted-foreground">Checking…</p>}
          {load.kind === 'failed' && <Notice className="mt-3" onRetry={() => refresh()}>{load.message}</Notice>}

          {load.kind === 'ready' && (() => {
            const c = load.connection
            const connected = c.status === 'connected'
            const error = actionError ?? c.error
            if (c.status === 'choose_page') {
              return (
                <>
                  <p role="status" className="mt-1 text-sm text-muted-foreground">{statusText(c, platform)}</p>
                  <PagePicker
                    onResult={connection => setLoad({ kind: 'ready', connection })}
                    onGone={refresh}
                    onStartAgain={() => void link()}
                    startingAgain={busy}
                  />
                </>
              )
            }
            return (
              <>
                <p role="status" className="mt-1 text-sm text-muted-foreground">{statusText(c, platform)}</p>
                {error && <Notice className="mt-4">{error}</Notice>}
                <div className="mt-5">
                  {connected ? (
                    <Button variant="outline" disabled={busy} onClick={() => void disconnect(c.handle)}>
                      {busy ? spinner : <Unlink aria-hidden />}Disconnect
                    </Button>
                  ) : (
                    <Button disabled={busy} onClick={() => void link()}>
                      {busy ? spinner : <Link2 aria-hidden />}{linkButtonText(c.status, platform)}
                    </Button>
                  )}
                </div>
                {!connected && <p className="mt-4 text-sm text-muted-foreground">{PLATFORM_HINT[platform]}</p>}
              </>
            )
          })()}
        </div>
      </div>
    </Panel>
  )
}

// Facebook's "which Page?" step, on FIGGO's own page. The list comes from our server, which
// holds Facebook's temporary permission; this page only ever sees each Page's id, name,
// @name and category. 409 from the server means no choice is waiting any more (it ran out,
// or was used): the card then reads the status again, which says why.
function PagePicker({ onResult, onGone, onStartAgain, startingAgain }: {
  onResult: (connection: Connection) => void
  onGone: () => void
  onStartAgain: () => void
  startingAgain: boolean
}) {
  const legendId = useId()
  const [pages, setPages] = useState<FacebookPage[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [chosen, setChosen] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadPages = useCallback((signal?: AbortSignal) => {
    api<{ pages: FacebookPage[] }>('/api/connections/facebook/pages', { signal })
      .then(({ pages }) => {
        setPages(pages)
        if (pages.length === 1) setChosen(pages[0].id)     // one Page: nothing to choose
      })
      .catch((err: unknown) => {
        if (signal?.aborted) return
        if (err instanceof ApiError && err.status === 409) onGone()
        else setLoadError(describe(err))
      })
  }, [onGone])

  useEffect(() => {
    const controller = new AbortController()
    loadPages(controller.signal)
    return () => controller.abort()
  }, [loadPages])

  async function linkPage() {
    setBusy(true)
    setError(null)
    try {
      onResult(await api<Connection>('/api/connections/facebook/page', { method: 'POST', json: { page_id: chosen } }))
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) onGone()
      else setError(describe(err))
      setBusy(false)
    }
  }

  const spinner = <LoaderCircle aria-hidden className="animate-spin" />
  if (loadError) {
    return <Notice className="mt-4" onRetry={() => { setLoadError(null); loadPages() }}>{loadError}</Notice>
  }
  if (pages === null) {
    return <p className="mt-4 flex items-center gap-2 text-sm text-muted-foreground">{spinner}Getting your Pages…</p>
  }
  return (
    <div className="mt-4">
      <fieldset aria-labelledby={legendId} disabled={busy || startingAgain}>
        <legend id={legendId} className="text-sm font-medium">Which Page should {brand.name} post to?</legend>
        <div className="mt-2 space-y-2">
          {pages.map(page => (
            <label key={page.id}
              className="flex cursor-pointer items-start gap-3 rounded-2xl border p-3.5 has-checked:border-primary has-checked:bg-leaf-soft">
              <input type="radio" name="facebook-page" value={page.id} checked={chosen === page.id}
                onChange={() => setChosen(page.id)} className="mt-1 accent-primary" />
              <span className="min-w-0">
                <span className="block font-medium wrap-break-word">{page.name}</span>
                {pageDetail(page) && <span className="block text-xs wrap-break-word text-muted-foreground">{pageDetail(page)}</span>}
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      {error && <Notice className="mt-4">{error}</Notice>}
      <div className="mt-5 flex flex-wrap gap-2">
        <Button disabled={!chosen || busy || startingAgain} onClick={() => void linkPage()}>
          {busy ? spinner : <Link2 aria-hidden />}Link this Page
        </Button>
        <Button variant="outline" disabled={busy || startingAgain} onClick={onStartAgain}>
          {startingAgain && spinner}Use a different Facebook account
        </Button>
      </div>
    </div>
  )
}
