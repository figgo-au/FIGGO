import { useId, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CalendarDays, Clock, Info, Sparkles, TriangleAlert } from 'lucide-react'
import { GroupSwitch } from '@/components/insights/GroupSwitch'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { PostPreview } from '@/components/insights/PostPreview'
import {
  PLATFORM_LABEL, accountHeading, accountRows, cardStatus, delayedNote, freshnessLine,
  groupLine, hasPosts, showsAccount, showsGroups, stageRows,
  type GroupName, type PlatformCard as Card, type Row,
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
    <section aria-labelledby={headingId}
      className="flex flex-col rounded-3xl border bg-card p-5 shadow-[0_1px_2px_rgb(14_77_60/0.05),0_12px_32px_-16px_rgb(14_77_60/0.25)] sm:p-7">
      <header className="flex items-start gap-3">
        <PlatformIcon platform={card.platform} />
        <div className="min-w-0">
          <h2 id={headingId} className="font-display text-xl font-semibold leading-tight">{name}</h2>
          {freshness && (
            <p className={cn('mt-1 flex items-start gap-1.5 text-sm',
              card.stale_since ? 'text-fig' : 'text-muted-foreground')}>
              {card.stale_since
                ? <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                : <Clock className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}
              {freshness}
            </p>
          )}
        </div>
      </header>

      {status && (
        <div className="mt-6 rounded-2xl bg-muted px-4 py-3.5">
          <p className="text-[15px] leading-relaxed">{status}</p>
          {card.state === 'no_posts' && onChoosePeriod && <ChoosePeriod onClick={onChoosePeriod} />}
        </div>
      )}

      {showsGroups(card) && (
        <div className="mt-6">
          <GroupSwitch value={group} onChange={setGroup} label={`Which ${name} posts`} />
          <p className="mt-4 text-sm text-muted-foreground" aria-live="polite">{groupLine(card.groups[group])}</p>
          {stages.map(stage => (
            <div key={stage.key} className="mt-4">
              <h3 className="text-xs font-semibold tracking-[0.14em] text-muted-foreground uppercase">{stage.label}</h3>
              <Tiles rows={stage.rows} />
            </div>
          ))}
        </div>
      )}

      {showsAccount(card) && (
        <div className="mt-6 rounded-2xl bg-fig-soft/45 p-4 sm:p-5">
          <h3 className="text-xs font-semibold tracking-[0.14em] text-fig uppercase">{accountHeading(card.account, period)}</h3>
          <dl className="mt-3 grid grid-cols-2 gap-x-8 gap-y-3">
            {accountRows(card.platform, card.account).map(row => (
              <div key={row.key}>
                <dt className="text-sm text-muted-foreground">{row.label}</dt>
                <dd className="font-display text-2xl font-semibold">{row.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      {working.length > 0 && (
        <div className="mt-6 rounded-2xl border border-leaf/40 bg-leaf-soft/50 p-4 sm:p-5">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold tracking-[0.14em] text-leaf-ink uppercase">
            <Sparkles className="size-4" aria-hidden="true" />What's working
          </h3>
          <ul className="mt-3 space-y-2.5 text-[15px] leading-relaxed">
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
        <ul className="mt-5 space-y-1.5 text-sm text-muted-foreground">
          {notes.map(note => (
            <li key={note} className="flex items-start gap-1.5">
              <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />{note}
            </li>
          ))}
        </ul>
      )}

      {hasPosts(card) && (
        <Link to={withPeriod(`/insights/${card.platform}`, search)}
          className="mt-6 inline-flex items-center gap-2 self-start rounded-full border border-primary/25 px-4 py-2 text-sm font-medium text-primary hover:bg-primary/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
          See {name} posts <ArrowRight className="size-4" aria-hidden="true" />
        </Link>
      )}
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

function Tiles({ rows }: { rows: Row[] }) {
  return (
    <dl className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-3">
      {rows.map(row => (
        <div key={row.key} className="rounded-2xl bg-background px-4 py-3.5">
          <dt className="text-sm text-muted-foreground">{row.label}</dt>
          <dd className="mt-0.5 font-display text-3xl font-semibold tracking-tight">{row.value}</dd>
        </div>
      ))}
    </dl>
  )
}
