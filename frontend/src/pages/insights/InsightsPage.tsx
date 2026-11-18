import { useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'
import { MessageCircle } from 'lucide-react'
import { InsightsFrame, Loading, Problem } from '@/components/insights/InsightsFrame'
import { PeriodPicker } from '@/components/insights/PeriodPicker'
import { PlatformCard } from '@/components/insights/PlatformCard'
import { useInsights } from '@/components/insights/useInsights'
import { fetchDashboard, periodLabel } from '@/lib/insights'
import { PERIOD_NOTE, choiceFrom, focusPeriodPicker, periodQuery, searchFor, type Choice } from '@/lib/period'

// The insights dashboard (FIGG-25): one card per platform, and enquiries, for the period in
// the address (FIGG-29: ?range=7d, or ?from=...&to=...; none is the last 30 days).
export function InsightsPage() {
  const [params, setParams] = useSearchParams()
  const query = periodQuery(params)
  const fetcher = useCallback((signal?: AbortSignal) => fetchDashboard(query, signal), [query])
  const [state, retry, updating] = useInsights(fetcher)
  const choose = (choice: Choice | null) => setParams(searchFor(choice))

  return (
    <InsightsFrame>
      <p className="text-xs font-semibold tracking-[0.2em] text-muted-foreground uppercase">Insights</p>
      <h1 className="mt-2 font-display text-4xl leading-[1.1] font-bold tracking-tight sm:text-5xl">
        Your posts, <span className="text-leaf-ink">figured</span> <span className="text-fig">out.</span>
      </h1>
      <p className="mt-4 max-w-2xl text-[17px] leading-relaxed text-muted-foreground">
        {state.kind === 'ready' && periodLabel(state.data.period) && <><span className="font-medium text-foreground">{periodLabel(state.data.period)}.</span>{' '}</>}
        {PERIOD_NOTE} Each platform is counted on its own. A number the platform hasn't reported shows as —, never 0.
      </p>

      {state.kind === 'ready' && (
        <div className="mt-6">
          <PeriodPicker period={state.data.period} choice={choiceFrom(params)} onChoose={choose} updating={updating} />
        </div>
      )}

      <div className="mt-8" aria-live="polite" aria-busy={state.kind === 'loading' || updating}>
        {state.kind === 'loading' && <Loading />}
        {state.kind === 'problem' && <Problem problem={state.problem} onRetry={retry} onResetPeriod={() => choose(null)} />}
        {state.kind === 'ready' && (
          <>
            <div className="grid gap-6 lg:grid-cols-2">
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
    </InsightsFrame>
  )
}
