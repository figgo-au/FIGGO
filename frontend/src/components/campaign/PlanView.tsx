import { useState } from 'react'
import { CalendarRange, ChevronDown, Clapperboard, Image as ImageIcon, Palette, Sparkles, Tag } from 'lucide-react'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { Pill } from '@/components/ui/pill'
import {
  PLATFORM_NAMES, dayLabel, postsByDay, summaryLine, timeLabel, type Plan, type PlanPost, type Summary,
} from '@/lib/campaigns'
import { cn } from '@/lib/utils'

// The campaign plan FIGGO saved, day by day: each post's time, format, places, listings,
// headline, caption and hashtags, and (folded away) the prompt for its picture or the beats
// of its reel. Shown in the chat where FIGGO saved it. Nothing here is made or posted.

export function PlanView({ plan, summary, listingNames }: {
  plan: Plan; summary: Summary; listingNames: Record<string, string>
}) {
  return (
    <section aria-label={`Campaign plan: ${plan.title}`} className="overflow-hidden rounded-lg border bg-card">
      <header className="space-y-3 border-b bg-leaf-soft/50 px-4 py-4 sm:px-5">
        <div className="flex flex-wrap items-center gap-2">
          <Pill tone="good"><Sparkles aria-hidden="true" />Plan</Pill>
          {plan.occasion && <Pill>{plan.occasion}</Pill>}
          <span className="text-xs text-muted-foreground">Nothing is made or posted yet</span>
        </div>
        <div>
          <h2 className="text-lg font-semibold">{plan.title}</h2>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
            <span className="inline-flex items-center gap-1.5"><CalendarRange className="size-4" aria-hidden="true" />
              {dayLabel(summary.start_date)}{summary.days > 1 && ` to ${dayLabel(summary.end_date)}`}</span>
            <span>{summaryLine(summary)}</span>
            <span className="inline-flex items-center gap-1">{summary.platforms.map(p => (
              <PlatformIcon key={p} platform={p} className="size-4" />))}
              <span className="sr-only">{summary.platforms.map(p => PLATFORM_NAMES[p]).join(' and ')}</span></span>
          </p>
        </div>
        <p className="text-sm leading-relaxed">{plan.why}</p>
        <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
          <p className="flex min-w-0 items-start gap-2"><Palette className="mt-0.5 size-4 shrink-0 text-leaf-ink" aria-hidden="true" />
            <span><span className="font-medium">Look: </span>{plan.look.style}</span></p>
          {plan.offer && (
            <p className="flex items-start gap-2"><Tag className="mt-0.5 size-4 shrink-0 text-fig" aria-hidden="true" />
              <span><span className="font-medium">Offer: </span>{plan.offer.text}{plan.offer.ends && `, until ${dayLabel(plan.offer.ends)}`}</span></p>
          )}
        </div>
      </header>

      <ol className="divide-y">
        {postsByDay(plan).map(day => (
          <li key={day.day} className="grid gap-3 px-4 py-4 sm:grid-cols-[5.5rem_minmax(0,1fr)] sm:px-5">
            <div className="flex items-baseline gap-2 sm:block">
              <p className="text-xs font-semibold tracking-[0.08em] text-muted-foreground uppercase">Day {day.day}</p>
              <p className="text-sm font-medium">{dayLabel(day.date)}</p>
            </div>
            <ul className="space-y-3">
              {day.posts.map(post => (
                <li key={post.id}><PostCard post={post} number={plan.posts.indexOf(post) + 1} listingNames={listingNames} /></li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </section>
  )
}

function PostCard({ post, number, listingNames }: { post: PlanPost; number: number; listingNames: Record<string, string> }) {
  const [more, setMore] = useState(false)
  const reel = post.format === 'reel' && post.reel
  const listings = post.listing_ids.map(id => listingNames[id]).filter(Boolean)
  return (
    <article className="rounded-lg border bg-background p-3 sm:p-4" aria-label={`Post ${number}: ${post.purpose}`}>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className={cn('inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-semibold',
          reel ? 'bg-fig-soft/70 text-fig' : 'bg-leaf-soft text-leaf-ink')}>
          {reel ? <Clapperboard className="size-3.5" aria-hidden="true" /> : <ImageIcon className="size-3.5" aria-hidden="true" />}
          {reel ? `Reel · ${reel.seconds} s` : `Picture · ${post.aspect_ratio}`}
        </span>
        <span className="font-medium text-muted-foreground">{timeLabel(post.time)}</span>
        <span className="inline-flex items-center gap-1">{post.platforms.map(p => <PlatformIcon key={p} platform={p} className="size-3.5" />)}
          <span className="sr-only">{post.platforms.map(p => PLATFORM_NAMES[p]).join(' and ')}</span></span>
        <span className="text-muted-foreground">#{number}</span>
      </div>
      <p className="mt-2 text-sm font-semibold">{post.purpose}{post.headline && <span className="font-normal text-muted-foreground"> · “{post.headline}”</span>}</p>
      {listings.length > 0 && <p className="mt-0.5 text-xs text-muted-foreground">Shows {listings.join(', ')}</p>}
      <p className={cn('mt-2 text-sm leading-relaxed whitespace-pre-line', !more && 'line-clamp-3')}>{post.caption}</p>
      {post.hashtags.length > 0 && <p className="mt-1 text-sm text-primary">{post.hashtags.join(' ')}</p>}
      <button type="button" onClick={() => setMore(m => !m)} aria-expanded={more}
        className="mt-2 inline-flex items-center gap-1 rounded text-xs font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-ring">
        <ChevronDown className={cn('size-3.5 transition-transform', more && 'rotate-180')} aria-hidden="true" />
        {more ? 'Show less' : reel ? 'Show the reel’s beats and prompt' : 'Show the picture’s prompt'}
      </button>
      {more && (
        <div className="mt-3 space-y-3 rounded-md bg-muted/60 p-3 text-sm">
          {post.call_to_action && <p><span className="font-medium">Call to action: </span>{post.call_to_action}</p>}
          <p className="leading-relaxed"><span className="font-medium">{reel ? 'Look: ' : 'Prompt: '}</span>{post.visual}</p>
          {reel && (
            <>
              <ol className="space-y-1.5">
                {reel.beats.map((b, i) => (
                  <li key={i} className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-2">
                    <span className="font-mono text-xs text-muted-foreground tabular-nums">{b.start}–{b.end} s</span>
                    <span>{b.shows}{b.on_screen_text && <span className="block text-xs text-muted-foreground">On screen: “{b.on_screen_text}”</span>}</span>
                  </li>
                ))}
              </ol>
              {reel.sound && <p><span className="font-medium">Sound: </span>{reel.sound}</p>}
            </>
          )}
        </div>
      )}
    </article>
  )
}
