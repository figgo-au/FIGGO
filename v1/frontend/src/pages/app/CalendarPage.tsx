import { useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight, GripVertical } from 'lucide-react'
import { useOpenDay } from '@/components/DayDrawer'
import { PostImage } from '@/components/posts'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { allPosts, dayKey, isEditable, localTime, STATUS, timeOf, zonedToUtcIso } from '@/lib/posts'
import { useBusiness, useCampaigns, useReschedule } from '@/lib/queries'
import type { Post, PostStatus } from '@/lib/types'
import { cn } from '@/lib/utils'
import { toast } from 'sonner'

// Month calendar. Desktop: a grid where posts can be dragged to another day (the time of
// day is kept). Phones: the same month as a list of days, since a 7-column grid is
// unreadable at 390px. Clicking a day opens the day drawer with each post's editor.
// All dates are the business's local dates, worked out as plain YYYY-MM-DD strings so
// the viewer's own timezone can never shift a post onto the wrong day.

const addDays = (key: string, n: number) => {
  const [y, m, d] = key.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10)
}
const weekdayIdx = (key: string) => (new Date(key + 'T00:00:00Z').getUTCDay() + 6) % 7   // Monday = 0
const monthLabel = (key: string) =>
  new Date(key + 'T00:00:00Z').toLocaleDateString('en-AU', { month: 'long', year: 'numeric', timeZone: 'UTC' })
const shiftMonth = (key: string, n: number) => {
  const [y, m] = key.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1 + n, 1)).toISOString().slice(0, 10)
}

type Filter = 'all' | PostStatus
const FILTERS: [Filter, string][] = [
  ['all', 'All'], ['awaiting_approval', 'Needs approval'], ['scheduled', 'Scheduled'],
  ['published', 'Published'], ['expired', 'Missed'], ['failed', 'Failed'],
]

const STRIPE: Record<PostStatus, string> = {
  awaiting_approval: 'border-l-st-awaiting', scheduled: 'border-l-st-scheduled', publishing: 'border-l-st-scheduled',
  published: 'border-l-st-published', failed: 'border-l-st-failed', expired: 'border-l-st-expired',
}

export function CalendarPage() {
  const campaigns = useCampaigns()
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'
  const today = dayKey(new Date(), tz)
  const [month, setMonth] = useState(today.slice(0, 8) + '01')
  const [filter, setFilter] = useState<Filter>('all')
  const [dragId, setDragId] = useState<string | null>(null)
  const [over, setOver] = useState<string | null>(null)
  const openDay = useOpenDay()
  const move = useReschedule()

  const posts = useMemo(() => allPosts(campaigns.data), [campaigns.data])
  const counts = useMemo(() => {
    const c: Record<string, number> = { all: posts.length }
    for (const p of posts) c[p.status] = (c[p.status] ?? 0) + 1
    return c
  }, [posts])
  const byDay = useMemo(() => {
    const m = new Map<string, Post[]>()
    for (const p of posts) {
      if (filter !== 'all' && p.status !== filter) continue
      const k = dayKey(p.scheduled_at, tz)
      m.set(k, [...(m.get(k) ?? []), p])
    }
    return m
  }, [posts, filter, tz])

  const start = addDays(month, -weekdayIdx(month))
  const cells = Array.from({ length: 42 }, (_, i) => addDays(start, i))
  const monthDays = cells.filter(k => k.slice(0, 7) === month.slice(0, 7))

  const drop = (day: string) => {
    const p = posts.find(x => x.id === dragId)
    setDragId(null); setOver(null)
    if (!p || day < today || dayKey(p.scheduled_at, tz) === day) return
    const time = localTime(p.scheduled_at, tz)
    const iso = zonedToUtcIso(day, time, tz)
    // Dropped onto today at a time that has already gone: the server would refuse it, so
    // say why and open the day to pick a new time instead of failing after the fact.
    if (Date.parse(iso) < Date.now() + 60_000) {
      toast(`${time} has already passed today. Pick a new time for it.`)
      openDay(dayKey(p.scheduled_at, tz))
      return
    }
    move.mutate({ id: p.id, date: day, time, iso })
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-8 sm:py-10">
      <header className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <p className="text-sm text-muted-foreground">Calendar</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">{monthLabel(month)}</h1>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="icon-lg" aria-label="Previous month" onClick={() => setMonth(m => shiftMonth(m, -1))}><ChevronLeft /></Button>
          <Button variant="outline" size="lg" onClick={() => setMonth(today.slice(0, 8) + '01')}>Today</Button>
          <Button variant="outline" size="icon-lg" aria-label="Next month" onClick={() => setMonth(m => shiftMonth(m, 1))}><ChevronRight /></Button>
        </div>
      </header>

      <div role="group" aria-label="Show" className="mt-6 flex gap-2 overflow-x-auto pb-1">
        {FILTERS.map(([f, label]) => (
          <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}
            className={cn('inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm transition-all',
              filter === f ? 'border-transparent bg-foreground text-background' : 'bg-card text-muted-foreground hover:text-foreground')}>
            {label}<span className={cn('tabular-nums text-xs', filter === f ? 'opacity-70' : 'text-muted-foreground/70')}>{counts[f] ?? 0}</span>
          </button>
        ))}
      </div>

      {campaigns.isPending ? <Skeleton className="mt-6 h-[640px] rounded-xl" /> : (
        <>
          {/* Desktop and tablet: month grid with drag to reschedule. */}
          <div className="mt-6 hidden overflow-hidden rounded-xl border bg-card md:block">
            <div className="grid grid-cols-7 border-b bg-subtle text-xs font-medium text-muted-foreground">
              {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(d => <div key={d} className="px-3 py-2">{d}</div>)}
            </div>
            <div className="grid grid-cols-7">
              {cells.map((k, i) => {
                const list = byDay.get(k) ?? []
                const inMonth = k.slice(0, 7) === month.slice(0, 7)
                const past = k < today
                const label = new Date(k + 'T00:00:00Z').toLocaleDateString('en-AU', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
                return (
                  <div key={k} role="button" tabIndex={0}
                    aria-label={`${label}, ${list.length ? `${list.length} post${list.length > 1 ? 's' : ''}` : 'nothing scheduled'}`}
                    onClick={() => openDay(k)}
                    onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openDay(k) } }}
                    onDragOver={e => { if (dragId && !past) { e.preventDefault(); setOver(k) } }}
                    onDragLeave={() => setOver(o => (o === k ? null : o))}
                    onDrop={e => { e.preventDefault(); drop(k) }}
                    className={cn('group relative min-h-32 cursor-pointer border-b border-r p-1.5 text-left transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset',
                      i % 7 === 6 && 'border-r-0', i >= 35 && 'border-b-0',
                      !inMonth && 'bg-subtle/60', past && 'bg-subtle/40',
                      over === k ? 'bg-brand-soft ring-2 ring-inset ring-brand' : 'hover:bg-accent/40')}>
                    <span className={cn('mb-1 inline-grid size-6 place-items-center rounded-full text-xs tabular-nums',
                      k === today ? 'bg-brand font-semibold text-brand-foreground' : inMonth ? 'text-foreground' : 'text-muted-foreground/60')}>
                      {Number(k.slice(8))}
                    </span>
                    <div className="space-y-1">
                      {list.slice(0, 3).map(p => {
                        const can = isEditable(p)
                        return (
                          <div key={p.id} draggable={can}
                            onDragStart={e => { setDragId(p.id); e.dataTransfer.effectAllowed = 'move' }}
                            onDragEnd={() => { setDragId(null); setOver(null) }}
                            title={`${timeOf(p.scheduled_at, tz)} · ${p.angle} · ${STATUS[p.status].label}${can ? ' · drag to move' : ''}`}
                            className={cn('flex items-center gap-1.5 rounded-md border border-l-[3px] bg-card p-1 pr-1.5 text-[11px] shadow-sm transition-all',
                              STRIPE[p.status], can && 'cursor-grab active:cursor-grabbing hover:-translate-y-px hover:shadow-md',
                              dragId === p.id && 'opacity-40', past && p.status !== 'published' && 'opacity-70')}>
                            <PostImage post={p} className="size-6 shrink-0 rounded" />
                            <span className="min-w-0 flex-1 truncate"><span className="tabular-nums text-muted-foreground">{timeOf(p.scheduled_at, tz)}</span> {p.angle}</span>
                            {can && <GripVertical className="size-3 shrink-0 text-muted-foreground/50 opacity-0 transition-opacity group-hover:opacity-100" aria-hidden />}
                          </div>
                        )
                      })}
                      {list.length > 3 && <p className="px-1 text-[11px] font-medium text-muted-foreground">+{list.length - 3} more</p>}
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
          <p className="mt-3 hidden text-xs text-muted-foreground md:block">Drag a post to another day to move it; it keeps its time. Click a day to open, edit and approve its posts.</p>

          {/* Phones: the month as a list of days that have posts. */}
          <ol className="mt-6 space-y-3 md:hidden">
            {monthDays.filter(k => byDay.has(k)).map(k => (
              <li key={k}>
                <button onClick={() => openDay(k)} className="w-full rounded-xl border bg-card p-3 text-left transition-colors active:bg-accent">
                  <p className="flex items-center gap-2 text-sm font-medium">
                    {k === today && <span className="rounded-full bg-brand px-2 py-0.5 text-[11px] text-brand-foreground">Today</span>}
                    {new Date(k + 'T00:00:00Z').toLocaleDateString('en-AU', { weekday: 'long', day: 'numeric', month: 'short', timeZone: 'UTC' })}
                  </p>
                  <ul className="mt-2 space-y-2">
                    {byDay.get(k)!.map(p => (
                      <li key={p.id} className={cn('flex items-center gap-3 rounded-lg border border-l-[3px] p-2', STRIPE[p.status])}>
                        <PostImage post={p} className="size-10 shrink-0 rounded-md" />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm">{p.angle}</span>
                          <span className="text-xs text-muted-foreground">{timeOf(p.scheduled_at, tz)} · {STATUS[p.status].label}</span>
                        </span>
                      </li>
                    ))}
                  </ul>
                </button>
              </li>
            ))}
            {!monthDays.some(k => byDay.has(k)) && (
              <li className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">No posts this month{filter !== 'all' ? ' with that filter' : ''}.</li>
            )}
          </ol>
        </>
      )}
    </div>
  )
}
