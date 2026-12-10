import { useCallback } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Inbox, Link2 } from 'lucide-react'
import { EmptyState, PageHeader } from '@/components/app/page'
import { Loading, Problem } from '@/components/insights/InsightsFrame'
import { PeriodPicker } from '@/components/insights/PeriodPicker'
import { PlatformCard } from '@/components/insights/PlatformCard'
import { PostsOverview } from '@/components/insights/PostsOverview'
import { useInsights } from '@/components/insights/useInsights'
import { buttonVariants } from '@/components/ui/button-variants'
import { fetchDashboard, nothingLinked, periodLabel } from '@/lib/insights'
import { PERIOD_NOTE, choiceFrom, focusPeriodPicker, periodQuery, searchFor, type Choice } from '@/lib/period'

// The insights dashboard (FIGG-25): one card per platform, and enquiries, for the period in
// the address (FIGG-29: ?range=7d, or ?from=...&to=...; none is the last 30 days). The
// business's own linked accounts only (M8); with none linked, it says how to link one. Under
// the cards, one platform's posts over the period: a views chart and the top posts.
// FIGGO Pro layout, 9 Dec 2026.
export function InsightsPage() {
  const [params, setParams] = useSearchParams()
  const query = periodQuery(params)
  const fetcher = useCallback((signal?: AbortSignal) => fetchDashboard(query, signal), [query])
  const [state, retry, updating] = useInsights(fetcher)
  const choose = (choice: Choice | null) => setParams(searchFor(choice))

  return (
    <>
      <PageHeader eyebrow="Results" title="Insights"
        description={<>
          {state.kind === 'ready' && !nothingLinked(state.data) && periodLabel(state.data.period) && <><span className="font-medium text-foreground">{periodLabel(state.data.period)}.</span>{' '}</>}
          {PERIOD_NOTE} Each platform is counted on its own. A number the platform hasn't reported shows as —, never 0.
        </>} />

      {state.kind === 'ready' && !nothingLinked(state.data) && (
        <div className="mb-6">
          <PeriodPicker period={state.data.period} choice={choiceFrom(params)} onChoose={choose} updating={updating} />
        </div>
      )}

      <div aria-live="polite" aria-busy={state.kind === 'loading' || updating}>
        {state.kind === 'loading' && <Loading />}
        {state.kind === 'problem' && <Problem problem={state.problem} onRetry={retry} onResetPeriod={() => choose(null)} />}
        {state.kind === 'ready' && nothingLinked(state.data) && (
          <EmptyState icon={Link2} title="Link an account to see your numbers"
            action={<Link to="/settings/connections" className={buttonVariants()}><Link2 aria-hidden="true" />Go to Connections</Link>}>
            Link your Instagram or Facebook Page, and how your posts do shows here: views, likes,
            comments and more, straight from the platform.
          </EmptyState>
        )}
        {state.kind === 'ready' && !nothingLinked(state.data) && (
          <>
            <div className="grid items-start gap-6 lg:grid-cols-2">
              {state.data.platforms.map(card => (
                <PlatformCard key={card.platform} card={card} period={state.data.period} search={query}
                  onChoosePeriod={focusPeriodPicker} />
              ))}
            </div>
            <section aria-labelledby="enquiries-heading"
              className="mt-6 flex items-start gap-3 rounded-lg border border-dashed border-input px-4 py-3 text-sm">
              <Inbox className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
              <div className="text-muted-foreground">
                <h2 id="enquiries-heading" className="inline font-semibold text-foreground">Enquiries. </h2>
                <span>{state.data.enquiries.message}</span>
              </div>
            </section>
            <PostsOverview cards={state.data.platforms} query={query} />
          </>
        )}
      </div>
    </>
  )
}
