import { useState, type ReactNode } from 'react'
import { RotateCcw } from 'lucide-react'
import { buttonVariants } from '@/components/ui/button-variants'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { brand } from '@/config/brand'
import { EMPTY, EXAMPLE, lossFigures, num, type LossInputs } from '@/lib/lossCalculator'
import { cn } from '@/lib/utils'

// The Loss Calculator (its page is pages/landing/LossCalculatorPage.tsx; the sums and their
// rules are lib/lossCalculator.ts). After the old branch's calculator page: fields on the
// left, the answer on the right with the sum under every line, "Try example numbers" for a
// made-up business, and a dash for anything not entered. It starts empty.
//
// All money is Australian dollars, shown as en-AU currency (Kalam, 9 Dec 2026: every money
// figure FIGGO shows is AUD). The sum under each line is written from the numbers as read,
// never the text as typed, so "$45" typed into a field that already shows "$" reads "$45",
// not "$$45".

const aud = (n: number | null) => (n == null ? '—' : n.toLocaleString('en-AU', { style: 'currency', currency: 'AUD', maximumFractionDigits: 0 }))
// The figures in a sum, as typed amounts: cents only when there are some ($45, $45.50).
const audExact = (n: number) => n.toLocaleString('en-AU', { style: 'currency', currency: 'AUD', minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 })
const hrs = (n: number | null) => (n == null ? '—' : `${n.toLocaleString('en-AU')} h`)
const figure = (n: number) => n.toLocaleString('en-AU', { maximumFractionDigits: 2 })
// Buttons on the public pages have the "FIGGO Pro" corners, not the app's pills (index.css).
const btn = (variant: 'outline' | 'ghost') => buttonVariants({ variant, size: 'sm', className: 'rounded-md' })

export function LossCalculator() {
  const [f, setF] = useState<LossInputs>(EMPTY)
  const [example, setExample] = useState(false)
  const r = lossFigures(f)
  const set = (k: keyof LossInputs) => (v: string) => { setF(p => ({ ...p, [k]: v })); setExample(false) }
  // The inputs as read, for the sums under the lines (each is shown only when its result is).
  const hoursWeek = num(f.hoursWeek) ?? 0, weeks = num(f.weeks) ?? 0, rate = num(f.hourValue) ?? 0
  const outside = num(f.outsideMonth) ?? 0, still = num(f.stillHoursWeek) ?? 0

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_23rem]">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={btn('outline')} onClick={() => { setF(EXAMPLE); setExample(true) }}>Try example numbers</button>
          <button type="button" className={btn('ghost')} onClick={() => { setF(EMPTY); setExample(false) }}>
            <RotateCcw aria-hidden="true" />Clear
          </button>
          {example && <p className="text-xs text-muted-foreground">Example numbers for a made-up business, not averages. Replace them with yours.</p>}
        </div>
        <Group title="Doing it yourself">
          <Field id="lc-hours" label="Hours a week" hint="Taking pictures, writing, posting." value={f.hoursWeek} onChange={set('hoursWeek')} suffix="a week" />
          <Field id="lc-rate" label="Your time is worth" hint="What an hour of yours (or staff) costs you." value={f.hourValue} onChange={set('hourValue')} prefix="$" suffix="an hour" />
          <Field id="lc-weeks" label="Weeks you post" hint="In a year." value={f.weeks} onChange={set('weeks')} suffix="a year" />
        </Group>
        <Group title="Paying for help" optional>
          <Field id="lc-outside" label="Content help" hint="Designer, photographer or agency." value={f.outsideMonth} onChange={set('outsideMonth')} prefix="$" suffix="a month" />
        </Group>
        <Group title={`With ${brand.name}`} optional>
          <Field id="lc-still" label="Hours you'd still spend" hint="Checking and approving posts. Your estimate." value={f.stillHoursWeek} onChange={set('stillHoursWeek')} suffix="a week" />
          <Field id="lc-plan" label={`${brand.name} plan`} value={f.planMonth} onChange={set('planMonth')} prefix="$" suffix="a month" />
        </Group>
      </div>

      <aside className="space-y-4 lg:sticky lg:top-24" aria-live="polite" aria-label="Your results">
        <div className="rounded-lg border bg-card p-5">
          <p className="text-sm text-muted-foreground">Content costs you</p>
          <p className="mt-1 font-display text-4xl font-semibold tracking-tight tabular-nums">
            {aud(r.todayYear)}{r.todayYear != null && <span className="font-sans text-base font-normal text-muted-foreground"> a year</span>}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            {r.todayYear == null ? 'Fill in your hours and what your time is worth.'
              : `Includes ${r.todayParts.map(p => (p === 'time' ? 'your time' : 'paid help')).join(' and ')}.`}
          </p>
          <dl className="mt-4 border-t pt-2">
            <Line label="Hours a year" value={hrs(r.hoursYear)} sum={r.hoursYear != null ? `${figure(hoursWeek)} h a week × ${figure(weeks)} weeks` : undefined} />
            <Line label="Your time" value={aud(r.timeYear)} sum={r.timeYear != null ? `${figure(hoursWeek)} h a week × ${figure(weeks)} weeks × ${audExact(rate)} an hour` : undefined} />
            <Line label="Paid help" value={aud(r.outsideYear)} sum={r.outsideYear != null ? `${audExact(outside)} a month × 12` : undefined} />
            <Line label="Together" value={aud(r.todayYear)} strong />
          </dl>
        </div>
        <div className="rounded-lg border bg-card p-5">
          <p className="text-sm font-semibold">With {brand.name}</p>
          <dl className="mt-2">
            {/* More hours with FIGGO than today is said as it is, not as negative hours back. */}
            <Line label="Hours back a year" value={r.hoursBackYear == null ? '—' : r.hoursBackYear >= 0 ? hrs(r.hoursBackYear) : `${hrs(-r.hoursBackYear)} more`}
              sum={r.hoursBackYear != null ? `${hrs(r.hoursYear)} − ${figure(still)} h a week × ${figure(weeks)} weeks` : undefined} />
            <Line label="Time you'd still spend" value={aud(r.stillTimeYear)}
              sum={r.stillTimeYear != null ? `${figure(still)} h a week × ${figure(weeks)} weeks × ${audExact(rate)} an hour` : undefined} />
            <Line label={`${brand.name}, a year`} value={aud(r.planYear)} sum={r.planYear != null ? `${audExact(num(f.planMonth) ?? 0)} a month × 12` : undefined} />
            <Line label="Difference a year" value={r.difference == null ? '—' : r.difference >= 0 ? aud(r.difference) : `${aud(-r.difference)} more`} strong />
          </dl>
          <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
            Compares your time and paid help today with {brand.name}'s plan and the time you'd still spend. A dash means a figure isn't entered. It's a comparison of your own numbers, not a promise.
          </p>
        </div>
        <p className="text-xs leading-relaxed text-muted-foreground">
          Missed calls and messages aren't counted here: {brand.name} doesn't answer enquiries yet. That part comes back when it does.
        </p>
      </aside>
    </div>
  )
}

function Group({ title, optional, children }: { title: string; optional?: boolean; children: ReactNode }) {
  return (
    <fieldset className="rounded-lg border bg-card p-5">
      <legend className="float-left mb-4 w-full text-sm font-semibold">
        {title}{optional && <span className="font-normal text-muted-foreground"> (optional)</span>}
      </legend>
      <div className="clear-both grid gap-4 sm:grid-cols-3">{children}</div>
    </fieldset>
  )
}

function Field({ id, label, hint, value, onChange, prefix, suffix }: {
  id: string; label: string; hint?: string; value: string; onChange: (v: string) => void; prefix?: string; suffix?: string
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      <div className="relative">
        {prefix && <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-sm text-muted-foreground">{prefix}</span>}
        <Input id={id} inputMode="decimal" autoComplete="off" value={value} onChange={e => onChange(e.target.value)}
          aria-describedby={hint ? `${id}-hint` : undefined} className={cn('rounded-md', prefix && 'pl-7', suffix && 'pr-16')} />
        {suffix && <span className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-xs text-muted-foreground">{suffix}</span>}
      </div>
      {hint && <p id={`${id}-hint`} className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}

function Line({ label, value, sum, strong }: { label: string; value: string; sum?: string; strong?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5">
      <dt className="min-w-0 text-sm text-muted-foreground">
        {label}
        {sum && <span className="block text-[11px] tabular-nums opacity-80">{sum}</span>}
      </dt>
      <dd className={cn('shrink-0 text-sm tabular-nums', strong && 'font-semibold text-foreground')}>{value}</dd>
    </div>
  )
}
