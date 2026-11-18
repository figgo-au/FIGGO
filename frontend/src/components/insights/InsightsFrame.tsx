import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { CalendarDays, CalendarX, PlugZap, RefreshCw, WifiOff } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { brand } from '@/config/brand'
import type { LoadProblem } from '@/lib/insights'

// What every insights page shares: Sadaf's theme (index.css, .theme-figgo), the header and
// the soft shapes behind. DEMO: the server shows FIGGO's own accounts, named in a setting,
// until business set-up gives each person their own business's accounts; the badge says so.
export function InsightsFrame({ children }: { children: ReactNode }) {
  return (
    <div className="theme-figgo relative isolate min-h-dvh overflow-hidden bg-background text-foreground">
      <Backdrop />
      <header className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-5 sm:px-6">
        <Link to="/" aria-label={`${brand.name} home`} className="flex items-center gap-3 rounded-md">
          <Logo size="large" />
          {/* mt-2.5: the logo's fig leaf makes the picture taller than its letters, so
              centring on the picture put this line 5px above the middle of "IGGO" (measured,
              18 Nov). In a centred row, a top margin moves it down by half its size. */}
          <span className="mt-2.5 hidden text-[11px] font-medium tracking-[0.2em] text-muted-foreground uppercase sm:inline">
            {brand.tagline}
          </span>
        </Link>
        <span className="rounded-full border border-fig/25 bg-card/80 px-3 py-1 text-xs font-medium text-fig">
          Demo · FIGGO's own accounts
        </span>
      </header>
      <main className="mx-auto max-w-6xl px-4 pt-6 pb-16 sm:px-6 sm:pt-10">{children}</main>
    </div>
  )
}

export function Loading({ cards = 2 }: { cards?: number }) {
  return (
    <div>
      <p className="text-muted-foreground">Fetching your numbers. The first load can take a few seconds…</p>
      <div className="mt-4 grid gap-6 lg:grid-cols-2" aria-hidden="true">
        {Array.from({ length: cards }, (_, i) => (
          <div key={i} className="h-80 animate-pulse rounded-3xl border bg-card/70" />
        ))}
      </div>
    </div>
  )
}

// Why there are no numbers, and what to do: try again, or, for a period the server can't use
// (dates typed into the address, FIGG-29), go back to the default period.
export function Problem({ problem, onRetry, onResetPeriod }:
  { problem: LoadProblem; onRetry: () => void; onResetPeriod?: () => void }) {
  const Icon = problem.kind === 'not_set_up' ? PlugZap : problem.kind === 'bad_period' ? CalendarX : WifiOff
  const reset = problem.kind === 'bad_period' && onResetPeriod
  return (
    <div role="alert" className="flex max-w-xl flex-col items-start gap-4 rounded-3xl border bg-card p-6 sm:p-8">
      <span className="grid size-11 place-items-center rounded-full bg-fig-soft text-fig">
        <Icon className="size-5" aria-hidden="true" />
      </span>
      <p className="text-[17px] leading-relaxed">{problem.message}</p>
      <button type="button" onClick={reset || onRetry}
        className="inline-flex items-center gap-2 rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
        {reset
          ? <><CalendarDays className="size-4" aria-hidden="true" />Show the last 30 days</>
          : <><RefreshCw className="size-4" aria-hidden="true" />Try again</>}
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
