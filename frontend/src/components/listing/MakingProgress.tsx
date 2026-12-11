import { useEffect, useState } from 'react'
import { Clock } from 'lucide-react'
import { percentDone, runningLate, stepWords } from '@/lib/makingProgress'
import { cn } from '@/lib/utils'

// A picture or reel being made: an estimated percentage, a bar, and what it's doing in
// words. The page hears from the server every few seconds; between answers the count moves
// on by itself, from the last elapsed time the server gave.

export function MakingProgress({ kind, elapsed, expected, className }: {
  kind: 'image' | 'video'; elapsed: number | null; expected: number; className?: string
}) {
  // Seconds since the last answer, counted here: the interval moves the bar between answers.
  const [extra, setExtra] = useState({ for: elapsed, seconds: 0 })
  useEffect(() => {
    if (elapsed === null) return
    const start = Date.now()
    const timer = window.setInterval(() => setExtra({ for: elapsed, seconds: (Date.now() - start) / 1000 }), 500)
    return () => window.clearInterval(timer)
  }, [elapsed])

  if (elapsed === null) {
    return (
      <div role="status" className={cn('flex flex-col items-center justify-center gap-2 rounded-2xl bg-muted px-3 text-center text-sm text-muted-foreground', className)}>
        <Clock className="size-5" aria-hidden="true" />Waiting its turn
      </div>
    )
  }
  const seconds = elapsed + (extra.for === elapsed ? extra.seconds : 0)
  const percent = percentDone(seconds, expected)
  return (
    <div className={cn('flex flex-col justify-center gap-3 rounded-2xl bg-muted px-4 text-center', className)}>
      <p className="font-display text-3xl font-semibold tabular-nums" aria-hidden="true">{percent}%</p>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-card" role="progressbar" aria-valuemin={0} aria-valuemax={100}
        aria-valuenow={percent} aria-label={`${kind === 'video' ? 'Reel' : 'Picture'} about ${percent}% made`}>
        <div className="h-full rounded-full bg-primary transition-[width] duration-500 ease-out" style={{ width: `${percent}%` }} />
      </div>
      <p className="making-shimmer text-sm leading-snug">{stepWords(kind, percent)}…</p>
      <p className="text-xs text-muted-foreground">
        {runningLate(seconds, expected)
          ? 'Taking longer than usual. If it doesn’t finish, your credits come back.'
          : kind === 'video' ? 'A reel takes a minute or two' : 'Under a minute'}
      </p>
    </div>
  )
}
