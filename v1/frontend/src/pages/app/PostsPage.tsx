import { useMemo, useState } from 'react'
import { Search } from 'lucide-react'
import { useOpenDay } from '@/components/DayDrawer'
import { PlatformTags, PostImage, StatusBadge } from '@/components/posts'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { captionOf, dayKey, fmt, timeOf } from '@/lib/posts'
import { useBusiness, useCampaigns } from '@/lib/queries'
import type { PostStatus, Source } from '@/lib/types'
import { cn } from '@/lib/utils'

// Every post as a list, newest first, filterable by status and by who started it (your
// own campaigns vs. the ones written for you automatically). Each opens its day drawer.

type StatusFilter = 'all' | PostStatus
type SourceFilter = 'all' | Source
const STATUS_FILTERS: [StatusFilter, string][] = [
  ['all', 'All'], ['awaiting_approval', 'Needs approval'], ['scheduled', 'Scheduled'],
  ['published', 'Published'], ['expired', 'Missed'], ['failed', 'Failed'],
]
const SOURCE_FILTERS: [SourceFilter, string][] = [
  ['all', 'Everyone'], ['customer', 'Your campaigns'], ['own', 'Your own posts'], ['baseline', 'Written for you'], ['flash', 'Flash offers'],
]

export function PostsPage() {
  const campaigns = useCampaigns()
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'
  const openDay = useOpenDay()
  const [status, setStatus] = useState<StatusFilter>('all')
  const [source, setSource] = useState<SourceFilter>('all')
  const [q, setQ] = useState('')

  const rows = useMemo(() => (campaigns.data ?? [])
    .flatMap(c => c.posts.map(p => ({ p, title: c.title, source: (p.source ?? c.source ?? 'customer') as Source })))
    .sort((a, b) => b.p.scheduled_at.localeCompare(a.p.scheduled_at)), [campaigns.data])

  const count = (fs: StatusFilter, fsrc: SourceFilter) =>
    rows.filter(r => (fs === 'all' || r.p.status === fs) && (fsrc === 'all' || r.source === fsrc)).length
  const needle = q.trim().toLowerCase()
  const shown = rows.filter(r => (status === 'all' || r.p.status === status) && (source === 'all' || r.source === source)
    && (!needle || `${r.p.angle} ${captionOf(r.p)} ${r.title}`.toLowerCase().includes(needle)))

  const chips = <T extends string>(items: [T, string][], value: T, set: (v: T) => void, n: (v: T) => number, label: string) => (
    <div role="group" aria-label={label} className="flex gap-2 overflow-x-auto pb-1">
      {items.map(([v, l]) => (
        <button key={v} aria-pressed={value === v} onClick={() => set(v)}
          className={cn('inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm transition-all',
            value === v ? 'border-transparent bg-foreground text-background' : 'bg-card text-muted-foreground hover:text-foreground')}>
          {l}<span className={cn('text-xs tabular-nums', value === v ? 'opacity-70' : 'text-muted-foreground/70')}>{n(v)}</span>
        </button>
      ))}
    </div>
  )

  return (
    <div className="mx-auto max-w-5xl px-4 py-6 sm:px-8 sm:py-10">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm text-muted-foreground">Posts</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">Every post</h1>
        </div>
        <label className="relative sm:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <span className="sr-only">Search posts</span>
          <Input value={q} onChange={e => setQ(e.target.value)} placeholder="Search posts" className="h-9 pl-9" />
        </label>
      </header>

      <div className="mt-6 space-y-2">
        {chips(STATUS_FILTERS, status, setStatus, v => count(v, source), 'Status')}
        {chips(SOURCE_FILTERS, source, setSource, v => count(status, v), 'Who started it')}
      </div>

      {campaigns.isPending ? <Skeleton className="mt-6 h-96 rounded-xl" /> : (
        <ul className="mt-6 divide-y overflow-hidden rounded-xl border bg-card">
          {shown.map(({ p, title, source: src }, i) => (
            <li key={p.id} style={{ animationDelay: `${Math.min(i, 12) * 30}ms` }} className="animate-in fade-in fill-mode-both duration-300">
              <button onClick={() => openDay(dayKey(p.scheduled_at, tz))}
                className="flex w-full items-center gap-4 px-4 py-3 text-left transition-colors hover:bg-subtle focus-visible:bg-subtle focus-visible:outline-none sm:px-5">
                <PostImage post={p} className="size-12 shrink-0 rounded-md border" />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
                    {fmt(p.scheduled_at, tz, { weekday: 'short', day: 'numeric', month: 'short' })} · {timeOf(p.scheduled_at, tz)}
                    <span className="hidden sm:inline">· {title}</span>
                    {src === 'baseline' && <span className="rounded-full bg-brand-soft px-1.5 py-px text-[11px] font-medium text-brand">Written for you</span>}
                  </span>
                  <span className="block truncate text-sm font-medium">{p.angle || captionOf(p)}</span>
                  <span className="mt-1 hidden sm:block"><PlatformTags post={p} /></span>
                </span>
                <StatusBadge status={p.status} className="shrink-0" />
              </button>
            </li>
          ))}
          {!shown.length && <li className="px-5 py-12 text-center text-sm text-muted-foreground">No posts match.</li>}
        </ul>
      )}
    </div>
  )
}
