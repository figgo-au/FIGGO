import { CrmSnapshot } from '@/components/crm/Insights'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, ArrowRight, CalendarClock, Check, Hourglass, Loader2, MessageSquarePlus, Send, Sparkles, SquarePen, TrendingUp, Undo2 } from 'lucide-react'
import { toast } from 'sonner'
import { useOpenDay } from '@/components/DayDrawer'
import { PhotoRequestActions } from '@/components/creative'
import { PlatformTags, PostImage, StatusBadge } from '@/components/posts'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { CountUp } from '@/components/motion'
import { ApiError } from '@/lib/api'
import { allPosts, captionOf, dayKey, fmt, openPhotoRequests, relativeDay, timeOf } from '@/lib/posts'
import { useBusiness, useCampaigns, usePostAction, useStats } from '@/lib/queries'
import { stream } from '@/lib/sse'
import type { Post } from '@/lib/types'
import { cn } from '@/lib/utils'

export function DashboardPage() {
  const campaigns = useCampaigns()
  const stats = useStats()
  const business = useBusiness()
  const tz = business.data?.profile.timezone ?? 'Australia/Sydney'
  const writer = useFirstTwoWeeks()

  const posts = useMemo(() => allPosts(campaigns.data), [campaigns.data])
  const now = Date.now()
  const upcoming = posts.filter(p => ['awaiting_approval', 'scheduled'].includes(p.status) && Date.parse(p.scheduled_at) >= now)
  const awaiting = upcoming.filter(p => p.status === 'awaiting_approval')
  const next = upcoming[0]
  const trouble = posts.filter(p => p.status === 'failed' || p.status === 'expired').slice(-5).reverse()
  const asks = openPhotoRequests(posts)
  const titles = Object.fromEntries((campaigns.data ?? []).map(c => [c.id, c.title]))

  const loading = campaigns.isPending || business.isPending

  return (
    <div className="relative mx-auto max-w-6xl px-4 py-6 sm:px-8 sm:py-10">
      {/* A soft wash of the brand colour behind the greeting. Decoration only. */}
      <div aria-hidden className="pointer-events-none absolute inset-x-0 -top-20 -z-0 h-72 bg-[radial-gradient(ellipse_45%_70%_at_45%_0%,color-mix(in_oklch,var(--brand)_14%,transparent),transparent_70%)]" />
      <header className="relative flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm text-muted-foreground">{fmt(new Date().toISOString(), tz, { weekday: 'long', day: 'numeric', month: 'long' })}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">
            {greeting(tz)}{business.data ? `, ${business.data.profile.name}` : ''}
          </h1>
        </div>
        <div className="flex gap-2 self-start sm:self-auto">
          <Button render={<Link to="/app/new-post" />} nativeButton={false} variant="outline" className="h-9">
            <SquarePen /> New post
          </Button>
          <Button render={<Link to="/app/campaign" />} nativeButton={false} className="h-9">
            <MessageSquarePlus /> New campaign
          </Button>
        </div>
      </header>

      {writer.state !== 'idle' && <WriterBanner state={writer.state} label={writer.label} />}
      <CrmSnapshot />

      {loading ? <DashboardSkeleton /> : campaigns.isError ? (
        <ErrorCard onRetry={() => campaigns.refetch()} />
      ) : posts.length === 0 ? (
        <EmptyState onWrite={writer.start} busy={writer.state === 'running'} />
      ) : (
        <>
          {awaiting.length > 0 && (
            <a href="#approvals" className="group mt-8 flex items-center gap-3 rounded-xl border border-st-awaiting/25 bg-st-awaiting-soft px-4 py-3 text-sm text-st-awaiting transition-all animate-in fade-in slide-in-from-top-2 duration-500 hover:border-st-awaiting/50">
              <span className="relative grid size-7 shrink-0 place-items-center">
                <span aria-hidden className="absolute inset-0 animate-ping-soft rounded-full bg-st-awaiting/25" />
                <span className="relative grid size-7 place-items-center rounded-full bg-st-awaiting/15 font-semibold tabular-nums">{awaiting.length}</span>
              </span>
              <span className="flex-1 font-medium">{awaiting.length === 1 ? 'A post needs' : 'Posts need'} your approval before they can go out.</span>
              <ArrowRight className="size-4 transition-transform group-hover:translate-x-1" aria-hidden />
            </a>
          )}

          <div className="mt-8 grid gap-6 lg:grid-cols-[1fr_300px]">
            <div className="min-w-0 space-y-6">
              {next ? <NextUp post={next} tz={tz} /> : <NothingUpcoming />}
              <WeekStrip posts={posts} tz={tz} />
              {asks.length > 0 && <div className="lg:hidden"><PhotoAsks posts={asks} tz={tz} titles={titles} /></div>}
              {awaiting.length > 0 && <ApprovalList posts={awaiting} tz={tz} />}
            </div>
            <div className="space-y-6">
              {asks.length > 0 && <div className="hidden lg:block"><PhotoAsks posts={asks} tz={tz} titles={titles} /></div>}
              <Snapshot stats={stats.data} />
              {trouble.length > 0 && <Attention posts={trouble} tz={tz} />}
            </div>
          </div>
        </>
      )}
    </div>
  )
}

function greeting(tz: string) {
  const h = Number(fmt(new Date().toISOString(), tz, { hour: 'numeric', hour12: false }))
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
}

const card = 'rounded-xl border bg-card shadow-[0_1px_2px_oklch(0_0_0/0.04)] transition-shadow duration-300 hover:shadow-[0_8px_30px_-12px_oklch(0.3_0.08_264/0.18)]'

function CardHead({ title, action }: { title: string; action?: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b px-5 py-3.5">
      <h2 className="text-sm font-semibold">{title}</h2>{action}
    </div>
  )
}

function ApproveButton({ post, size = 'default', quiet = false }: { post: Post; size?: 'default' | 'sm'; quiet?: boolean }) {
  const approve = usePostAction('approve', 'Approved. It will go out on time.')
  const unapprove = usePostAction('unapprove', 'Moved back to drafts.')
  if (post.status === 'scheduled') {
    return (
      <Button variant="outline" size={size} disabled={unapprove.isPending} onClick={() => unapprove.mutate(post.id)}>
        {unapprove.isPending ? <Loader2 className="animate-spin" /> : <Undo2 />} Undo approval
      </Button>
    )
  }
  // Between the server saying yes and the list refreshing, the button turns green, so the
  // owner sees their tap land before the row moves away.
  if (approve.isSuccess) {
    return (
      <Button size={size} disabled className="border-transparent bg-st-published text-white opacity-100 animate-in zoom-in-90 duration-300">
        <Check /> Approved
      </Button>
    )
  }
  return (
    <Button size={size} variant={quiet ? 'outline' : 'default'} disabled={approve.isPending} onClick={() => approve.mutate(post.id)}
      className={cn('transition-all active:scale-95', quiet && 'hover:border-brand hover:bg-brand hover:text-brand-foreground')}>
      {approve.isPending ? <Loader2 className="animate-spin" /> : <Check />} Approve
    </Button>
  )
}

function NextUp({ post, tz }: { post: Post; tz: string }) {
  const openDay = useOpenDay()
  return (
    <section className={card} aria-labelledby="next-up">
      <CardHead title="Next up" action={<StatusBadge status={post.status} />} />
      <div className="grid gap-5 p-5 sm:grid-cols-[200px_1fr]">
        <button onClick={() => openDay(dayKey(post.scheduled_at, tz))} aria-label="Open this post"
          className="group/img block w-full max-w-56 overflow-hidden rounded-lg border focus-visible:ring-2 focus-visible:ring-ring sm:max-w-none">
          <PostImage post={post} className="aspect-[4/5] w-full transition-transform duration-500 group-hover/img:scale-105" />
        </button>
        <div className="flex min-w-0 flex-col">
          <p id="next-up" className="text-sm font-medium">
            {relativeDay(post.scheduled_at, tz)} <span className="text-muted-foreground">· {timeOf(post.scheduled_at, tz)}</span>
          </p>
          {post.angle && <p className="mt-1 text-sm text-muted-foreground">{post.angle}</p>}
          <p className="mt-3 line-clamp-5 whitespace-pre-line text-sm leading-relaxed">{captionOf(post)}</p>
          <div className="mt-auto flex flex-wrap items-center justify-between gap-3 pt-5">
            <PlatformTags post={post} />
            <div className="flex gap-2">
              <Button variant="ghost" onClick={() => openDay(dayKey(post.scheduled_at, tz))}>Edit</Button>
              <ApproveButton post={post} />
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

function NothingUpcoming() {
  return (
    <section className={cn(card, 'p-8 text-center')}>
      <h2 className="font-semibold">Nothing scheduled</h2>
      <p className="mx-auto mt-1 max-w-sm text-sm text-muted-foreground">Every post has gone out. Ask for a new campaign to keep posting.</p>
      <Button render={<Link to="/app/campaign" />} nativeButton={false} variant="outline" className="mt-5">New campaign</Button>
    </section>
  )
}

function WeekStrip({ posts, tz }: { posts: Post[]; tz: string }) {
  const openDay = useOpenDay()
  const days = Array.from({ length: 7 }, (_, i) => new Date(Date.now() + i * 86_400_000))
  const byDay = new Map<string, Post[]>()
  for (const p of posts) {
    const k = dayKey(p.scheduled_at, tz)
    byDay.set(k, [...(byDay.get(k) ?? []), p])
  }
  return (
    <section className={card}>
      <CardHead title="The next 7 days" action={<Link to="/app/calendar" className="text-xs font-medium text-muted-foreground hover:text-foreground">Open calendar</Link>} />
      <ol className="grid grid-cols-7 divide-x">
        {days.map((d, i) => {
          const k = dayKey(d, tz)
          const list = byDay.get(k) ?? []
          return (
            <li key={k} className={cn('min-w-0 text-center', i === 0 && 'bg-subtle')}>
              <button onClick={() => openDay(k)} aria-label={`${fmt(d.toISOString(), tz, { weekday: 'long', day: 'numeric', month: 'long' })}, ${list.length} posts`}
                className="h-full w-full px-1 py-3 transition-colors hover:bg-accent/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset sm:px-2">
              <p className="text-[11px] text-muted-foreground">{i === 0 ? 'Today' : fmt(d.toISOString(), tz, { weekday: 'short' })}</p>
              <p className="text-sm font-medium tabular-nums">{fmt(d.toISOString(), tz, { day: 'numeric' })}</p>
              <div className="mt-2 flex flex-col items-center gap-1.5">
                {list.length === 0 && <span className="text-xs text-muted-foreground/60" aria-label="No posts">·</span>}
                {list.slice(0, 2).map(p => (
                  <div key={p.id} className="relative w-full max-w-14" title={`${timeOf(p.scheduled_at, tz)} · ${p.angle}`}>
                    <PostImage post={p} className="aspect-square w-full rounded-md border" />
                    <span className={cn('absolute -right-1 -top-1 size-2.5 rounded-full ring-2 ring-card', dotFor(p))} aria-hidden />
                  </div>
                ))}
                {list.length > 2 && <span className="text-[11px] text-muted-foreground">+{list.length - 2}</span>}
              </div>
              </button>
            </li>
          )
        })}
      </ol>
    </section>
  )
}

const dotFor = (p: Post) => ({
  awaiting_approval: 'bg-st-awaiting', scheduled: 'bg-st-scheduled', publishing: 'bg-st-scheduled',
  published: 'bg-st-published', failed: 'bg-st-failed', expired: 'bg-st-expired',
})[p.status]

function ApprovalList({ posts, tz }: { posts: Post[]; tz: string }) {
  const openDay = useOpenDay()
  return (
    <section id="approvals" className={cn(card, 'scroll-mt-20')}>
      <CardHead title="Waiting for your approval" action={<span className="text-xs text-muted-foreground tabular-nums">{posts.length}</span>} />
      <ul className="divide-y">
        {posts.map((p, k) => (
          <li key={p.id} style={{ animationDelay: `${k * 60}ms` }}
            className="flex items-center gap-4 px-5 py-3.5 transition-colors animate-in fade-in slide-in-from-left-2 fill-mode-both duration-500 hover:bg-subtle">
            <PostImage post={p} className="size-12 shrink-0 rounded-md border" />
            <button onClick={() => openDay(dayKey(p.scheduled_at, tz))} className="min-w-0 flex-1 rounded text-left focus-visible:ring-2 focus-visible:ring-ring">
              <p className="text-sm font-medium">{relativeDay(p.scheduled_at, tz)} <span className="font-normal text-muted-foreground">· {timeOf(p.scheduled_at, tz)}</span></p>
              <p className="truncate text-sm text-muted-foreground">{p.angle || captionOf(p)}</p>
            </button>
            <ApproveButton post={p} size="sm" quiet />
          </li>
        ))}
      </ul>
    </section>
  )
}

function Snapshot({ stats }: { stats?: import('@/lib/types').Stats }) {
  // Numbers count up when they first appear; a missing one shows a dash, never a 0.
  const num = (v: number | null | undefined, suffix = '') => v == null ? '—' : <CountUp value={v} suffix={suffix} duration={800} />
  const tiles: [string, React.ReactNode, typeof Send, string][] = [
    ['Published, last 30 days', num(stats?.published_30d), Send, 'bg-st-published-soft text-st-published'],
    ['Scheduled', num(stats?.scheduled), CalendarClock, 'bg-st-scheduled-soft text-st-scheduled'],
    ['Waiting for approval', num(stats?.awaiting), Hourglass, 'bg-st-awaiting-soft text-st-awaiting'],
    ['Approval rate', num(stats?.approval_rate == null ? null : Math.round(stats.approval_rate * 100), '%'), TrendingUp, 'bg-brand-soft text-brand'],
  ]
  return (
    <section className={card}>
      <CardHead title="At a glance" action={<Link to="/app/analytics" className="text-xs font-medium text-muted-foreground hover:text-foreground">Analytics</Link>} />
      <dl className="grid grid-cols-2 gap-px bg-border">
        {tiles.map(([label, value, Icon, tint]) => (
          <div key={label} className="bg-card px-5 py-4">
            <span aria-hidden className={cn('mb-2 inline-grid size-7 place-items-center rounded-lg', tint)}><Icon className="size-3.5" /></span>
            <dt className="text-xs text-muted-foreground">{label}</dt>
            <dd className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

/** Photos the AI asked for while writing. Each goes straight onto its post when added;
 *  skipping one hands the decision back to the AI. */
function PhotoAsks({ posts, tz, titles }: { posts: Post[]; tz: string; titles: Record<string, string> }) {
  return (
    <section className={card}>
      <CardHead title="Photos that would help" />
      <ul className="divide-y">
        {posts.map(p => (
          <li key={p.id} className="flex gap-3 px-5 py-3.5">
            <PostImage post={p} className="aspect-[4/5] w-12 shrink-0 self-start rounded-md border" />
            <div className="min-w-0 space-y-2 text-sm">
              <p className="truncate text-xs text-muted-foreground">{titles[p.campaign_id] ?? 'Campaign'} · {fmt(p.scheduled_at, tz, { weekday: 'short', day: 'numeric', month: 'short' })}</p>
              <p className="leading-snug">{p.creative?.photo_request}</p>
              <PhotoRequestActions post={p} />
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Attention({ posts, tz }: { posts: Post[]; tz: string }) {
  return (
    <section className={card}>
      <CardHead title="Needs a look" />
      <ul className="divide-y">
        {posts.map(p => (
          <li key={p.id} className="flex gap-3 px-5 py-3.5">
            <AlertTriangle className={cn('mt-0.5 size-4 shrink-0', p.status === 'failed' ? 'text-st-failed' : 'text-st-expired')} aria-hidden />
            <div className="min-w-0 text-sm">
              <p className="font-medium">{p.status === 'failed' ? "Couldn't publish" : 'Missed: never approved'}</p>
              <p className="truncate text-muted-foreground">{fmt(p.scheduled_at, tz, { day: 'numeric', month: 'short' })} · {p.angle}</p>
              {p.error && <p className="mt-1 line-clamp-2 text-xs text-st-failed">{p.error}</p>}
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

function EmptyState({ onWrite, busy }: { onWrite: () => void; busy: boolean }) {
  return (
    <section className={cn(card, 'mt-8 overflow-hidden')}>
      <div className="grid gap-8 p-6 sm:p-10 md:grid-cols-[1.3fr_1fr] md:items-center">
        <div>
          <span className="inline-flex size-10 items-center justify-center rounded-lg bg-brand-soft text-brand"><Sparkles className="size-5" aria-hidden /></span>
          <h2 className="mt-5 text-xl font-semibold tracking-[-0.015em]">Let's get your first posts written</h2>
          <p className="mt-2 max-w-md text-sm leading-relaxed text-muted-foreground">
            We'll write two weeks of posts from your business profile, one a day, ready for you to approve.
            Or tell us something specific to promote.
          </p>
          <div className="mt-6 flex flex-col gap-2 sm:flex-row">
            <Button onClick={onWrite} disabled={busy} className="h-10">
              {busy ? <Loader2 className="animate-spin" /> : <Sparkles />} Write my first two weeks
            </Button>
            <Button render={<Link to="/app/campaign" />} nativeButton={false} variant="outline" className="h-10">Ask for a campaign</Button>
          </div>
        </div>
        <ol className="space-y-3 text-sm">
          {['We write a post for each day', 'You read, edit and approve', 'Each one goes out at its time'].map((t, i) => (
            <li key={t} className="flex items-center gap-3 rounded-lg border bg-subtle px-4 py-3">
              <span className="grid size-6 place-items-center rounded-full bg-background text-xs font-medium tabular-nums">{i + 1}</span>{t}
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

function WriterBanner({ state, label }: { state: WriterState; label: string }) {
  return (
    <div role="status" className={cn('mt-8 flex items-center gap-3 rounded-xl border px-4 py-3 text-sm',
      state === 'running' ? 'border-brand/30 bg-brand-soft text-brand' : 'bg-card')}>
      {state === 'running' && <Loader2 className="size-4 animate-spin" aria-hidden />}
      <span className="font-medium">{label}</span>
    </div>
  )
}

function ErrorCard({ onRetry }: { onRetry: () => void }) {
  return (
    <div role="alert" className={cn(card, 'mt-8 p-8 text-center')}>
      <h2 className="font-semibold">We couldn't load your posts</h2>
      <p className="mt-1 text-sm text-muted-foreground">Check your connection and try again.</p>
      <Button variant="outline" className="mt-5" onClick={onRetry}>Try again</Button>
    </div>
  )
}

function DashboardSkeleton() {
  return (
    <div className="mt-8 grid gap-6 lg:grid-cols-[1fr_300px]" aria-hidden>
      <div className="space-y-6"><Skeleton className="h-64 rounded-xl" /><Skeleton className="h-40 rounded-xl" /></div>
      <Skeleton className="h-56 rounded-xl" />
    </div>
  )
}

// --- First two weeks: started from onboarding (?firstTwoWeeks=1) or the empty state. ---

type WriterState = 'idle' | 'running' | 'done'

function useFirstTwoWeeks() {
  const [params, setParams] = useSearchParams()
  const qc = useQueryClient()
  const [state, setState] = useState<WriterState>('idle')
  const [label, setLabel] = useState('')
  const started = useRef(false)

  const start = async () => {
    if (started.current) return
    started.current = true
    setState('running'); setLabel('Writing your first two weeks…')
    let saved = false
    try {
      await stream('/api/campaigns/first-two-weeks', undefined, ({ event, data }) => {
        if (event === 'status' && typeof data.label === 'string') setLabel(data.label)
        if (event === 'result' && data.campaign) saved = true
        if (event === 'error') throw new Error(String(data.message ?? 'failed'))
      })
      await qc.invalidateQueries()
      if (saved) { setState('done'); setLabel('Your first two weeks are ready to approve.'); toast.success('Your first two weeks are written.') }
      else { setState('idle'); toast("We didn't manage to write anything that time. Try again, or ask for a campaign.") }
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) { setState('idle'); await qc.invalidateQueries(); return }  // already written
      setState('idle')
      toast.error("Couldn't write your first two weeks. You can try again, or ask for a campaign.")
    } finally {
      started.current = false
    }
  }

  // Coming straight from onboarding with "Start today": kick it off once, then drop the
  // flag from the URL so a refresh doesn't try again.
  useEffect(() => {
    if (params.get('firstTwoWeeks') === '1') {
      setParams({}, { replace: true })
      void start()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return { state, label, start }
}
