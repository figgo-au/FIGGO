import { CalendarDays, Check, LayoutDashboard, MessageSquare, Settings } from 'lucide-react'

// A drawn, static picture of the app for the hero, not a screenshot: it stays sharp at
// every width, follows the brand tokens, and never shows a real customer's data.

const WEEK = [
  { d: 'Mon', n: 13, s: 'published' }, { d: 'Tue', n: 14, s: 'published' },
  { d: 'Wed', n: 15, s: 'scheduled' }, { d: 'Thu', n: 16, s: 'awaiting', on: true },
  { d: 'Fri', n: 17, s: 'awaiting' }, { d: 'Sat', n: 18, s: 'awaiting' }, { d: 'Sun', n: 19, s: 'awaiting' },
] as const

const DOT = {
  published: 'bg-[oklch(0.72_0.13_155)]',
  scheduled: 'bg-[oklch(0.70_0.11_250)]',
  awaiting: 'bg-[oklch(0.80_0.13_80)]',
}

export function ProductPreview() {
  return (
    <div role="img" aria-label="The app showing a week of planned posts, with Thursday's post open for approval"
      className="overflow-hidden rounded-xl border border-night-line bg-night-raised shadow-[0_30px_80px_-20px_oklch(0_0_0/0.6)]">
      <div className="flex h-9 items-center gap-1.5 border-b border-night-line px-4" aria-hidden>
        <span className="size-2.5 rounded-full bg-night-line" /><span className="size-2.5 rounded-full bg-night-line" /><span className="size-2.5 rounded-full bg-night-line" />
      </div>
      <div className="flex text-left" aria-hidden>
        <div className="hidden w-48 shrink-0 flex-col gap-1 border-r border-night-line p-3 text-[13px] text-night-muted md:flex">
          {[[LayoutDashboard, 'Home', true], [CalendarDays, 'Calendar'], [MessageSquare, 'Ask for a campaign'], [Settings, 'Business']].map(([I, l, on]) => {
            const Icon = I as typeof Settings
            return (
              <span key={l as string} className={`flex items-center gap-2 rounded-md px-2 py-1.5 ${on ? 'bg-night-line text-night-ink' : ''}`}>
                <Icon className="size-4" />{l as string}
              </span>
            )
          })}
        </div>

        <div className="min-w-0 flex-1 p-4 sm:p-6">
          <div className="flex items-baseline justify-between gap-4">
            <div>
              <p className="text-[11px] uppercase tracking-wider text-night-muted">This week</p>
              <p className="mt-1 font-medium text-night-ink">Long weekend at the Bean Co.</p>
            </div>
            <span className="hidden rounded-full border border-night-line px-2.5 py-1 text-[11px] text-night-muted sm:inline">4 to approve</span>
          </div>

          <div className="mt-5 grid grid-cols-7 gap-1.5">
            {WEEK.map(w => (
              <div key={w.d} className={`rounded-lg border px-1 py-2 text-center ${'on' in w ? 'border-[oklch(0.74_0.11_180/0.6)] bg-[oklch(0.74_0.11_180/0.08)]' : 'border-night-line'}`}>
                <p className="text-[10px] text-night-muted">{w.d}</p>
                <p className="text-sm font-medium tabular-nums text-night-ink">{w.n}</p>
                <span className={`mx-auto mt-1.5 block size-1.5 rounded-full ${DOT[w.s]}`} />
              </div>
            ))}
          </div>

          <div className="mt-5 grid gap-4 rounded-lg border border-night-line bg-night p-3 sm:grid-cols-[180px_1fr] sm:p-4">
            <div className="relative aspect-square overflow-hidden rounded-md bg-[linear-gradient(140deg,oklch(0.42_0.06_60),oklch(0.28_0.04_40))]">
              <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_25%,oklch(0.75_0.08_70/0.5),transparent_55%)]" />
              <p className="absolute bottom-3 left-3 right-3 text-lg font-semibold leading-tight text-white">Open all long weekend</p>
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                <span className="rounded bg-[oklch(0.80_0.13_80/0.15)] px-1.5 py-0.5 text-[oklch(0.85_0.11_80)]">Awaiting approval</span>
                <span className="text-night-muted">Thu 16 · 7:30 am</span>
              </div>
              <p className="mt-3 text-sm leading-relaxed text-night-ink/90">
                Coffee's on all long weekend, Saturday to Monday, 7am till 2pm. Same beans, same faces,
                and the banana bread is back. See you on King St.
              </p>
              <div className="mt-3 flex flex-wrap gap-1.5 text-[11px] text-night-muted">
                {['Instagram', 'Facebook', 'Google'].map(p => <span key={p} className="rounded border border-night-line px-1.5 py-0.5">{p}</span>)}
              </div>
              <div className="mt-4 flex gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-md bg-night-ink px-3 py-1.5 text-xs font-medium text-night"><Check className="size-3.5" />Approve</span>
                <span className="rounded-md border border-night-line px-3 py-1.5 text-xs text-night-ink">Edit</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
