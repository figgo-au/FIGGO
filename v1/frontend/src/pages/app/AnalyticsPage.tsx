import { LeadsInsights } from '@/components/crm/Insights'
import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, Clock, Megaphone, Send, Table2, BarChart3 } from 'lucide-react'
import { CountUp } from '@/components/motion'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useStats } from '@/lib/queries'
import type { Platform, Stats } from '@/lib/types'
import { cn } from '@/lib/utils'

// What we can actually measure about this business's marketing. Every number comes from
// /api/stats; nothing is estimated, and a figure with nothing behind it shows "—", never 0.
// Engagement (likes, reach) is not here because we do not read it back from the
// platforms yet; the page says so rather than inventing it.

const SERIES: [Platform, string, string][] = [
  ['instagram', 'Instagram', 'var(--series-1)'],
  ['facebook', 'Facebook', 'var(--series-2)'],
  ['google_business', 'Google', 'var(--series-3)'],
]
const pct = (r: number | null | undefined) => (r == null ? null : Math.round(r * 100))
const humanType = (t: string) => t.replace(/_/g, ' ').replace(/^\w/, c => c.toUpperCase())
const weekLabel = (iso: string) => new Date(iso + 'T12:00:00Z').toLocaleDateString('en-AU', { day: 'numeric', month: 'short', timeZone: 'UTC' })
function fmtMinutes(m: number | null | undefined) {
  if (m == null) return '—'
  if (m < 60) return `${Math.round(m)} min`
  if (m < 60 * 24) return `${(m / 60).toFixed(1)} h`
  return `${(m / 60 / 24).toFixed(1)} days`
}

const card = 'rounded-xl border bg-card'

export function AnalyticsPage() {
  const stats = useStats()
  const s = stats.data
  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 sm:py-10">
      <header>
        <p className="text-sm text-muted-foreground">Analytics</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">How your marketing is going</h1>
        <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
          Enquiries, conversations and bookings from the CRM; views, reach and clicks read back from the platforms;
          and what was written, approved and published.
        </p>
      </header>

      <LeadsInsights />
      <h2 className="mt-10 text-lg font-semibold tracking-tight">Content</h2>

      {!s ? <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map(i => <Skeleton key={i} className="h-28 rounded-xl" />)}</div> : (
        <>
          <Kpis s={s} />
          <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-3 [&>*]:min-w-0">
            <div className="lg:col-span-2"><Weekly s={s} /></div>
            <Sources s={s} />
            <div className="lg:col-span-2"><Types s={s} /></div>
            <Usage s={s} />
            <div className="lg:col-span-3"><Failures s={s} /></div>
          </div>
        </>
      )}
    </div>
  )
}

function Head({ title, note, action }: { title: string; note?: string; action?: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b px-5 py-4">
      <div>
        <h2 className="font-semibold tracking-tight">{title}</h2>
        {note && <p className="mt-0.5 text-sm text-muted-foreground">{note}</p>}
      </div>
      {action}
    </div>
  )
}

function Kpis({ s }: { s: Stats }) {
  const by = s.campaigns_by_source ?? {}
  const rate = pct(s.approval_rate)
  const tiles: { label: string; value: React.ReactNode; note: string; icon: typeof Send; tint: string }[] = [
    { label: 'Published, last 30 days', value: <CountUp value={s.published_30d ?? 0} />, note: `${s.published ?? 0} all time`, icon: Send, tint: 'bg-st-published-soft text-st-published' },
    { label: 'Approval rate', value: rate == null ? '—' : <CountUp value={rate} suffix="%" />, note: rate == null ? 'Nothing decided yet' : 'Approved vs. left to expire', icon: CheckCircle2, tint: 'bg-brand-soft text-brand' },
    { label: 'Median time to approve', value: fmtMinutes(s.median_approve_minutes), note: s.median_approve_minutes == null ? 'No approvals yet' : 'From written to approved', icon: Clock, tint: 'bg-st-awaiting-soft text-st-awaiting' },
    { label: 'Campaigns', value: <CountUp value={s.campaigns ?? 0} />, note: `${by.customer ?? 0} yours · ${by.baseline ?? 0} written for you`, icon: Megaphone, tint: 'bg-pop-soft text-pop-ink' },
  ]
  return (
    <div className="mt-8 grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
      {tiles.map((t, i) => (
        <div key={t.label} style={{ animationDelay: `${i * 70}ms` }}
          className={cn(card, 'p-4 animate-in fade-in slide-in-from-bottom-2 fill-mode-both duration-500 sm:p-5')}>
          <span className={cn('inline-grid size-8 place-items-center rounded-lg', t.tint)}><t.icon className="size-4" aria-hidden /></span>
          <p className="mt-4 text-2xl font-semibold tracking-[-0.03em] tabular-nums sm:text-3xl">{t.value}</p>
          <p className="mt-1 text-sm font-medium">{t.label}</p>
          <p className="text-xs text-muted-foreground">{t.note}</p>
        </div>
      ))}
    </div>
  )
}

/* --- Weekly published, stacked by platform ------------------------------------------- */

function niceStep(max: number) {
  const rough = max / 4, mag = Math.pow(10, Math.floor(Math.log10(rough)))
  return [1, 2, 5, 10].map(m => m * mag).find(x => x >= rough) ?? mag * 10
}
// Rounded at the data end only; the bottom stays square on the baseline.
function roundTop(x: number, y: number, w: number, h: number, r: number) {
  r = Math.min(r, w / 2, h)
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`
}

function Weekly({ s }: { s: Stats }) {
  const weeks = s.published_by_week ?? []
  const [asTable, setAsTable] = useState(false)
  const [hover, setHover] = useState<number | null>(null)
  const boxRef = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)   // measured; nothing is drawn until it is
  useEffect(() => {
    const el = boxRef.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(240, Math.floor(e.contentRect.width))))
    ro.observe(el)
    return () => ro.disconnect()
  }, [asTable])

  const totals = SERIES.map(([k]) => weeks.reduce((n, w) => n + (w.by_platform[k] ?? 0), 0))
  const any = totals.some(Boolean)

  const H = 220, padL = 28, padB = 26, padT = 8
  const plotW = width - padL, plotH = H - padB - padT
  const max = Math.max(1, ...weeks.map(w => SERIES.reduce((n, [k]) => n + (w.by_platform[k] ?? 0), 0)))
  const step = niceStep(max), top = Math.ceil(max / step) * step
  const band = plotW / Math.max(1, weeks.length), barW = Math.min(36, band * 0.62)
  const y = (v: number) => padT + plotH - (v / top) * plotH

  return (
    <section className={card}>
      <Head title="Published per week" note="Last 12 weeks, by platform. A platform counts once the post actually went live there."
        action={any && (
          <Button variant="ghost" size="sm" aria-pressed={asTable} onClick={() => setAsTable(t => !t)}>
            {asTable ? <><BarChart3 /> Chart</> : <><Table2 /> Table</>}
          </Button>
        )} />
      {!any ? <Empty>Nothing has published in the last 12 weeks yet. Approved posts show up here once they go out.</Empty> : (
        <div className="p-5">
          <ul className="mb-4 flex flex-wrap gap-x-5 gap-y-1 text-sm">
            {SERIES.map(([k, name, color], i) => (
              <li key={k} className="flex items-center gap-2">
                <span aria-hidden className="size-2.5 rounded-sm" style={{ background: color }} />{name}
                <span className="tabular-nums text-muted-foreground">{totals[i]}</span>
              </li>
            ))}
          </ul>
          {asTable ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b text-left text-muted-foreground">
                  <th scope="col" className="py-2 pr-4 font-medium">Week of</th>
                  {SERIES.map(([k, name]) => <th key={k} scope="col" className="py-2 pr-4 text-right font-medium">{name}</th>)}
                  <th scope="col" className="py-2 text-right font-medium">Total</th>
                </tr></thead>
                <tbody>
                  {weeks.map(w => {
                    const vals = SERIES.map(([k]) => w.by_platform[k] ?? 0)
                    return (
                      <tr key={w.week_start} className="border-b last:border-0">
                        <th scope="row" className="py-2 pr-4 text-left font-normal">{weekLabel(w.week_start)}</th>
                        {vals.map((v, i) => <td key={i} className="py-2 pr-4 text-right tabular-nums">{v}</td>)}
                        <td className="py-2 text-right font-medium tabular-nums">{vals.reduce((a, b) => a + b, 0)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <div ref={boxRef} className="relative min-h-[220px] w-full overflow-hidden" onMouseLeave={() => setHover(null)}>
              {width > 0 && <svg width={width} height={H} role="img" aria-label="Posts published per week for the last 12 weeks, stacked by platform. Use the table view for exact numbers.">
                {Array.from({ length: top / step + 1 }, (_, i) => i * step).map(v => (
                  <g key={v}>
                    <line x1={padL} x2={width} y1={y(v)} y2={y(v)} className={v === 0 ? 'stroke-axis' : 'stroke-grid'} shapeRendering="crispEdges" />
                    <text x={padL - 6} y={y(v)} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[10px] tabular-nums">{v}</text>
                  </g>
                ))}
                {weeks.map((w, i) => {
                  const x = padL + i * band + (band - barW) / 2
                  let acc = 0
                  const segs = SERIES.map(([k, , color]) => {
                    const v = w.by_platform[k] ?? 0
                    if (!v) return null
                    const isBottom = acc === 0
                    const y0 = y(acc), y1 = y(acc + v)
                    acc += v
                    // A 2px surface gap separates stacked segments: each one but the lowest
                    // stops 2px above the one beneath it. Only the top segment is rounded.
                    const h = Math.max(0, y0 - y1 - (isBottom ? 0 : 2))
                    const isTop = SERIES.slice(SERIES.findIndex(s => s[0] === k) + 1).every(([k2]) => !(w.by_platform[k2] ?? 0))
                    return isTop
                      ? <path key={k} d={roundTop(x, y1, barW, h, 4)} fill={color} className="grow-y" style={{ animationDelay: `${i * 40}ms` }} />
                      : <rect key={k} x={x} y={y1} width={barW} height={h} fill={color} className="grow-y" style={{ animationDelay: `${i * 40}ms` }} />
                  })
                  // Label every other week, counting back from the latest so it is always shown.
                  const label = (weeks.length - 1 - i) % 2 === 0
                  return (
                    <g key={w.week_start}>
                      <rect x={padL + i * band} y={padT} width={band} height={plotH} fill={hover === i ? 'var(--accent)' : 'transparent'}
                        tabIndex={0} role="button" aria-label={`Week of ${weekLabel(w.week_start)}: ${SERIES.map(([k, n]) => `${n} ${w.by_platform[k] ?? 0}`).join(', ')}`}
                        onMouseEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} className="outline-none" />
                      <g pointerEvents="none">{segs}</g>
                      {label && (() => {
                        // Keep edge labels inside the chart: anchor the last one to its right end.
                        const lx = padL + i * band + band / 2, edge = lx + 22 > width
                        return <text x={edge ? width - 1 : lx} y={H - 8} textAnchor={edge ? 'end' : 'middle'} className="fill-muted-foreground text-[10px]">{weekLabel(w.week_start)}</text>
                      })()}
                    </g>
                  )
                })}
              </svg>}
              {hover != null && weeks[hover] && (() => {
                const w = weeks[hover]
                const cx = padL + hover * band + band / 2
                const left = cx > width - 180 ? cx - band / 2 - 168 : cx + band / 2 + 8   // beside the column, never over it
                return (
                  <div className="pointer-events-none absolute top-2 w-40 rounded-lg border bg-popover p-3 text-xs shadow-lg animate-in fade-in zoom-in-95 duration-150" style={{ left }}>
                    <p className="font-medium">Week of {weekLabel(w.week_start)}</p>
                    <ul className="mt-2 space-y-1">
                      {SERIES.map(([k, n, c]) => (
                        <li key={k} className="flex items-center gap-2">
                          <span className="size-2 rounded-sm" style={{ background: c }} /><span className="flex-1">{n}</span>
                          <span className="tabular-nums">{w.by_platform[k] ?? 0}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )
              })()}
            </div>
          )}
        </div>
      )}
    </section>
  )
}

function Sources({ s }: { s: Stats }) {
  const by = s.campaigns_by_source ?? {}, rate = s.approval_rate_by_source ?? {}
  const row = (k: 'customer' | 'baseline', label: string) => {
    const r = pct(rate[k])
    return (
      <div className="p-5">
        <p className="text-sm text-muted-foreground">{label}</p>
        <p className="mt-1 text-3xl font-semibold tracking-[-0.03em] tabular-nums">{r == null ? '—' : <CountUp value={r} suffix="%" />}</p>
        <p className="text-xs text-muted-foreground">approved · {by[k] ?? 0} campaign{by[k] === 1 ? '' : 's'}{r == null ? ' · nothing decided yet' : ''}</p>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-muted">
          <div className="h-full rounded-full bg-brand transition-[width] duration-1000 ease-out" style={{ width: `${r ?? 0}%` }} />
        </div>
      </div>
    )
  }
  return (
    <section className={card}>
      <Head title="Yours vs. written for you" note="Share of decided posts that were approved rather than left to expire." />
      <div className="divide-y">{row('customer', 'Your own campaigns')}{row('baseline', 'Written for you')}</div>
    </section>
  )
}

function Types({ s }: { s: Stats }) {
  const types = Object.entries(s.approved_campaign_types ?? {}).sort((a, b) => b[1] - a[1])
  const max = Math.max(1, ...types.map(([, n]) => n))
  const [drawn, setDrawn] = useState(false)
  useEffect(() => { const t = setTimeout(() => setDrawn(true), 50); return () => clearTimeout(t) }, [])
  return (
    <section className={card}>
      <Head title="Which campaign types get approved" note="Posts approved, by the kind of campaign they came from." />
      {!types.length ? <Empty>Nothing approved yet.</Empty> : (
        <ul className="space-y-3 p-5">
          {types.map(([k, n]) => (
            <li key={k} className="grid grid-cols-[minmax(0,10rem)_1fr_2.5rem] items-center gap-3 text-sm">
              <span className="truncate" title={humanType(k)}>{humanType(k)}</span>
              <span className="h-2.5 overflow-hidden rounded-full bg-muted">
                <span className="block h-full rounded-full bg-series-1 transition-[width] duration-1000 ease-out" style={{ width: drawn ? `${(n / max) * 100}%` : 0 }} />
              </span>
              <span className="text-right tabular-nums">{n}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Usage({ s }: { s: Stats }) {
  const u = s.usage_today
  if (!u?.cap_usd) {
    return (
      <section className={card}>
        <Head title="Today's writing budget" />
        <Empty>No daily budget is set on this server.</Empty>
      </section>
    )
  }
  const spend = u.spend_usd ?? 0, share = Math.min(1, spend / u.cap_usd), near = share >= 0.8
  return (
    <section className={card}>
      <Head title="Today's writing budget" note={`${u.requests ?? 0} request${u.requests === 1 ? '' : 's'} today. Resets at midnight.`} />
      <div className="p-5">
        <p className="text-3xl font-semibold tracking-[-0.03em] tabular-nums">${spend.toFixed(2)}<span className="text-base font-normal text-muted-foreground"> of ${u.cap_usd.toFixed(2)}</span></p>
        <div role="meter" aria-valuemin={0} aria-valuemax={u.cap_usd} aria-valuenow={spend} aria-label="Today's spend"
          className="mt-3 h-2 overflow-hidden rounded-full bg-muted">
          <div className={cn('h-full rounded-full transition-[width] duration-1000', near ? 'bg-st-awaiting' : 'bg-brand')} style={{ width: `${share * 100}%` }} />
        </div>
        {near && <p className="mt-2 text-xs font-medium text-st-awaiting">Nearly at today's limit.</p>}
      </div>
    </section>
  )
}

function Failures({ s }: { s: Stats }) {
  const reasons = Object.entries(s.failure_reasons ?? {}).sort((a, b) => b[1] - a[1])
  return (
    <section className={card}>
      <Head title="Why posts failed to publish" note="The last error each failed post reported, grouped." />
      {!reasons.length ? <Empty><CheckCircle2 className="mx-auto mb-2 size-5 text-st-published" />Nothing has failed to publish.</Empty> : (
        <ul className="divide-y">
          {reasons.map(([r, n]) => (
            <li key={r} className="flex items-start gap-3 px-5 py-3 text-sm">
              <AlertTriangle className="mt-0.5 size-4 shrink-0 text-st-failed" aria-hidden />
              <span className="flex-1">{r}</span>
              <span className="tabular-nums text-muted-foreground">{n} post{n === 1 ? '' : 's'}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

const Empty = ({ children }: { children: React.ReactNode }) => (
  <div className="px-5 py-10 text-center text-sm text-muted-foreground">{children}</div>
)
