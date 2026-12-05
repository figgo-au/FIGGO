import { resetsOn, type Allowance, type Credits } from '@/lib/credits'
import { cn } from '@/lib/utils'

// The month's credits: pictures and reel seconds left, as two small bars.

export function CreditsMeter({ credits, className }: { credits: Credits; className?: string }) {
  return (
    <div className={cn('rounded-2xl bg-background px-4 py-3', className)}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Meter label="Pictures" allowance={credits.pictures} unit="" />
        <Meter label="Reel" allowance={credits.reel_seconds} unit=" seconds" />
      </div>
      <p className="mt-2 text-xs text-muted-foreground">Your monthly credits. They start again on {resetsOn(credits)}.</p>
    </div>
  )
}

function Meter({ label, allowance: a, unit }: { label: string; allowance: Allowance; unit: string }) {
  const left = a.limit ? Math.round((a.left / a.limit) * 100) : 0
  return (
    <div>
      <p className="flex items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">{label}</span>
        <span className="text-muted-foreground"><span className="font-medium text-foreground">{a.left}</span> of {a.limit}{unit} left</span>
      </p>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-muted" role="meter" aria-label={`${label} credits left`}
        aria-valuemin={0} aria-valuemax={a.limit} aria-valuenow={a.left}>
        <div className={cn('h-full rounded-full', left > 20 ? 'bg-primary' : 'bg-fig')} style={{ width: `${left}%` }} />
      </div>
    </div>
  )
}
