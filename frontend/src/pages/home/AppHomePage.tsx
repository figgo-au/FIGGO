import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CircleCheck, Inbox, Megaphone, Plus, TriangleAlert } from 'lucide-react'
import { Notice, PageHeader, Panel } from '@/components/app/page'
import { useBusiness } from '@/components/app/useBusiness'
import { useLoad, type Loaded } from '@/components/app/useLoad'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { PostPicture } from '@/components/posts/PostRow'
import { Button } from '@/components/ui/button'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { api } from '@/lib/api'
import { PLATFORMS, PLATFORM_NAME, type Connection, type Platform } from '@/lib/connections'
import { getCredits, resetsOn, type Allowance, type Credits } from '@/lib/credits'
import {
  attentionLine, dayLabel, greeting, listingsNote, platformLine, postCounts, problemLine,
  publishedNote, recentPosts, waitingPosts,
} from '@/lib/home'
import { DASH, fetchDashboard, type Dashboard } from '@/lib/insights'
import { listPosts, nextStep, postStatus, shortDate, type Post } from '@/lib/posts'
import type { Product } from '@/lib/products'
import { cn } from '@/lib/utils'

// Home (/home, Kalam, 9 Dec 2026): the first screen after log-in. What needs the owner,
// what went out, how the last 30 days went on each platform, credits left and linked
// accounts. Every figure comes from the server; each part loads on its own, so a slow
// platform never holds up the rest. The rules and words are in lib/home.ts.

type Content = { posts: Post[]; products: Product[] }

// Module-level, so each keeps one identity between renders (useLoad needs that).
const loadContent = (signal?: AbortSignal): Promise<Content> => Promise.all([
  listPosts(undefined, signal),
  api<{ products: Product[] }>('/api/products', { signal }).then(r => r.products),
]).then(([posts, products]) => ({ posts, products }))
const loadInsights = (signal?: AbortSignal) => fetchDashboard('', signal)          // the last 30 days
const loadConnections = (signal?: AbortSignal) =>
  Promise.all(PLATFORMS.map(p => api<Connection>(`/api/connections/${p}`, { signal })))
    .then(found => Object.fromEntries(PLATFORMS.map((p, i) => [p, found[i]])) as Record<Platform, Connection>)

export function AppHomePage() {
  const business = useBusiness()
  // The time when the screen opened: the greeting doesn't change while it's open.
  const [now] = useState(() => new Date())
  const [content, retryContent] = useLoad(loadContent)
  const [credits, retryCredits] = useLoad(getCredits)
  const hasListings = content.kind === 'ready' && content.data.products.length > 0

  return (
    <>
      <PageHeader eyebrow={dayLabel(now)} title={`${greeting(now)}, ${business.name}`}
        actions={<>
          <Link to="/listings/new" className={buttonVariants({ variant: hasListings ? 'outline' : 'default' })}>
            <Plus aria-hidden="true" />Add listing
          </Link>
          {/* Every post starts from a listing: this opens the list to choose one. */}
          {hasListings && (
            <Link to="/listings" className={buttonVariants()}><Megaphone aria-hidden="true" />Make a post</Link>
          )}
        </>} />

      {content.kind === 'failed' && <Notice className="mb-6" onRetry={retryContent}>{content.message}</Notice>}
      {content.kind === 'ready' && <Attention posts={content.data.posts} />}

      <Tiles content={content} credits={credits} />

      <div className="mt-6 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0 space-y-6">
          <Waiting content={content} />
          <Recent content={content} />
        </div>
        <div className="min-w-0 space-y-6">
          <LastThirtyDays />
          <CreditsPanel credits={credits} onRetry={retryCredits} />
          <Accounts />
        </div>
      </div>
    </>
  )
}

// What needs the owner, as links straight to those posts.
function Attention({ posts }: { posts: Post[] }) {
  const counts = postCounts(posts)
  const waiting = attentionLine(counts), problems = problemLine(counts.problems)
  if (!waiting && !problems) return null
  return (
    <div className="mb-6 space-y-3">
      {waiting && (
        <Link to="/posts?show=waiting"
          className="flex items-center gap-3 rounded-lg bg-fig-soft/70 px-4 py-3 text-sm font-medium transition-colors hover:bg-fig-soft focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
          <span className="grid size-7 shrink-0 place-items-center rounded-full bg-card text-fig tabular-nums">{counts.toCheck + counts.toPublish}</span>
          <span className="flex-1">{waiting}</span>
          <ArrowRight className="size-4 shrink-0 text-fig" aria-hidden="true" />
        </Link>
      )}
      {problems && (
        <Link to="/posts?show=problems"
          className="flex items-center gap-3 rounded-lg bg-error-soft px-4 py-3 text-sm font-medium text-destructive focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
          <TriangleAlert className="size-5 shrink-0" aria-hidden="true" />
          <span className="flex-1">{problems} See why, and try again.</span>
          <ArrowRight className="size-4 shrink-0" aria-hidden="true" />
        </Link>
      )}
    </div>
  )
}

function Tiles({ content, credits }: { content: Loaded<Content>; credits: Loaded<Credits> }) {
  const ready = content.kind === 'ready' ? content.data : null
  const counts = ready && postCounts(ready.posts)
  const known = (value: number | undefined | null) => (value === undefined || value === null ? DASH : value.toLocaleString('en-AU'))
  const tiles: { label: string; value: string; note: string }[] = [
    { label: 'Needs you', value: known(counts && counts.toCheck + counts.toPublish), note: 'Posts to check, or to publish' },
    { label: 'Published', value: known(counts?.published), note: counts ? publishedNote(counts) : 'Posts that reached Instagram or Facebook' },
    { label: 'Listings', value: known(ready?.products.length), note: ready ? listingsNote(ready.products) : 'What you sell' },
    {
      label: 'Pictures left this month',
      value: credits.kind === 'ready' ? known(credits.data.pictures.left) : DASH,
      note: credits.kind === 'ready' ? `and ${credits.data.reel_seconds.left} seconds of reel`
        : credits.kind === 'failed' ? "Couldn't load your credits" : 'Credits for pictures and reels',
    },
  ]
  return (
    <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-busy={content.kind === 'loading'}>
      {tiles.map(t => (
        <div key={t.label} className="rounded-lg border bg-card p-4">
          <dt className="text-xs text-muted-foreground">{t.label}</dt>
          <dd className="mt-1.5 font-display text-2xl font-semibold tracking-tight tabular-nums">{t.value}</dd>
          <dd className="mt-1 text-xs leading-snug text-muted-foreground">{t.note}</dd>
        </div>
      ))}
    </dl>
  )
}

function Waiting({ content }: { content: Loaded<Content> }) {
  const all = <Link to="/posts?show=waiting" className={buttonVariants({ variant: 'ghost', size: 'sm' })}>All<ArrowRight aria-hidden="true" /></Link>
  return (
    <Panel title="Waiting for you" description="Read each post, edit it if you like, then approve and publish it."
      actions={content.kind === 'ready' && waitingPosts(content.data.posts, Infinity).length > 5 ? all : undefined}>
      <Rows content={content} pick={posts => waitingPosts(posts)} empty={posts => posts.length
        ? 'Nothing waiting: every post is published or on its way.'
        : 'No posts yet. Open a listing and choose Make a post.'}>
        {(post, name) => {
          const step = nextStep(post)
          return (
            <RowShell post={post} name={name} line={post.caption}
              end={<Link to={`/posts/${post.id}`} className={buttonVariants({ variant: step.main ? 'default' : 'outline', size: 'sm' })}>
                {step.label}<span className="sr-only">: {name}</span>
              </Link>} />
          )
        }}
      </Rows>
    </Panel>
  )
}

function Recent({ content }: { content: Loaded<Content> }) {
  return (
    <Panel title="Recent posts"
      actions={<Link to="/posts" className={buttonVariants({ variant: 'ghost', size: 'sm' })}>All posts<ArrowRight aria-hidden="true" /></Link>}>
      <Rows content={content} pick={posts => recentPosts(posts)} empty={() => 'Nothing published yet.'}>
        {(post, name) => {
          const status = postStatus(post)
          const where = post.publications.map(p => PLATFORM_NAME[p.platform]).join(' and ')
          return (
            <Link to={`/posts/${post.id}`} className="block rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
              <RowShell post={post} name={name} line={[`Made ${shortDate(post.created_at)}`, where].filter(Boolean).join(' · ')}
                end={<Pill tone={status.tone}>{status.label}</Pill>} />
            </Link>
          )
        }}
      </Rows>
    </Panel>
  )
}

// A list of posts inside a panel, with its loading and empty states.
function Rows({ content, pick, empty, children }: {
  content: Loaded<Content>; pick: (posts: Post[]) => Post[]; empty: (posts: Post[]) => string
  children: (post: Post, name: string) => ReactNode
}) {
  if (content.kind === 'loading') return <div className="h-32 animate-pulse rounded-md bg-muted/60" aria-hidden="true" />
  if (content.kind === 'failed') return <p className="text-sm text-muted-foreground">Couldn't load your posts.</p>
  const names = Object.fromEntries(content.data.products.map(p => [p.id, p.name]))
  const posts = pick(content.data.posts)
  if (!posts.length) return <p className="rounded-md bg-muted px-4 py-3 text-sm text-muted-foreground">{empty(content.data.posts)}</p>
  return (
    <ul className="-my-1 divide-y">
      {posts.map(post => <li key={post.id} className="py-1">{children(post, names[post.product_id] ?? 'A deleted listing')}</li>)}
    </ul>
  )
}

function RowShell({ post, name, line, end }: { post: Post; name: string; line: string; end: ReactNode }) {
  return (
    <div className="flex items-center gap-3 py-2">
      <PostPicture post={post} className="size-11 shrink-0 rounded-md" />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{name}</p>
        <p className="truncate text-sm text-muted-foreground">{line}</p>
      </div>
      <div className="shrink-0">{end}</div>
    </div>
  )
}

// Each platform's views of the last 30 days' posts, never added together; enquiries "—".
function LastThirtyDays() {
  const [state, retry] = useLoad<Dashboard>(loadInsights)
  return (
    <Panel title="Last 30 days"
      actions={<Link to="/insights" className={buttonVariants({ variant: 'ghost', size: 'sm' })}>Insights<ArrowRight aria-hidden="true" /></Link>}>
      {state.kind === 'loading' && <p role="status" className="text-sm text-muted-foreground">Fetching your numbers…</p>}
      {state.kind === 'failed' && (
        <div className="space-y-3 text-sm text-muted-foreground">
          <p>Couldn't fetch your numbers just now.</p>
          <Button variant="outline" size="sm" onClick={retry}>Try again</Button>
        </div>
      )}
      {state.kind === 'ready' && (
        <ul className="-my-1 divide-y">
          {state.data.platforms.map(card => {
            const line = platformLine(card)
            return (
              <li key={card.platform} className="flex items-center gap-3 py-2.5">
                <PlatformIcon platform={card.platform} className="size-7" />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">{line.name}</p>
                  <p className="text-xs text-muted-foreground">{line.detail}</p>
                </div>
                <div className="text-right">
                  <p className="font-display text-base font-semibold tabular-nums">{line.views}</p>
                  <p className="text-xs text-muted-foreground">views</p>
                </div>
              </li>
            )
          })}
          <li className="flex items-center gap-3 py-2.5">
            <span className="grid size-7 place-items-center rounded-md bg-muted text-muted-foreground"><Inbox className="size-4" aria-hidden="true" /></span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium">Enquiries</p>
              <p className="text-xs text-muted-foreground">Not counted yet</p>
            </div>
            <p className="font-display text-base font-semibold text-muted-foreground" aria-label="Unknown">{DASH}</p>
          </li>
        </ul>
      )}
      <p className="mt-3 text-xs text-muted-foreground">Views of the posts published in that time. Each platform on its own.</p>
    </Panel>
  )
}

function CreditsPanel({ credits, onRetry }: { credits: Loaded<Credits>; onRetry: () => void }) {
  return (
    <Panel title="Credits this month"
      description={credits.kind === 'ready' ? `For making pictures and reels. They start again on ${resetsOn(credits.data)}.` : 'For making pictures and reels.'}>
      {credits.kind === 'loading' && <div className="h-16 animate-pulse rounded-md bg-muted/60" aria-hidden="true" />}
      {credits.kind === 'failed' && (
        <div className="space-y-3 text-sm text-muted-foreground">
          <p>Couldn't load your credits.</p>
          <Button variant="outline" size="sm" onClick={onRetry}>Try again</Button>
        </div>
      )}
      {credits.kind === 'ready' && (
        <div className="space-y-4">
          <Meter name="Pictures" allowance={credits.data.pictures} unit="" />
          <Meter name="Reel" allowance={credits.data.reel_seconds} unit=" seconds" />
        </div>
      )}
    </Panel>
  )
}

// Customers see credits left, never money (Kalam, 9 Dec).
function Meter({ name, allowance: { left, limit }, unit }: { name: string; allowance: Allowance; unit: string }) {
  const share = limit ? Math.round((left / limit) * 100) : 0
  return (
    <div>
      <p className="flex items-baseline justify-between gap-2 text-sm">
        <span>{name}</span>
        <span className="text-xs text-muted-foreground tabular-nums"><span className="font-medium text-foreground">{left}</span> of {limit}{unit} left</span>
      </p>
      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted" role="meter" aria-label={`${name} credits left this month`}
        aria-valuemin={0} aria-valuemax={limit} aria-valuenow={left}>
        <div className={cn('h-full rounded-full', share > 20 ? 'bg-leaf-ink' : 'bg-fig')} style={{ width: `${share}%` }} />
      </div>
    </div>
  )
}

function Accounts() {
  const [state, retry] = useLoad(loadConnections)
  return (
    <Panel title="Accounts"
      actions={<Link to="/settings/connections" className={buttonVariants({ variant: 'ghost', size: 'sm' })}>Manage<ArrowRight aria-hidden="true" /></Link>}>
      {state.kind === 'loading' && <div className="h-16 animate-pulse rounded-md bg-muted/60" aria-hidden="true" />}
      {state.kind === 'failed' && (
        <div className="space-y-3 text-sm text-muted-foreground">
          <p>Couldn't check your accounts.</p>
          <Button variant="outline" size="sm" onClick={retry}>Try again</Button>
        </div>
      )}
      {state.kind === 'ready' && (
        <ul className="-my-1 divide-y">
          {PLATFORMS.map(p => {
            const c = state.data[p]
            const linked = c.status === 'connected'
            return (
              <li key={p} className="flex items-center gap-3 py-2.5">
                <PlatformIcon platform={p} className="size-6" />
                <span className="min-w-0 flex-1 truncate text-sm">
                  {linked && c.handle ? (p === 'instagram' ? `@${c.handle}` : c.handle) : PLATFORM_NAME[p]}
                </span>
                {linked
                  ? <Pill tone="good"><CircleCheck aria-hidden="true" />Linked</Pill>
                  : <Pill tone={c.status === 'error' ? 'problem' : 'attention'}>{c.status === 'error' ? 'Needs attention' : 'Not linked'}</Pill>}
              </li>
            )
          })}
        </ul>
      )}
    </Panel>
  )
}
