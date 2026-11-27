import { CalendarDays, CalendarX, PlugZap, WifiOff } from 'lucide-react'
import { Loading as AppLoading, Notice } from '@/components/app/page'
import { Button } from '@/components/ui/button'
import { Pill } from '@/components/ui/pill'
import type { LoadProblem } from '@/lib/insights'

// What every insights page shares, besides the app frame (App.tsx puts them inside it): the
// demo badge, and the loading and problem states. DEMO: the server shows FIGGO's own
// accounts, named in a setting, until each business's own accounts are read (M8); the badge
// says so.

export const DemoBadge = () => <Pill tone="attention">Demo · FIGGO's own accounts</Pill>

export function Loading({ cards = 2 }: { cards?: number }) {
  return (
    <div>
      <AppLoading label="Fetching your numbers. The first load can take a few seconds…" />
      <div className="mt-5 grid gap-6 xl:grid-cols-2" aria-hidden="true">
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
  const icon = { not_set_up: PlugZap, bad_period: CalendarX, down: WifiOff }[problem.kind]
  const reset = problem.kind === 'bad_period' && onResetPeriod
  return (
    <Notice icon={icon} className="max-w-xl text-[15px]" onRetry={reset ? undefined : onRetry}
      action={reset
        ? <Button variant="outline" size="sm" onClick={reset}><CalendarDays aria-hidden="true" />Show the last 30 days</Button>
        : undefined}>
      {problem.message}
    </Notice>
  )
}
