import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Info } from 'lucide-react'
import { Panel } from '@/components/app/page'
import { Problem } from '@/components/insights/InsightsFrame'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { PostPicture } from '@/components/insights/PostPreview'
import { useInsights } from '@/components/insights/useInsights'
import { ViewToggle, ViewsChart } from '@/components/insights/ViewsChart'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import {
  PLATFORM_LABEL, fetchPlatform, formatDate, hasPosts, postView,
  type PlatformCard, type Platform, type PlatformDetail,
} from '@/lib/insights'
import { hasViews, topPosts, trendTitle, viewsOverTime } from '@/lib/postTrends'
import { withPeriod } from '@/lib/period'
import { cn } from '@/lib/utils'

// Under the platform cards: one platform's posts over the period, a views chart and the top
// posts. Worked out from the posts the server sends for that platform
// (/api/insights/{platform}), which reuses the numbers it fetched for the dashboard, so
// opening this asks the platforms for nothing more. One platform at a time, never added up.
export function PostsOverview({ cards, query }: { cards: PlatformCard[]; query: string }) {
  const platforms = cards.filter(hasPosts).map(card => card.platform)
  const [chosen, setChosen] = useState<Platform | null>(null)
  if (!platforms.length) return null
  // A period with no posts on the chosen platform falls back to one that has some.
  const platform = chosen && platforms.includes(chosen) ? chosen : platforms[0]

  return (
    <section aria-labelledby="posts-overview-heading" className="mt-8">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 id="posts-overview-heading" className="text-lg font-semibold">Your posts in this period</h2>
        {platforms.length > 1 && (
          <div role="group" aria-label="Which platform's posts" className="inline-flex gap-1 rounded-lg bg-muted p-1">
            {platforms.map(p => (
              <button key={p} type="button" aria-pressed={p === platform} onClick={() => setChosen(p)}
                className={cn('inline-flex min-h-8 items-center gap-2 rounded-md px-3 text-sm font-medium transition-colors pointer-coarse:min-h-10',
                  'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
                  p === platform ? 'bg-card text-foreground shadow-soft' : 'text-muted-foreground hover:text-foreground')}>
                <PlatformIcon platform={p} className="size-5" />{PLATFORM_LABEL[p]}
              </button>
            ))}
          </div>
        )}
      </div>
      {/* Keyed by platform and period: switching starts that platform's load afresh. */}
      <Overview key={`${platform}${query}`} platform={platform} query={query} />
    </section>
  )
}

function Overview({ platform, query }: { platform: Platform; query: string }) {
  const fetcher = useCallback((signal?: AbortSignal) => fetchPlatform(platform, query, signal), [platform, query])
  const [state, retry] = useInsights(fetcher)

  if (state.kind === 'loading') {
    return (
      <div role="status" aria-label={`Loading ${PLATFORM_LABEL[platform]} posts`} className="space-y-6">
        <div className="h-72 animate-pulse rounded-lg border bg-card" />
        <div className="h-56 animate-pulse rounded-lg border bg-card" />
      </div>
    )
  }
  if (state.kind === 'problem') return <Problem problem={state.problem} onRetry={retry} />
  return <Ready detail={state.data} query={query} />
}

function Ready({ detail, query }: { detail: PlatformDetail; query: string }) {
  const [asTable, setAsTable] = useState(false)
  const name = PLATFORM_LABEL[detail.platform]
  const trend = viewsOverTime(detail.posts, detail.period)
  const counting = trend.buckets.reduce((n, b) => n + b.counting, 0)
  // Days or weeks whose counted posts include one with no views number: shown as —.
  const unreported = trend.buckets.filter(b => b.views === null && b.posts > b.counting).length
  const top = topPosts(detail.posts)
  const title = trendTitle(detail.platform, trend.unit)
  const notes = [
    counting > 0 && `${counting.toLocaleString('en-AU')} ${counting === 1 ? 'post is' : 'posts are'} still being counted, so ${counting === 1 ? 'its' : 'their'} views aren't in the chart yet.`,
    unreported > 0 && `In ${unreported.toLocaleString('en-AU')} ${unreported === 1 ? trend.unit : `${trend.unit}s`}, ${name} didn't report the views of a post, so that ${trend.unit}'s total is unknown.`,
    (counting > 0 || unreported > 0) && `A dashed box marks a ${trend.unit} whose views aren't known yet.`,
    trend.undated > 0 && `${trend.undated.toLocaleString('en-AU')} ${trend.undated === 1 ? 'post has' : 'posts have'} no date from ${name}, so ${trend.undated === 1 ? "it isn't" : "they aren't"} in the chart.`,
    detail.truncated && `Only your latest ${name} posts are included, so earlier ${trend.unit}s may be missing some.`,
  ].filter((n): n is string => !!n)

  return (
    <div className="space-y-6">
      <Panel title={title}
        description={`All the views each ${trend.unit}'s posts have had so far, by the ${trend.unit} they went up. Posts made through FIGGO and elsewhere together.`}
        actions={hasViews(trend) ? <ViewToggle asTable={asTable} onChange={setAsTable} /> : undefined}>
        {hasViews(trend)
          ? <ViewsChart trend={trend} asTable={asTable} label={`${title}, ${trend.buckets.length} ${trend.unit}s`} />
          : <p className="rounded-md bg-muted px-4 py-3 text-sm text-muted-foreground">
              No views to show yet: {name} hasn't finished counting the posts in this period.
            </p>}
        {notes.length > 0 && (
          <ul className="mt-4 space-y-1.5 text-sm text-muted-foreground">
            {notes.map(note => (
              <li key={note} className="flex items-start gap-1.5"><Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />{note}</li>
            ))}
          </ul>
        )}
      </Panel>

      <Panel title={`Top ${name} posts`}
        description="Ranked by views. Posts still being counted join once they're counted."
        actions={
          <Link to={withPeriod(`/insights/${detail.platform}`, query)} className={buttonVariants({ variant: 'outline', size: 'sm' })}>
            See every post <ArrowRight aria-hidden="true" />
          </Link>
        }>
        {top.length
          ? <TopPosts detail={detail} posts={top} />
          : <p className="rounded-md bg-muted px-4 py-3 text-sm text-muted-foreground">No counted posts to rank yet.</p>}
      </Panel>
    </div>
  )
}

function TopPosts({ detail, posts }: { detail: PlatformDetail; posts: PlatformDetail['posts'] }) {
  const platform = detail.platform
  const columns = postView(platform, posts[0]).rows.map(row => ({ key: row.key, label: row.label }))
  return (
    <div className="-mx-4 overflow-x-auto sm:-mx-5">
      <table className="w-full text-sm">
        <caption className="sr-only">Top {PLATFORM_LABEL[platform]} posts, by views</caption>
        <thead>
          <tr className="border-b text-left text-xs text-muted-foreground">
            <th scope="col" className="py-2 pr-3 pl-4 font-medium sm:pl-5">Post</th>
            <th scope="col" className="hidden px-3 py-2 font-medium md:table-cell">Made</th>
            <th scope="col" className="hidden px-3 py-2 font-medium sm:table-cell">Posted</th>
            {columns.map(col => (
              <th key={col.key} scope="col"
                className={cn('px-3 py-2 text-right font-medium last:pr-4 sm:last:pr-5', col.key !== 'views' && 'hidden lg:table-cell')}>
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {posts.map(post => {
            const view = postView(platform, post)
            return (
              <tr key={post.post_id} className="border-b last:border-0">
                <td className="py-2.5 pr-3 pl-4 sm:pl-5">
                  <div className="flex min-w-48 items-center gap-3">
                    <PostPicture post={post} platform={platform} className="size-10 rounded-md" />
                    <span className="min-w-0">
                      {view.url
                        ? <a href={view.url} target="_blank" rel="noopener noreferrer"
                            className="line-clamp-2 rounded-sm underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
                            {view.caption}<span className="sr-only"> (opens {PLATFORM_LABEL[platform]} in a new tab)</span>
                          </a>
                        : <span className={cn('line-clamp-2', !post.caption && 'text-muted-foreground italic')}>{view.caption}</span>}
                    </span>
                  </div>
                </td>
                <td className="hidden px-3 py-2.5 md:table-cell">
                  <Pill tone={post.origin === 'figgo' ? 'good' : 'neutral'}>{post.origin === 'figgo' ? 'FIGGO' : 'Elsewhere'}</Pill>
                </td>
                <td className="hidden px-3 py-2.5 whitespace-nowrap text-muted-foreground sm:table-cell">
                  {formatDate(post.published_at) ?? '—'}
                </td>
                {view.rows.map(row => (
                  <td key={row.key} className={cn('px-3 py-2.5 text-right last:pr-4 sm:last:pr-5', row.key !== 'views' && 'hidden lg:table-cell')}>
                    {row.value}
                  </td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
