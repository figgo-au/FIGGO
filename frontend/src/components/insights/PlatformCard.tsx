import { useId, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CalendarDays, Clock, Info, Sparkles, TriangleAlert } from 'lucide-react'
import { GroupSwitch } from '@/components/insights/GroupSwitch'
import { LinkAccount } from '@/components/insights/InsightsFrame'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { PostPreview } from '@/components/insights/PostPreview'
import { buttonVariants } from '@/components/ui/button-variants'
import {
  PLATFORM_LABEL, accountHeading, accountRows, cardStatus, delayedNote, freshnessLine,
  groupLine, hasPosts, showsAccount, showsGroups, stageRows,
  type GroupName, type PlatformCard as Card, type Stage,
} from '@/lib/insights'
import { whatsWorking } from '@/lib/highlights'
import { withPeriod, type Period } from '@/lib/period'
import { cn } from '@/lib/utils'

// One platform's card. Every rule (what to show, the words, "—" for unknown) comes from
// lib/insights.ts; this file only lays it out. `search` is the page's address query, so the
// link to the platform's posts keeps the period (FIGG-29).
export function PlatformCard({ card, period, search, onChoosePeriod }:
  { card: Card; period: Period; search: string; onChoosePeriod?: () => void }) {
  const [group, setGroup] = useState<GroupName>('all')
  const headingId = useId()
  const name = PLATFORM_LABEL[card.platform]
  const status = cardStatus(card)
  const freshness = freshnessLine(card)
  const notes = [delayedNote(card), ...card.notes].filter((n): n is string => !!n)
  const stages = stageRows(card.platform, card.groups[group])
  const working = whatsWorking(card)

  return (
    <section aria-labelledby={headingId} className="flex min-w-0 flex-col rounded-lg border bg-card">
      <header className="flex items-start gap-3 border-b px-4 py-3.5 sm:px-5">
        <PlatformIcon platform={card.platform} className="size-8" />
        <div className="min-w-0 flex-1">
          <h2 id={headingId} className="text-[15px] leading-tight font-semibold">{name}</h2>
          {freshness && (
            <p className={cn('mt-0.5 flex items-start gap-1.5 text-xs',
              card.stale_since ? 'text-fig' : 'text-muted-foreground')}>
              {card.stale_since
                ? <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden="true" />
                : <Clock className="mt-px size-3.5 shrink-0" aria-hidden="true" />}
              {freshness}
            </p>
          )}
        </div>
      </header>

      <div className="flex flex-1 flex-col gap-5 p-4 sm:p-5">
        {status && (
          <div className="rounded-md bg-muted px-4 py-3">
            <p className="text-sm leading-relaxed">{status}</p>
            {card.state === 'no_posts' && onChoosePeriod && <ChoosePeriod onClick={onChoosePeriod} />}
            {card.state === 'not_connected' && <LinkAccount />}
          </div>
        )}

        {showsGroups(card) && (
          <div>
            <GroupSwitch value={group} onChange={setGroup} label={`Which ${name} posts`} />
            <p className="mt-3 text-sm text-muted-foreground" aria-live="polite">{groupLine(card.groups[group])}</p>
            <Stages stages={stages} />
          </div>
        )}

        {showsAccount(card) && (
          <div className="rounded-md bg-muted/70 p-4">
            <h3 className="text-xs font-medium text-muted-foreground">{accountHeading(card.account, period)}</h3>
            <dl className="mt-2 grid grid-cols-2 gap-x-6 gap-y-3">
              {accountRows(card.platform, card.account).map(row => (
                <div key={row.key}>
                  <dt className="text-xs text-muted-foreground">{row.label}</dt>
                  <dd className="font-display text-lg font-semibold tabular-nums">{row.value}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}

        {working.length > 0 && (
          <div className="rounded-md border border-leaf/40 bg-leaf-soft/50 p-4">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold">
              <Sparkles className="size-4 text-leaf-ink" aria-hidden="true" />What's working
            </h3>
            <ul className="mt-2 space-y-2.5 text-sm leading-relaxed">
              {working.map(line => (
                <li key={line.key}>
                  {line.lead && <strong className="font-semibold">{line.lead} </strong>}{line.text}
                  {line.post && <PostPreview post={line.post} platform={card.platform} />}
                </li>
              ))}
            </ul>
          </div>
        )}

        {notes.length > 0 && (
          <ul className="space-y-1.5 text-sm text-muted-foreground">
            {notes.map(note => (
              <li key={note} className="flex items-start gap-1.5">
                <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />{note}
              </li>
            ))}
          </ul>
        )}

        {hasPosts(card) && (
          <Link to={withPeriod(`/insights/${card.platform}`, search)}
            className={buttonVariants({ variant: 'outline', size: 'sm', className: 'mt-auto self-start' })}>
            See {name} posts <ArrowRight aria-hidden="true" />
          </Link>
        )}
      </div>
    </section>
  )
}

// On a card with no posts in the period (the ticket's scenario 5): try another period.
export function ChoosePeriod({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick}
      className="mt-2 inline-flex items-center gap-1.5 rounded-sm text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
      <CalendarDays className="size-4" aria-hidden="true" /> Choose another period
    </button>
  )
}

// Seen, Engaged, Interested side by side, each with its own numbers (Facebook's likes are
// "Reactions"). Three across from 18rem of card (a phone has that); one column below it.
function Stages({ stages }: { stages: Stage[] }) {
  return (
    <div className="@container mt-3">
      <div className="grid gap-px overflow-hidden rounded-md border bg-border @[18rem]:grid-cols-3">
        {stages.map(stage => (
          <div key={stage.key} className="min-w-0 bg-card px-3 py-3 @[30rem]:px-4">
            <h3 className="text-xs font-semibold text-foreground">{stage.label}</h3>
            <dl className="mt-1.5 space-y-1.5">
              {stage.rows.map(row => (
                <div key={row.key}>
                  <dt className="text-xs text-muted-foreground">{row.label}</dt>
                  <dd className="font-display text-xl font-semibold tracking-tight tabular-nums">{row.value}</dd>
                </div>
              ))}
            </dl>
          </div>
        ))}
      </div>
    </div>
  )
}
