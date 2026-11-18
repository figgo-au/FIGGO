import { useCallback, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Clock, ExternalLink, Hourglass, TriangleAlert } from 'lucide-react'
import { GroupSwitch } from '@/components/insights/GroupSwitch'
import { InsightsFrame, Loading, Problem } from '@/components/insights/InsightsFrame'
import { PeriodPicker } from '@/components/insights/PeriodPicker'
import { ChoosePeriod } from '@/components/insights/PlatformCard'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { PostPicture } from '@/components/insights/PostPreview'
import { useInsights } from '@/components/insights/useInsights'
import {
  PLATFORM_LABEL, cardStatus, fetchPlatform, freshnessLine, groupLine, isPlatform, noPostsLine,
  periodLabel, postView, postsIn, type GroupName, type Platform, type PlatformDetail, type Post,
} from '@/lib/insights'
import { PERIOD_NOTE, choiceFrom, focusPeriodPicker, periodQuery, searchFor, withPeriod, type Choice } from '@/lib/period'
import { cn } from '@/lib/utils'
import { NotFoundPage } from '@/pages/NotFoundPage'

// One platform's posts, each with its own numbers (FIGG-25). /insights/instagram and
// /insights/facebook; any other platform is "page not found". For the period in the address,
// the same as the dashboard's (FIGG-29).
export function PlatformPostsPage() {
  const { platform } = useParams()
  if (!isPlatform(platform)) return <NotFoundPage />
  // Keyed by platform: moving from one platform's page to the other starts afresh.
  return <InsightsFrame><Posts key={platform} platform={platform} /></InsightsFrame>
}

function Posts({ platform }: { platform: Platform }) {
  const [params, setParams] = useSearchParams()
  const query = periodQuery(params)
  const fetcher = useCallback((signal?: AbortSignal) => fetchPlatform(platform, query, signal), [platform, query])
  const [state, retry, updating] = useInsights(fetcher)
  const name = PLATFORM_LABEL[platform]
  const choose = (choice: Choice | null) => setParams(searchFor(choice))

  return (
    <>
      <Link to={withPeriod('/insights', query)}
        className="inline-flex items-center gap-1.5 rounded-md text-sm font-medium text-muted-foreground hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
        <ArrowLeft className="size-4" aria-hidden="true" /> All insights
      </Link>
      <div className="mt-6 flex items-center gap-3">
        <PlatformIcon platform={platform} className="size-10" />
        <h1 className="font-display text-4xl leading-tight font-bold tracking-tight">{name} posts</h1>
      </div>
      <p className="mt-3 max-w-2xl text-[17px] leading-relaxed text-muted-foreground">
        {state.kind === 'ready' && periodLabel(state.data.period) && <><span className="font-medium text-foreground">{periodLabel(state.data.period)}.</span>{' '}</>}
        {PERIOD_NOTE} Each post's own numbers, reach included. A post {name} hasn't finished counting says so instead of showing numbers.
      </p>

      {state.kind === 'ready' && (
        <div className="mt-6">
          <PeriodPicker period={state.data.period} choice={choiceFrom(params)} onChoose={choose} updating={updating} />
        </div>
      )}

      <div className="mt-8" aria-live="polite" aria-busy={state.kind === 'loading' || updating}>
        {state.kind === 'loading' && <Loading cards={2} />}
        {state.kind === 'problem' && <Problem problem={state.problem} onRetry={retry} onResetPeriod={() => choose(null)} />}
        {state.kind === 'ready' && <PostList detail={state.data} />}
      </div>
    </>
  )
}

function PostList({ detail }: { detail: PlatformDetail }) {
  const [group, setGroup] = useState<GroupName>('all')
  const status = cardStatus(detail)
  const freshness = freshnessLine(detail)
  const posts = postsIn(detail.posts, group)
  const name = PLATFORM_LABEL[detail.platform]

  return (
    <>
      {freshness && (
        <p className={cn('flex items-start gap-1.5 text-sm', detail.stale_since ? 'text-fig' : 'text-muted-foreground')}>
          {detail.stale_since
            ? <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            : <Clock className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}
          {freshness}
        </p>
      )}
      {status && (
        <div className="mt-4 max-w-2xl rounded-2xl bg-card px-4 py-3.5">
          <p className="text-[15px] leading-relaxed">{status}</p>
          {detail.state === 'no_posts' && <ChoosePeriod onClick={focusPeriodPicker} />}
        </div>
      )}

      {detail.posts.length > 0 && (
        <div className="mt-6">
          <div className="max-w-xl">
            <GroupSwitch value={group} onChange={setGroup} label={`Which ${name} posts`} />
          </div>
          <p className="mt-4 text-sm text-muted-foreground">
            {posts.length ? groupLine(detail.groups[group]) : noPostsLine(detail.platform, group)}
          </p>
          <ol className="mt-4 space-y-4">
            {posts.map(post => <PostRow key={post.post_id} platform={detail.platform} post={post} />)}
          </ol>
        </div>
      )}
    </>
  )
}

function PostRow({ platform, post }: { platform: Platform; post: Post }) {
  const view = postView(platform, post)
  return (
    <li className="rounded-3xl border bg-card p-5 shadow-[0_1px_2px_rgb(14_77_60/0.05),0_12px_32px_-18px_rgb(14_77_60/0.22)] sm:p-6">
      <div className="flex items-start gap-4">
      <PostPicture post={post} platform={platform} className="size-20 sm:size-24" />
      <div className="min-w-0 flex-1">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <time dateTime={post.published_at ?? undefined} className="font-medium">{view.when}</time>
        <span className="text-muted-foreground">· {view.kind}</span>
        <span className={cn('rounded-full px-2.5 py-0.5 text-xs font-medium',
          post.origin === 'figgo' ? 'bg-leaf-soft text-leaf-ink' : 'bg-fig-soft/70 text-fig')}>
          {view.origin}
        </span>
        {view.status && (
          <span className="inline-flex items-center gap-1 rounded-full bg-muted px-2.5 py-0.5 text-xs font-medium text-muted-foreground">
            <Hourglass className="size-3" aria-hidden="true" /> {view.status}
          </span>
        )}
      </div>
      <p className={cn('mt-2 line-clamp-2 leading-relaxed', !post.caption && 'text-muted-foreground italic')}>{view.caption}</p>
      {view.url && (
        <a href={view.url} target="_blank" rel="noopener noreferrer"
          className="mt-2 inline-flex items-center gap-1.5 rounded-sm text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
          View on {PLATFORM_LABEL[platform]} <ExternalLink className="size-3.5" aria-hidden="true" />
          <span className="sr-only">(opens in a new tab)</span>
        </a>
      )}
      </div>
      </div>
      {view.rows.length > 0 && (
        <dl className="mt-4 grid grid-cols-3 gap-2 sm:grid-cols-6">
          {view.rows.map(row => (
            <div key={row.key} className="rounded-2xl bg-background px-3 py-2.5">
              <dt className="text-xs text-muted-foreground">{row.label}</dt>
              <dd className="font-display text-xl font-semibold">{row.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </li>
  )
}
