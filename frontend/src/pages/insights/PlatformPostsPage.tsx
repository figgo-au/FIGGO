import { useCallback, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Clock, ExternalLink, Hourglass, SearchX, TriangleAlert } from 'lucide-react'
import { BackLink, EmptyState } from '@/components/app/page'
import { GroupSwitch } from '@/components/insights/GroupSwitch'
import { LinkAccount, Loading, Problem } from '@/components/insights/InsightsFrame'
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
import { Pill } from '@/components/ui/pill'
import { buttonVariants } from '@/components/ui/button-variants'
import { cn } from '@/lib/utils'

// One platform's posts, each with its own numbers (FIGG-25). /insights/instagram and
// /insights/facebook; any other platform is "page not found". For the period in the address,
// the same as the dashboard's (FIGG-29).
export function PlatformPostsPage() {
  const { platform } = useParams()
  // Inside the app frame, so "not found" is said here rather than with the full-page 404.
  if (!isPlatform(platform)) {
    return (
      <EmptyState icon={SearchX} title="There's no insights page for that"
        action={<Link to="/insights" className={buttonVariants({ variant: 'outline' })}><ArrowLeft aria-hidden="true" />Back to Insights</Link>}>
        Insights cover Instagram and Facebook so far.
      </EmptyState>
    )
  }
  // Keyed by platform: moving from one platform's page to the other starts afresh.
  return <Posts key={platform} platform={platform} />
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
      <BackLink to={withPeriod('/insights', query)}>All insights</BackLink>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <PlatformIcon platform={platform} className="size-10" />
          <h1 className="text-3xl leading-tight font-bold sm:text-4xl">{name} posts</h1>
        </div>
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
        <div className="mt-4 max-w-2xl rounded-2xl border bg-card px-4 py-3.5">
          <p className="text-[15px] leading-relaxed">{status}</p>
          {detail.state === 'no_posts' && <ChoosePeriod onClick={focusPeriodPicker} />}
          {detail.state === 'not_connected' && <LinkAccount />}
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
    <li className="rounded-3xl border bg-card p-5 shadow-soft sm:p-6">
      <div className="flex items-start gap-4">
      <PostPicture post={post} platform={platform} className="size-20 sm:size-24" />
      <div className="min-w-0 flex-1">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <time dateTime={post.published_at ?? undefined} className="font-medium">{view.when}</time>
        <span className="text-muted-foreground">· {view.kind}</span>
        <Pill tone={post.origin === 'figgo' ? 'good' : 'attention'}>{view.origin}</Pill>
        {view.status && <Pill><Hourglass aria-hidden="true" /> {view.status}</Pill>}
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
        // Columns by the room the card has (a container query), not the screen.
        <div className="@container mt-4">
          <dl className="grid grid-cols-2 gap-2 @[20rem]:grid-cols-3 @[42rem]:grid-cols-6">
            {view.rows.map(row => (
              <div key={row.key} className="rounded-2xl bg-background px-3 py-2.5">
                <dt className="text-xs text-muted-foreground">{row.label}</dt>
                <dd className="font-display text-xl font-semibold">{row.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </li>
  )
}
