import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { ChartColumn, Table2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { formatCount } from '@/lib/insights'
import { bucketLabel, bucketSummary, type Trend } from '@/lib/postTrends'

// Views of the posts that went up each day or week, for one platform: a bar per day or week,
// drawn by hand in SVG (a chart library would be a new dependency). The rules (dataviz):
// one series, so one colour and no legend; 4px rounded tops on the baseline; quiet grid
// lines; a tooltip on hover, and on focus with the arrow keys; and a table of the same
// numbers for anyone who'd rather read them (or can't see the bars). A day or week whose
// posts have no number yet (still being counted, or not reported) gets a small dashed box
// instead of a bar, so it can't be mistaken for one with no posts; the tooltip says why.

// Round steps for the axis: 1, 2, 2.5 or 5 times a power of ten, about four of them.
function niceStep(max: number) {
  const rough = max / 4, mag = Math.pow(10, Math.floor(Math.log10(rough)))
  return [1, 2, 2.5, 5, 10].map(m => m * mag).find(x => x >= rough) ?? mag * 10
}

// A bar with only its top corners rounded, so it stands on the baseline.
function roundTop(x: number, y: number, w: number, h: number, r: number) {
  r = Math.min(r, w / 2, h)
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`
}

const compact = (n: number) => n.toLocaleString('en-AU', { notation: 'compact', maximumFractionDigits: 1 })

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return [ref, width] as const
}

// Chart or table: one button that says what it switches to.
export function ViewToggle({ asTable, onChange }: { asTable: boolean; onChange: (asTable: boolean) => void }) {
  return (
    <Button variant="ghost" size="sm" aria-pressed={asTable} onClick={() => onChange(!asTable)}>
      {asTable ? <><ChartColumn aria-hidden="true" />Show chart</> : <><Table2 aria-hidden="true" />Show table</>}
    </Button>
  )
}

export function ViewsChart({ trend, asTable, label }: { trend: Trend; asTable: boolean; label: string }) {
  const unitWord = trend.unit === 'day' ? 'Day' : 'Week'
  if (asTable) {
    return (
      <div className="max-h-96 overflow-auto">
        <table className="w-full text-sm">
          <caption className="sr-only">{label}</caption>
          <thead className="sticky top-0 bg-card">
            <tr className="border-b text-left text-xs text-muted-foreground">
              <th scope="col" className="py-2 pr-3 font-medium">{unitWord} posted</th>
              <th scope="col" className="px-3 py-2 text-right font-medium">Posts</th>
              <th scope="col" className="px-3 py-2 text-right font-medium">Still being counted</th>
              <th scope="col" className="py-2 pl-3 text-right font-medium">Views</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {trend.buckets.map(b => (
              <tr key={b.start} className="border-b last:border-0">
                <th scope="row" className="py-2 pr-3 text-left font-normal whitespace-nowrap">{bucketLabel(b)}</th>
                <td className="px-3 py-2 text-right">{b.posts.toLocaleString('en-AU')}</td>
                <td className="px-3 py-2 text-right">{b.counting ? b.counting.toLocaleString('en-AU') : ''}</td>
                <td className="py-2 pl-3 text-right">{formatCount(b.views)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    )
  }
  return <Bars trend={trend} label={label} />
}

function Bars({ trend, label }: { trend: Trend; label: string }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const [hover, setHover] = useState<number | null>(null)
  const { buckets } = trend

  const H = 220, padL = 44, padB = 24, padT = 10
  const plotW = Math.max(0, width - padL), plotH = H - padB - padT
  const max = Math.max(1, ...buckets.map(b => b.views ?? 0))
  const step = niceStep(max), top = Math.ceil(max / step) * step
  const band = plotW / Math.max(1, buckets.length)
  const barW = Math.max(2, Math.min(28, band * 0.6))
  const y = (v: number) => padT + plotH - (v / top) * plotH
  // Labels at least 64px apart, counted back from the newest so it is always labelled.
  const every = Math.max(1, Math.ceil(64 / Math.max(1, band)))
  const tip = hover !== null ? buckets[hover] : null
  const tipW = 190

  const onKey = (event: KeyboardEvent) => {
    const last = buckets.length - 1
    const moves: Record<string, number> = {
      ArrowRight: Math.min(last, (hover ?? -1) + 1), ArrowLeft: Math.max(0, (hover ?? last + 1) - 1),
      Home: 0, End: last,
    }
    if (event.key in moves) { event.preventDefault(); setHover(moves[event.key]) }
    if (event.key === 'Escape') setHover(null)
  }

  return (
    <div ref={ref} className="relative w-full" style={{ height: H }} onMouseLeave={() => setHover(null)}>
      {width > 0 && (
        // One stop for the keyboard: the arrow keys move between bars and the tooltip reads out.
        <svg width={width} height={H} role="img" tabIndex={0} onKeyDown={onKey} onBlur={() => setHover(null)}
          aria-label={`${label}. Use the left and right arrow keys to go through them, or Show table for every number.`}
          className="rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
          {Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step).map(v => (
            <g key={v}>
              <line x1={padL} x2={width} y1={y(v)} y2={y(v)} stroke={v === 0 ? 'var(--input)' : 'var(--grid)'} shapeRendering="crispEdges" />
              <text x={padL - 8} y={y(v)} dy="0.32em" textAnchor="end" fontSize="11" fill="var(--muted-foreground)">{compact(v)}</text>
            </g>
          ))}
          {buckets.map((b, i) => {
            const x = padL + i * band + (band - barW) / 2
            const h = b.views === null ? 0 : plotH - (y(b.views) - padT)
            const lx = padL + i * band + band / 2
            const labelled = (buckets.length - 1 - i) % every === 0
            const anchor = lx + 24 > width ? 'end' : lx - 24 < padL ? 'start' : 'middle'
            return (
              <g key={b.start}>
                <rect x={padL + i * band} y={padT} width={band} height={plotH}
                  fill={hover === i ? 'color-mix(in oklab, var(--muted), transparent 20%)' : 'transparent'}
                  onMouseEnter={() => setHover(i)} />
                {h > 0 && <path d={roundTop(x, y(b.views ?? 0), barW, h, 4)} fill="var(--chart-1)" pointerEvents="none" />}
                {b.views === null && b.posts > 0 && (
                  <rect x={x + 0.5} y={padT + plotH - 12} width={Math.max(1, barW - 1)} height={11.5} rx={2}
                    fill="none" stroke="var(--muted-foreground)" strokeDasharray="2 2" pointerEvents="none" />
                )}
                {labelled && (
                  <text x={anchor === 'end' ? width - 1 : anchor === 'start' ? padL : lx} y={H - 6} textAnchor={anchor}
                    fontSize="11" fill="var(--muted-foreground)">
                    {bucketLabel({ start: b.start, end: b.start })}
                  </text>
                )}
              </g>
            )
          })}
        </svg>
      )}
      <div role="status" className="sr-only">{tip ? `${bucketLabel(tip)}: ${bucketSummary(tip)}` : ''}</div>
      {tip && hover !== null && (
        <div aria-hidden="true" className="pointer-events-none absolute top-1 z-10 rounded-md border bg-card px-3 py-2 text-xs shadow-md"
          style={{ left: Math.min(Math.max(padL + hover * band + band / 2 - tipW / 2, 0), Math.max(0, width - tipW)), width: tipW }}>
          <p className="font-semibold">{trend.unit === 'week' ? `Week of ${bucketLabel(tip)}` : bucketLabel(tip)}</p>
          <p className="mt-0.5 flex items-start gap-1.5 text-muted-foreground">
            {tip.views !== null && <span className="mt-1 size-2 shrink-0 rounded-[2px] bg-chart-1" />}
            <span className="tabular-nums">{bucketSummary(tip)}</span>
          </p>
        </div>
      )}
    </div>
  )
}
