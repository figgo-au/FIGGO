import { Link } from 'react-router-dom'
import { CalendarDays, CalendarX, Link2, PlugZap, WifiOff } from 'lucide-react'
import { Loading as AppLoading, Notice } from '@/components/app/page'
import { Button } from '@/components/ui/button'
import type { LoadProblem } from '@/lib/insights'

// What every insights page shares, besides the app frame (App.tsx puts them inside it): the
// loading and problem states, and the way to link an account. The numbers are always the
// logged-in business's own linked accounts (M8).

// Under a platform that isn't linked: where to link it.
export function LinkAccount() {
  return (
    <Link to="/settings/connections"
      className="mt-2 inline-flex items-center gap-1.5 rounded-sm text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
      <Link2 className="size-4" aria-hidden="true" />Link it in Connections
    </Link>
  )
}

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
