import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { MessageCircle, PlugZap, RefreshCw, WifiOff } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { PlatformCard } from '@/components/insights/PlatformCard'
import { brand } from '@/config/brand'
import {
  describeLoadError, fetchDashboard, formatPeriod, type Dashboard, type LoadProblem,
} from '@/lib/insights'

type PageState =
  | { kind: 'loading' }
  | { kind: 'ready'; dashboard: Dashboard }
  | { kind: 'problem'; problem: LoadProblem }

// The insights dashboard (FIGG-25), in Sadaf's theme (index.css, .theme-figgo).
// DEMO: the server shows FIGGO's own accounts, named in a setting, until business set-up
// gives each person their own business's accounts. The badge in the header says so.
export function InsightsPage() {
  const [state, setState] = useState<PageState>({ kind: 'loading' })

  // The page starts in 'loading', so only "Try again" needs to put it back there.
  const load = useCallback((signal?: AbortSignal) => {
    fetchDashboard(signal)
      .then(dashboard => setState({ kind: 'ready', dashboard }))
      .catch((error: unknown) => {
        if (signal?.aborted) return          // the page went away; nobody to tell
        setState({ kind: 'problem', problem: describeLoadError(error) })
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  const retry = () => {
    setState({ kind: 'loading' })
    load()
  }

  return (
    <div className="theme-figgo relative isolate min-h-dvh overflow-hidden bg-background text-foreground">
      <Backdrop />

      <header className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-5 sm:px-6">
        <Link to="/" aria-label={`${brand.name} home`} className="flex items-center gap-3 rounded-md">
          <Logo size="large" className="font-display text-primary" />
          <span className="hidden text-[11px] font-medium tracking-[0.2em] text-muted-foreground uppercase sm:inline">
            {brand.tagline}
          </span>
        </Link>
        <span className="rounded-full border border-fig/25 bg-card/80 px-3 py-1 text-xs font-medium text-fig">
          Demo · FIGGO's own accounts
        </span>
      </header>

      <main className="mx-auto max-w-6xl px-4 pt-6 pb-16 sm:px-6 sm:pt-10">
        <p className="text-xs font-semibold tracking-[0.2em] text-muted-foreground uppercase">Insights</p>
        <h1 className="mt-2 font-display text-4xl leading-[1.1] font-bold tracking-tight sm:text-5xl">
          Your posts, <span className="text-leaf-ink">figured</span> <span className="text-fig">out.</span>
        </h1>
        <p className="mt-4 max-w-2xl text-[17px] leading-relaxed text-muted-foreground">
          {state.kind === 'ready' && <><span className="font-medium text-foreground">Last 30 days, {formatPeriod(state.dashboard.period)}.</span>{' '}</>}
          Each platform is counted on its own. A number the platform hasn't reported shows as —, never 0.
        </p>

        <div className="mt-10" aria-live="polite" aria-busy={state.kind === 'loading'}>
          {state.kind === 'loading' && <Loading />}
          {state.kind === 'problem' && <Problem problem={state.problem} onRetry={retry} />}
          {state.kind === 'ready' && (
            <>
              <div className="grid gap-6 lg:grid-cols-2">
                {state.dashboard.platforms.map(card => <PlatformCard key={card.platform} card={card} />)}
              </div>
              <section aria-labelledby="enquiries-heading"
                className="mt-6 flex items-start gap-4 rounded-3xl bg-leaf-soft p-5 sm:p-7">
                <span className="grid size-10 shrink-0 place-items-center rounded-full bg-card text-leaf-ink">
                  <MessageCircle className="size-5" aria-hidden="true" />
                </span>
                <div>
                  <h2 id="enquiries-heading" className="font-display text-lg font-semibold">Enquiries</h2>
                  <p className="mt-1 text-muted-foreground">{state.dashboard.enquiries.message}</p>
                </div>
              </section>
            </>
          )}
        </div>
      </main>
    </div>
  )
}

function Loading() {
  return (
    <div>
      <p className="text-muted-foreground">Fetching your numbers. The first load can take a few seconds…</p>
      <div className="mt-4 grid gap-6 lg:grid-cols-2" aria-hidden="true">
        {[0, 1].map(i => (
          <div key={i} className="h-80 animate-pulse rounded-3xl border bg-card/70" />
        ))}
      </div>
    </div>
  )
}

function Problem({ problem, onRetry }: { problem: LoadProblem; onRetry: () => void }) {
  const Icon = problem.kind === 'not_set_up' ? PlugZap : WifiOff
  return (
    <div role="alert" className="flex max-w-xl flex-col items-start gap-4 rounded-3xl border bg-card p-6 sm:p-8">
      <span className="grid size-11 place-items-center rounded-full bg-fig-soft text-fig">
        <Icon className="size-5" aria-hidden="true" />
      </span>
      <p className="text-[17px] leading-relaxed">{problem.message}</p>
      <button type="button" onClick={onRetry}
        className="inline-flex items-center gap-2 rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
        <RefreshCw className="size-4" aria-hidden="true" />
        Try again
      </button>
    </div>
  )
}

// Soft leaf and fig shapes in the corners, as on Sadaf's samples. Decoration only.
function Backdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10">
      <div className="absolute -top-40 -right-32 size-[460px] rounded-full bg-leaf-soft blur-3xl" />
      <div className="absolute top-72 -left-40 size-[380px] rounded-full bg-fig-soft/60 blur-3xl" />
    </div>
  )
}
