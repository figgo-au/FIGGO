import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Calculator, RotateCcw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { brand } from '@/config/brand'
import { EMPTY, EXAMPLE, lossFigures, type LossInputs } from '@/lib/lossCalculator'
import { cn } from '@/lib/utils'

// The public "loss calculator": what unanswered calls and messages cost a business, from
// the visitor's own numbers only, with the sum shown. It starts empty; example figures go
// in only when asked for, and say they're made up.

const aud = (n: number | null, cents = false) =>
  n == null ? '—' : n.toLocaleString('en-AU', { style: 'currency', currency: 'AUD', minimumFractionDigits: cents && n % 1 ? 2 : 0, maximumFractionDigits: cents ? 2 : 0 })
const count = (n: number | null) => (n == null ? '—' : (+n.toFixed(1)).toLocaleString('en-AU'))

export function LossCalculatorPage() {
  const [f, setF] = useState<LossInputs>(EMPTY)
  const [example, setExample] = useState(false)
  const r = lossFigures(f)
  const field = (k: keyof LossInputs, label: string, hint: string, opts: { prefix?: string; suffix?: string } = {}) => (
    <div className="space-y-1.5">
      <Label htmlFor={`lc-${k}`}>{label}</Label>
      <div className="relative">
        {opts.prefix && <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground">{opts.prefix}</span>}
        <Input id={`lc-${k}`} inputMode="decimal" value={f[k]} onChange={e => { setF(p => ({ ...p, [k]: e.target.value })); setExample(false) }}
          className={cn(opts.prefix && 'pl-7', opts.suffix && 'pr-14')} />
        {opts.suffix && <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">{opts.suffix}</span>}
      </div>
      <p className="text-xs text-muted-foreground">{hint}</p>
    </div>
  )

  return (
    <>
      <section className="bg-night text-night-ink">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 sm:py-20">
          <p className="inline-flex items-center gap-2 text-sm text-night-muted"><Calculator className="size-4" aria-hidden />Loss calculator</p>
          <h1 className="mt-4 max-w-3xl text-balance text-4xl font-semibold tracking-[-0.035em] sm:text-5xl">What are missed enquiries costing you?</h1>
          <p className="mt-5 max-w-2xl text-pretty text-lg leading-relaxed text-night-muted">
            Put in your own numbers and see the sum. There are no industry averages in here, so the answer is only as good as the figures you enter.
          </p>
        </div>
      </section>

      <section className="bg-background">
        <div className="mx-auto grid max-w-6xl items-start gap-8 px-4 py-12 sm:px-6 lg:grid-cols-[minmax(0,1fr)_24rem] lg:py-16">
          <div className="space-y-6">
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" size="sm" onClick={() => { setF(EXAMPLE); setExample(true) }}>Try example numbers</Button>
              <Button variant="ghost" size="sm" onClick={() => { setF(EMPTY); setExample(false) }}><RotateCcw />Clear</Button>
              {example && <p className="text-xs text-muted-foreground">Example numbers for a made-up business, not averages. Replace them with yours.</p>}
            </div>

            <fieldset className="rounded-xl border bg-card p-5 sm:p-6">
              <legend className="float-left mb-4 w-full text-sm font-semibold">Enquiries you miss in a typical week</legend>
              <div className="clear-both grid gap-4 sm:grid-cols-2">
                {field('missedCalls', 'Missed calls', 'Rang out, went to voicemail, or came after hours.', { suffix: 'a week' })}
                {field('missedMessages', 'Unanswered messages', 'DMs and web enquiries no one got to that day.', { suffix: 'a week' })}
              </div>
            </fieldset>

            <fieldset className="rounded-xl border bg-card p-5 sm:p-6">
              <legend className="float-left mb-4 w-full text-sm font-semibold">Your business</legend>
              <div className="clear-both grid gap-4 sm:grid-cols-3">
                {field('closeRate', 'Close rate', 'Of the enquiries you answer, the share that become customers.', { suffix: '%' })}
                {field('jobValue', 'Average job or sale', 'What one customer is worth to you.', { prefix: '$' })}
                {field('weeks', 'Weeks you trade', 'In a year.', { suffix: 'a year' })}
              </div>
            </fieldset>

            <fieldset className="rounded-xl border bg-card p-5 sm:p-6">
              <legend className="float-left mb-4 w-full text-sm font-semibold">Compare the cost of answering them <span className="font-normal text-muted-foreground">(optional)</span></legend>
              <div className="clear-both grid gap-4 sm:grid-cols-3">
                {field('staffRate', 'A person to answer', 'Their hourly cost to you.', { prefix: '$', suffix: 'an hour' })}
                {field('staffHours', 'Hours of cover', 'To catch the calls you miss.', { suffix: 'a week' })}
                {field('planMonthly', `${brand.name} plan`, 'From the quote you were given.', { prefix: '$', suffix: 'a month' })}
              </div>
            </fieldset>
          </div>

          <aside className="space-y-4 lg:sticky lg:top-24" aria-live="polite">
            <div className="rounded-xl border bg-card p-5 sm:p-6">
              <p className="text-sm text-muted-foreground">Revenue at stake</p>
              <p className="mt-1 text-4xl font-semibold tabular-nums tracking-tight">{aud(r.atStakeYear)}<span className="text-base font-normal text-muted-foreground"> a year</span></p>
              <p className="mt-1 text-sm text-muted-foreground">{r.atStakeMonth != null ? `About ${aud(r.atStakeMonth)} a month` : 'Fill in the enquiries, your close rate and job value'}</p>
              <dl className="mt-5 space-y-2 border-t pt-4 text-sm">
                <Line label="Missed enquiries a year" value={count(r.missedPerYear)} sum={r.missedPerYear != null ? `${count(r.missedPerWeek)} a week × ${f.weeks} weeks` : undefined} />
                <Line label="Customers they could have been" value={count(r.customersPerYear)} sum={r.customersPerYear != null ? `× ${f.closeRate}%` : undefined} />
                <Line label="Revenue at stake" value={aud(r.atStakeYear)} sum={r.atStakeYear != null ? `× ${aud(Number(f.jobValue.replace(/[$,\s]/g, '')), true)}` : undefined} strong />
              </dl>
            </div>

            <div className="rounded-xl border bg-card p-5 sm:p-6">
              <p className="text-sm font-semibold">Answering them</p>
              <dl className="mt-3 space-y-2 text-sm">
                <Line label="A person, a year" value={aud(r.staffYear)} />
                <Line label="Left over after their cost" value={aud(r.netStaff)} />
                <Line label={`${brand.name}, a year`} value={aud(r.planYear)} />
                <Line label={`Left over after ${brand.name}`} value={aud(r.netPlan)} strong />
              </dl>
              <p className="mt-3 text-xs text-muted-foreground">Fill in the optional costs to compare. A dash means a figure isn’t entered.</p>
            </div>

            <p className="text-xs leading-relaxed text-muted-foreground">
              This is what’s at stake if every missed enquiry were answered: a ceiling, not a promise.
              Not every caller would have gone ahead, which is what your close rate is for.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button render={<Link to="/signup" />} nativeButton={false}>Answer every enquiry<ArrowRight /></Button>
              <Button variant="outline" render={<Link to="/#how-it-works" />} nativeButton={false}>How it works</Button>
            </div>
          </aside>
        </div>
      </section>
    </>
  )
}

function Line({ label, value, sum, strong }: { label: string; value: string; sum?: string; strong?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-muted-foreground">{label}{sum && <span className="block text-[11px] text-muted-foreground/80">{sum}</span>}</dt>
      <dd className={cn('shrink-0 tabular-nums', strong && 'font-semibold')}>{value}</dd>
    </div>
  )
}
