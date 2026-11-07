import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

// A small rounded label for a status: "Available", "Connected", "Coming soon", "Failed".
// The tone says what kind of status it is, never the colour, so every screen agrees:
//   good      leaf   it's working, it's live, it's done
//   attention fig    not yet, coming soon, waiting on the owner
//   neutral   muted  a plain fact (a draft, a count, "Example")
//   problem   red    it failed or needs fixing
// The words must say the status on their own: colour is never the only signal.
const TONE = {
  good: 'bg-leaf-soft text-leaf-ink',
  attention: 'bg-fig-soft/70 text-fig',
  neutral: 'bg-muted text-muted-foreground',
  problem: 'bg-error-soft text-destructive',
} as const

export type PillTone = keyof typeof TONE

export function Pill({ tone = 'neutral', className, children }:
  { tone?: PillTone; className?: string; children: ReactNode }) {
  return (
    <span className={cn('inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap [&_svg]:size-3.5', TONE[tone], className)}>
      {children}
    </span>
  )
}
