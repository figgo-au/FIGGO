import { useCallback } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Link2, MessageCircle } from 'lucide-react'
import { EmptyState, PageHeader } from '@/components/app/page'
import { Loading, Problem } from '@/components/insights/InsightsFrame'
import { PeriodPicker } from '@/components/insights/PeriodPicker'
import { PlatformCard } from '@/components/insights/PlatformCard'
import { useInsights } from '@/components/insights/useInsights'
import { buttonVariants } from '@/components/ui/button-variants'
import { fetchDashboard, nothingLinked, periodLabel } from '@/lib/insights'
import { PERIOD_NOTE, choiceFrom, focusPeriodPicker, periodQuery, searchFor, type Choice } from '@/lib/period'

// The insights dashboard (FIGG-25): one card per platform, and enquiries, for the period in
// the address (FIGG-29: ?range=7d, or ?from=...&to=...; none is the last 30 days). The
// business's own linked accounts only (M8); with none linked, it says how to link one.
export function InsightsPage() {
  const [params, setParams] = useSearchParams()
  const query = periodQuery(params)
  const fetcher = useCallback((signal?: AbortSignal) => fetchDashboard(query, signal), [query])
  const [state, retry, updating] = useInsights(fetcher)
  const choose = (choice: Choice | null) => setParams(searchFor(choice))

  return (
    <>
      <PageHeader eyebrow="Insights"
        title={<>Your posts, <span className="text-leaf-ink">figured</span> <span className="text-fig">out.</span></>}
        description={<>
          {state.kind === 'ready' && !nothingLinked(state.data) && periodLabel(state.data.period) && <><span className="font-medium text-foreground">{periodLabel(state.data.period)}.</span>{' '}</>}
          {PERIOD_NOTE} Each platform is counted on its own. A number the platform hasn't reported shows as —, never 0.
        </>} />

      {state.kind === 'ready' && !nothingLinked(state.data) && (
        <div className="mb-8">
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
            <div className="grid gap-6 xl:grid-cols-2">
              {state.data.platforms.map(card => (
                <PlatformCard key={card.platform} card={card} period={state.data.period} search={query}
                  onChoosePeriod={focusPeriodPicker} />
              ))}
            </div>
            <section aria-labelledby="enquiries-heading"
              className="mt-6 flex items-start gap-4 rounded-3xl bg-leaf-soft p-5 sm:p-7">
              <span className="grid size-10 shrink-0 place-items-center rounded-full bg-card text-leaf-ink">
                <MessageCircle className="size-5" aria-hidden="true" />
              </span>
              <div>
                <h2 id="enquiries-heading" className="font-display text-lg font-semibold">Enquiries</h2>
                <p className="mt-1 text-muted-foreground">{state.data.enquiries.message}</p>
              </div>
            </section>
          </>
        )}
      </div>
    </>
  )
}
