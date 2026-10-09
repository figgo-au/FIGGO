import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarCheck, Clock, Eye, Hand, Loader2, MousePointerClick, RefreshCw, Sparkles, Users } from 'lucide-react'
import { toast } from 'sonner'
import { CountUp } from '@/components/motion'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { errorMessage } from '@/lib/crm/api'
import { ago, money, sourceLabel, STAGE_LABEL } from '@/lib/crm/format'
import type { Stage } from '@/lib/crm/types'
import { cn } from '@/lib/utils'

// The client dashboard: where enquiries came from, how fast they were answered, what got
// booked, how posts performed. Every number is counted from real records; unknown is "—".

interface Overview {
  days: number
  leads: { new: number; by_source: { source: string; count: number }[]; by_week: { week: string; count: number }[]
    by_stage: { stage: Stage; count: number }[]; highly_probable: number; won_value: number | null }
  conversations: { total: number; needs_you: number; ai_replies: number; staff_replies: number; median_first_response_seconds: number | null; ai_share: number | null
    by_channel: { channel: string; count: number }[] }
  bookings: { made: number; by_ai: number; upcoming: number; completed: number; no_shows: number }
  calls: { total: number; answered_by_ai: number; after_hours: number; highly_probable: number } | null
  content: { published: number; with_metrics: number; views: number | null; reach: number | null; impressions: number | null; clicks: number | null
    likes: number | null; comments: number | null; shares: number | null; saves: number | null; last_synced: string | null
    top_posts: { post_id: string; angle: string | null; scheduled_at: string; views: number | null; reach: number | null; clicks: number | null; likes: number | null }[] }
}

const card = 'rounded-xl border bg-card'
const useInsights = (days: number) =>
  useQuery({ queryKey: ['crm-insights', days], queryFn: () => api<Overview>(`/api/insights/overview?days=${days}`), refetchInterval: 60_000 })

function fmtResponse(s: number | null | undefined) {
  if (s == null) return '—'
  if (s < 60) return `${Math.max(1, Math.round(s))}s`
  if (s < 3600) return `${Math.round(s / 60)} min`
  return `${(s / 3600).toFixed(1)} h`
}
const num = (n: number | null | undefined) => n == null ? '—' : n.toLocaleString('en-AU')

/** Four numbers for the home screen, each a link to where you act on it. */
export function CrmSnapshot() {
  const q = useInsights(7)
  if (q.isPending) return <div className="relative mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">{[0, 1, 2, 3].map(i => <Skeleton key={i} className="h-24 rounded-xl" />)}</div>
  const o = q.data
  if (!o) return null
  const tiles = [
    { to: '/app/contacts', icon: Users, label: 'New enquiries this week', value: o.leads.new, note: o.leads.by_source[0] ? `Most from ${sourceLabel(o.leads.by_source[0].source)}` : 'From every channel' },
    { to: '/app/inbox', icon: Hand, label: 'Need you', value: o.conversations.needs_you, note: o.conversations.needs_you ? 'Handed over by the AI' : 'Nothing waiting', hot: o.conversations.needs_you > 0 },
    { to: '/app/bookings', icon: CalendarCheck, label: 'Booked this week', value: o.bookings.made, note: o.bookings.by_ai ? `${o.bookings.by_ai} by the AI · ${o.bookings.upcoming} coming up` : `${o.bookings.upcoming} coming up` },
    { to: '/app/inbox', icon: Clock, label: 'Typical first reply', text: fmtResponse(o.conversations.median_first_response_seconds), note: o.conversations.total ? `${o.conversations.total} conversation${o.conversations.total === 1 ? '' : 's'}` : 'No conversations yet' },
  ]
  return (
    <div className="relative mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
      {tiles.map((t, i) => (
        <Link key={t.label} to={t.to} style={{ animationDelay: `${i * 60}ms` }}
          className={cn(card, 'group p-4 transition-all hover:-translate-y-0.5 hover:shadow-md animate-in fade-in slide-in-from-bottom-2 fill-mode-both duration-500',
            t.hot && 'border-pop/50 bg-pop-soft/40')}>
          <t.icon className={cn('size-4', t.hot ? 'text-pop-ink' : 'text-brand dark:text-brand-bright')} aria-hidden />
          <p className="mt-3 text-2xl font-semibold tabular-nums tracking-tight">{'text' in t && t.text ? t.text : <CountUp value={t.value ?? 0} />}</p>
          <p className="text-sm font-medium">{t.label}</p>
          <p className="truncate text-xs text-muted-foreground">{t.note}</p>
        </Link>
      ))}
    </div>
  )
}

function Bars({ rows, label }: { rows: { key: string; label: string; value: number }[]; label: string }) {
  const max = Math.max(1, ...rows.map(r => r.value))
  if (!rows.length) return <p className="py-6 text-center text-sm text-muted-foreground">Nothing yet.</p>
  return (
    <ul className="space-y-2.5" aria-label={label}>
      {rows.map(r => (
        <li key={r.key} className="grid grid-cols-[8rem_minmax(0,1fr)_2.5rem] items-center gap-3 text-sm" title={`${r.label}: ${r.value}`}>
          <span className="truncate text-muted-foreground">{r.label}</span>
          <span className="h-2.5 rounded-full bg-muted"><span className="block h-full rounded-full bg-brand transition-all duration-700" style={{ width: `${(r.value / max) * 100}%` }} /></span>
          <span className="text-right tabular-nums">{r.value}</span>
        </li>
      ))}
    </ul>
  )
}

function Weekly({ rows }: { rows: { week: string; count: number }[] }) {
  const [hover, setHover] = useState<number | null>(null)
  if (!rows.length) return <p className="py-10 text-center text-sm text-muted-foreground">No enquiries in this period yet.</p>
  const max = Math.max(1, ...rows.map(r => r.count))
  return (
    <div>
      <div className="flex h-40 items-end gap-[2px]" role="img" aria-label={`New enquiries per week: ${rows.map(r => `${r.week} ${r.count}`).join(', ')}`}>
        {rows.map((r, i) => (
          <div key={r.week} className="group relative flex h-full flex-1 items-end" onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
            {hover === i && <span className="absolute -top-1 left-1/2 -translate-x-1/2 -translate-y-full rounded-md bg-foreground px-2 py-1 text-xs whitespace-nowrap text-background shadow">{r.count} · week of {new Date(`${r.week}T12:00:00Z`).toLocaleDateString('en-AU', { day: 'numeric', month: 'short', timeZone: 'UTC' })}</span>}
            <span className={cn('mx-auto block w-full max-w-12 rounded-t-[4px] bg-brand transition-opacity', hover !== null && hover !== i && 'opacity-60')} style={{ height: `${Math.max(3, (r.count / max) * 100)}%` }} />
          </div>
        ))}
      </div>
      <div className="mt-2 flex justify-between text-[11px] text-muted-foreground">
        <span>{new Date(`${rows[0].week}T12:00:00Z`).toLocaleDateString('en-AU', { day: 'numeric', month: 'short', timeZone: 'UTC' })}</span>
        <span>{rows.length > 1 ? new Date(`${rows[rows.length - 1].week}T12:00:00Z`).toLocaleDateString('en-AU', { day: 'numeric', month: 'short', timeZone: 'UTC' }) : ''}</span>
      </div>
    </div>
  )
}

const PERIODS: [number, string][] = [[7, '7 days'], [30, '30 days'], [90, '90 days']]

/** Analytics: leads, conversations, bookings and post performance. */
export function LeadsInsights() {
  const [days, setDays] = useState(30)
  const q = useInsights(days)
  const qc = useQueryClient()
  const sync = useMutation({ mutationFn: () => api<{ synced: number; posts: number }>('/api/insights/sync-metrics', { method: 'POST' }),
    onSuccess: r => { toast.success(r.posts ? `Updated ${r.synced} of ${r.posts} posts` : 'No published posts to read yet'); void qc.invalidateQueries({ queryKey: ['crm-insights'] }) },
    onError: e => toast.error(errorMessage(e)) })
  const o = q.data

  return (
    <section className="mt-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Leads and customers</h2>
          <p className="text-sm text-muted-foreground">Every enquiry from every channel, and what happened next.</p>
        </div>
        <div role="group" aria-label="Period" className="inline-flex rounded-lg bg-muted p-1">
          {PERIODS.map(([d, l]) => <button key={d} aria-pressed={days === d} onClick={() => setDays(d)} className={cn('rounded-md px-3 py-1 text-sm', days === d ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground')}>{l}</button>)}
        </div>
      </div>
      {!o ? <Skeleton className="mt-4 h-80 rounded-xl" /> : (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
            {[
              { icon: Users, label: 'New enquiries', value: num(o.leads.new), note: `${o.leads.highly_probable} highly probable` },
              { icon: Sparkles, label: 'Answered by the AI', value: o.conversations.ai_share == null ? '—' : `${Math.round(o.conversations.ai_share * 100)}%`, note: `${o.conversations.ai_replies} AI replies · ${o.conversations.staff_replies} from you` },
              { icon: CalendarCheck, label: 'Bookings made', value: num(o.bookings.made), note: `${o.bookings.by_ai} by the AI${o.bookings.no_shows ? ` · ${o.bookings.no_shows} no-shows` : ''}` },
              { icon: Clock, label: 'Typical first reply', value: fmtResponse(o.conversations.median_first_response_seconds), note: o.leads.won_value ? `${money(o.leads.won_value)} won so far` : 'Across all channels' },
            ].map(t => (
              <div key={t.label} className={cn(card, 'p-4 sm:p-5')}>
                <t.icon className="size-4 text-brand dark:text-brand-bright" aria-hidden />
                <p className="mt-3 text-2xl font-semibold tabular-nums tracking-tight sm:text-3xl">{t.value}</p>
                <p className="mt-1 text-sm font-medium">{t.label}</p>
                <p className="text-xs text-muted-foreground">{t.note}</p>
              </div>
            ))}
          </div>
          <div className="mt-4 grid gap-4 lg:grid-cols-3 [&>*]:min-w-0">
            <div className={cn(card, 'p-5 lg:col-span-2')}>
              <h3 className="text-sm font-semibold">New enquiries per week</h3>
              <div className="mt-4"><Weekly rows={o.leads.by_week} /></div>
            </div>
            <div className={cn(card, 'p-5')}>
              <h3 className="text-sm font-semibold">Where they came from</h3>
              <div className="mt-4"><Bars label="Enquiries by source" rows={o.leads.by_source.map(s => ({ key: s.source, label: sourceLabel(s.source), value: s.count }))} /></div>
            </div>
            <div className={cn(card, 'p-5')}>
              <h3 className="text-sm font-semibold">Pipeline today</h3>
              <div className="mt-4"><Bars label="Contacts by stage" rows={o.leads.by_stage.map(s => ({ key: s.stage, label: STAGE_LABEL[s.stage], value: s.count }))} /></div>
            </div>
            <div className={cn(card, 'p-5 lg:col-span-2')}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold">How posts performed</h3>
                  <p className="text-xs text-muted-foreground">{o.content.last_synced ? `Read from Instagram and Facebook ${ago(o.content.last_synced)}` : 'Views, reach and clicks are read from the platforms once posts go out.'}</p>
                </div>
                <Button size="sm" variant="outline" onClick={() => sync.mutate()} disabled={sync.isPending}>{sync.isPending ? <Loader2 className="animate-spin" /> : <RefreshCw />}Update now</Button>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                {[[Eye, 'Views', o.content.views], [Users, 'Reach', o.content.reach], [MousePointerClick, 'Clicks', o.content.clicks], [Sparkles, 'Likes', o.content.likes]].map(([Icon, l, v]) => {
                  const I = Icon as typeof Eye
                  return <div key={l as string} className="rounded-lg bg-subtle p-3"><I className="size-3.5 text-muted-foreground" /><p className="mt-1 text-xl font-semibold tabular-nums">{num(v as number | null)}</p><p className="text-xs text-muted-foreground">{l as string}</p></div>
                })}
              </div>
              {o.content.top_posts.length > 0 ? (
                <table className="mt-4 w-full text-sm">
                  <thead><tr className="text-left text-xs text-muted-foreground"><th className="py-1 font-medium">Top posts</th><th className="py-1 text-right font-medium">Views</th><th className="py-1 text-right font-medium">Reach</th><th className="py-1 text-right font-medium">Clicks</th></tr></thead>
                  <tbody className="divide-y">{o.content.top_posts.map(p => (
                    <tr key={p.post_id}><td className="max-w-0 truncate py-1.5">{p.angle || 'Post'}</td><td className="py-1.5 text-right tabular-nums">{num(p.views)}</td><td className="py-1.5 text-right tabular-nums">{num(p.reach)}</td><td className="py-1.5 text-right tabular-nums">{num(p.clicks)}</td></tr>
                  ))}</tbody>
                </table>
              ) : <p className="mt-4 text-sm text-muted-foreground">{o.content.published ? `${o.content.published} post${o.content.published === 1 ? '' : 's'} published in this period; numbers appear after the next update.` : 'Nothing published in this period yet.'}</p>}
            </div>
          </div>
        </>
      )}
    </section>
  )
}
