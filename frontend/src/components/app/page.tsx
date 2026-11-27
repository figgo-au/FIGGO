import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, LoaderCircle, RefreshCw, TriangleAlert, type LucideIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

// The building blocks of every screen behind login, taken from the landing page (DESIGN.md
// says when to use each). A screen is: PageHeader, then Panels; while loading, Loading; if
// loading fails, Notice with a retry; if there is nothing yet, EmptyState.

// The top of a screen: an optional back link and eyebrow, the title (Poppins), one line
// saying what the screen is for, and the screen's main action on the right.
export function PageHeader({ title, description, eyebrow, back, actions }: {
  title: ReactNode; description?: ReactNode; eyebrow?: string
  back?: { to: string; label: string }; actions?: ReactNode
}) {
  return (
    <header className="mb-6 sm:mb-8">
      {back && <BackLink to={back.to}>{back.label}</BackLink>}
      <div className={cn('flex flex-wrap items-end justify-between gap-x-6 gap-y-4', back && 'mt-4')}>
        <div className="min-w-0 max-w-2xl">
          {eyebrow && <p className="text-xs font-semibold tracking-[0.2em] text-muted-foreground uppercase">{eyebrow}</p>}
          <h1 className={cn('text-[28px] leading-tight font-bold text-balance sm:text-4xl', eyebrow && 'mt-2')}>{title}</h1>
          {description && <p className="mt-2 leading-relaxed text-muted-foreground sm:mt-3 sm:text-[17px]">{description}</p>}
        </div>
        {actions && <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto [&>a]:flex-1 [&>button]:flex-1 sm:[&>a]:flex-none sm:[&>button]:flex-none">{actions}</div>}
      </div>
    </header>
  )
}

export function BackLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className="inline-flex items-center gap-1.5 rounded-sm text-sm font-medium text-muted-foreground hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
      <ArrowLeft className="size-4" aria-hidden="true" />{children}
    </Link>
  )
}

// A white card on the cream page: the landing page's cards. Give it a title when it is a
// section of the screen (it becomes an h2, and the section is named after it).
export function Panel({ title, description, actions, id, className, children }: {
  title?: ReactNode; description?: ReactNode; actions?: ReactNode; id?: string
  className?: string; children: ReactNode
}) {
  const headingId = id ? `${id}-heading` : undefined
  return (
    <section id={id} aria-labelledby={title ? headingId : undefined}
      className={cn('rounded-3xl border bg-card p-4 shadow-soft sm:p-7', className)}>
      {(title || actions) && (
        <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            {title && <h2 id={headingId} className="text-lg font-semibold">{title}</h2>}
            {description && <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{description}</p>}
          </div>
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  )
}

// The landing page's round-cornered icon square, in leaf (the usual) or fig (attention).
export function IconTile({ icon: Icon, tone = 'leaf', className }: { icon: LucideIcon; tone?: 'leaf' | 'fig'; className?: string }) {
  return (
    <span className={cn('grid size-11 shrink-0 place-items-center rounded-2xl',
      tone === 'leaf' ? 'bg-leaf-soft text-leaf-ink' : 'bg-fig-soft text-fig', className)}>
      <Icon className="size-5" aria-hidden="true" />
    </span>
  )
}

// Nothing here yet: what this screen will hold, and the one action that fills it.
export function EmptyState({ icon, title, children, action }:
  { icon: LucideIcon; title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center rounded-3xl border border-dashed bg-card/60 px-5 py-10 text-center sm:px-6 sm:py-16">
      <IconTile icon={icon} className="size-14 [&_svg]:size-6" />
      <h2 className="mt-5 text-xl font-semibold">{title}</h2>
      <p className="mt-2 max-w-md leading-relaxed text-muted-foreground">{children}</p>
      {action && <div className="mt-6">{action}</div>}
    </div>
  )
}

// Still loading: a sentence saying what (read out by screen readers), and grey shapes
// where the cards will be, so the page doesn't jump when they arrive.
export function Loading({ label, cards = 0, className }: { label: string; cards?: number; className?: string }) {
  return (
    <div role="status" className={className}>
      <p className="flex items-center gap-2 text-muted-foreground">
        <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />{label}
      </p>
      {cards > 0 && (
        <div className="mt-5 grid gap-5 sm:grid-cols-2 md:grid-cols-3" aria-hidden="true">
          {Array.from({ length: cards }, (_, i) => <div key={i} className="h-56 animate-pulse rounded-3xl border bg-card/70" />)}
        </div>
      )}
    </div>
  )
}

// A message in a soft box: a problem (red), or something to know (leaf or fig). With
// onRetry it offers "Try again"; `action` replaces that with something else (a link).
export function Notice({ tone = 'problem', title, children, onRetry, action, icon, className }: {
  tone?: 'problem' | 'info' | 'attention'; title?: string; children: ReactNode
  onRetry?: () => void; action?: ReactNode; icon?: LucideIcon; className?: string
}) {
  const Icon = icon ?? TriangleAlert
  return (
    <div role={tone === 'problem' ? 'alert' : 'status'} className={cn('flex items-start gap-3 rounded-2xl px-4 py-3.5 text-sm leading-relaxed',
      tone === 'problem' && 'bg-error-soft text-destructive',
      tone === 'info' && 'bg-leaf-soft text-foreground',
      tone === 'attention' && 'bg-fig-soft/60 text-foreground', className)}>
      {(tone === 'problem' || icon) && <Icon className={cn('mt-0.5 size-4 shrink-0', tone === 'attention' && 'text-fig', tone === 'info' && 'text-leaf-ink')} aria-hidden="true" />}
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        <div>{children}</div>
        {(action || onRetry) && (
          <div className="mt-3">
            {action ?? <Button variant="outline" size="sm" onClick={onRetry}><RefreshCw aria-hidden="true" />Try again</Button>}
          </div>
        )}
      </div>
    </div>
  )
}

// A number with its label, the insights way: big Poppins figure, small label above. The
// value is always a string from the screen's own rules: "—" when unknown, never 0.
export function StatTile({ label, value, className }: { label: string; value: string; className?: string }) {
  return (
    <div className={cn('rounded-2xl bg-background px-4 py-3.5', className)}>
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 font-display text-3xl font-semibold tracking-tight">{value}</dd>
    </div>
  )
}
