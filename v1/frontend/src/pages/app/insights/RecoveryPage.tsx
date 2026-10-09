import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { CalendarCheck, HandCoins, Loader2, Moon, Sparkles, Trophy } from 'lucide-react'
import { Chips, ContactAvatar, EmptyState, PageHeader, Section } from '@/components/crm/common'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { useCrmMutation, useCrmSettings } from '@/lib/crm/api'
import { ago, sourceLabel } from '@/lib/crm/format'
import { dollars } from '@/lib/crm/realEstate'
import type { Stage } from '@/lib/crm/types'
import { cn } from '@/lib/utils'

// Missed-lead revenue recovery (insights/recovery.py): the enquiries the AI answered when no
// one else did, and what came of them. Confirmed money is only what staff entered on won
// customers; the estimate uses the owner's own job value and close rate, and shows its sum.

interface Row {
  contact_id: string | null; name: string | null; at: string; channel: string; after_hours: boolean
  stage: Stage | null; booked: boolean; won_value: number | null
}
interface Recovery {
  days: number
  inputs: { avg_job_value: number | null; close_rate: number | null }
  caught: { total: number; after_hours: number; in_hours: number; by_channel: { channel: string; count: number }[] }
  booked: number
  won: { count: number; value: number | null; without_value: number }
  lost: number
  open_booked: number
  estimate: { value: number | null; missing: string[] }
  rows: Row[]
}

type Period = '7' | '30' | '90'
const channelName = (c: string) => (c === 'phone' ? 'Phone call' : sourceLabel(c))
const pct = (rate: number | null) => (rate == null ? '—' : `${+(rate * 100).toFixed(1)}%`)

export function RecoveryPage() {
  const [period, setPeriod] = useState<Period>('30')
  const q = useQuery({ queryKey: ['crm-recovery', period], queryFn: () => api<Recovery>(`/api/insights/recovery?days=${period}`), placeholderData: keepPreviousData })
  const r = q.data

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Insights" title="Revenue recovery"
        description="Enquiries the AI answered when no one else did, and what they turned into. Counted from real calls, messages and bookings; money only from figures you've entered." />
      <div className="mt-6"><Chips label="Period" value={period} onChange={setPeriod} items={[['7', 'Last 7 days'], ['30', 'Last 30 days'], ['90', 'Last 90 days']]} /></div>

      {!r ? <Skeleton className="mt-4 h-80 rounded-xl" /> : (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Tile icon={Sparkles} label="Enquiries the AI caught" value={String(r.caught.total)}
              note={r.caught.total ? `${r.caught.after_hours} after hours · ${r.caught.in_hours} before your team replied` : 'None in this period'} />
            <Tile icon={CalendarCheck} label="Booked" value={String(r.booked)} note={r.caught.total ? `of the ${r.caught.total} caught` : '—'} />
            <Tile icon={Trophy} label="Confirmed revenue" value={dollars(r.won.value)} accent
              note={r.won.count ? `${r.won.count} won${r.won.without_value ? ` · ${r.won.without_value} with no value entered` : ''}` : 'Nobody marked won yet'} />
            <Tile icon={HandCoins} label="Expected from open bookings" value={dollars(r.estimate.value)}
              note={r.estimate.missing.length ? `Needs your ${r.estimate.missing.join(' and ')}` : 'An estimate, not money in the bank'} />
          </div>

          <div className="mt-6 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
            <Section title="Who the AI caught" description="Newest first. Each person counts once, at the first time the AI answered them in this period.">
              {r.rows.length === 0 ? (
                <EmptyState icon={Sparkles} title="Nothing caught yet" className="border-0 p-6">
                  When the AI answers a call or replies to a message before anyone on your team does, it shows up here with what came of it.
                </EmptyState>
              ) : (
                <ul className="-my-2 divide-y">
                  {r.rows.map(row => <CaughtRow key={`${row.contact_id}-${row.at}`} row={row} />)}
                </ul>
              )}
            </Section>
            <div className="space-y-6">
              <Method r={r} />
              {r.caught.by_channel.length > 0 && (
                <Section title="Where they came in">
                  <ul className="space-y-1.5 text-sm">
                    {r.caught.by_channel.map(c => (
                      <li key={c.channel} className="flex justify-between"><span className="text-muted-foreground">{channelName(c.channel)}</span><span className="tabular-nums">{c.count}</span></li>
                    ))}
                  </ul>
                </Section>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  )
}

function Tile({ icon: Icon, label, value, note, accent }: { icon: typeof Sparkles; label: string; value: string; note: string; accent?: boolean }) {
  return (
    <div className={cn('rounded-xl border bg-card p-4', accent && 'border-brand/30 bg-brand-soft/40 dark:bg-brand/10')}>
      <Icon className="size-4 text-brand dark:text-brand-bright" aria-hidden />
      <p className="mt-3 text-2xl font-semibold tabular-nums tracking-tight">{value}</p>
      <p className="text-sm font-medium">{label}</p>
      <p className="mt-0.5 text-xs text-muted-foreground">{note}</p>
    </div>
  )
}

function CaughtRow({ row }: { row: Row }) {
  const outcome = row.stage === 'won'
    ? { text: row.won_value != null ? `Won ${dollars(row.won_value)}` : 'Won, no value entered', cls: 'bg-st-published text-white' }
    : row.stage === 'lost' ? { text: 'Didn’t go ahead', cls: 'bg-st-expired-soft text-st-expired' }
    : row.booked ? { text: 'Booked', cls: 'bg-st-published-soft text-st-published' }
    : { text: 'Not booked yet', cls: 'bg-muted text-muted-foreground' }
  const who = <span className="truncate text-sm font-medium">{row.name || 'Unnamed'}</span>
  return (
    <li className="flex items-center gap-3 py-3">
      <ContactAvatar name={row.name} id={row.contact_id ?? row.at} className="size-8" />
      <div className="min-w-0 flex-1">
        {row.contact_id ? <Link to={`/app/contacts/${row.contact_id}`} className="block truncate hover:underline">{who}</Link> : who}
        <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
          <span>{channelName(row.channel)} · {ago(row.at)}</span>
          {row.after_hours && <span className="inline-flex items-center gap-1"><Moon className="size-3" aria-hidden />After hours</span>}
        </p>
      </div>
      <span className={cn('inline-flex h-5 shrink-0 items-center rounded-full px-2 text-xs font-medium whitespace-nowrap', outcome.cls)}>{outcome.text}</span>
    </li>
  )
}

/** The sum, step by step, with the two figures it needs editable in place. */
function Method({ r }: { r: Recovery }) {
  const job = r.inputs.avg_job_value, rate = r.inputs.close_rate
  return (
    <Section title="How it’s worked out">
      <ol className="list-decimal space-y-2 pl-4 text-sm text-muted-foreground">
        <li><span className="text-foreground">Caught:</span> calls the AI answered, and message threads where the AI replied before your team.</li>
        <li><span className="text-foreground">Booked:</span> of those, people with a booking made after the AI answered them.</li>
        <li><span className="text-foreground">Confirmed:</span> the won value you entered for each one marked won. Never estimated.</li>
        <li><span className="text-foreground">Expected:</span> {r.estimate.value != null
          ? <>{r.open_booked} still-open booking{r.open_booked === 1 ? '' : 's'} × {dollars(job)} average job × {pct(rate)} close rate = <span className="font-medium text-foreground">{dollars(r.estimate.value)}</span>.</>
          : <>open bookings × your average job value × your close rate. Add both below to see it.</>}</li>
      </ol>
      <RecoveryInputs key={`${job}-${rate}`} job={job} rate={rate} />
    </Section>
  )
}

function RecoveryInputs({ job, rate }: { job: number | null; rate: number | null }) {
  const settings = useCrmSettings()
  const [f, setF] = useState({ job: job == null ? '' : String(job), rate: rate == null ? '' : String(+(rate * 100).toFixed(1)) })
  const save = useCrmMutation((body: Record<string, unknown>) => api('/api/crm/settings', { method: 'PUT', json: body }), { success: 'Saved' })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const n = (v: string) => (v.trim() === '' ? null : Number(v.replace(/[^\d.]/g, '')))
    const ratePct = n(f.rate)
    save.mutate({ recovery: { ...settings.data?.recovery, avg_job_value: n(f.job), close_rate: ratePct == null ? null : ratePct / 100 } })
  }
  return (
    <form onSubmit={submit} className="mt-4 space-y-3 border-t pt-4">
      <div className="grid grid-cols-2 gap-3">
        <div className="space-y-1.5"><Label htmlFor="rv-job">Average job value ($)</Label><Input id="rv-job" inputMode="decimal" value={f.job} onChange={e => setF(p => ({ ...p, job: e.target.value }))} placeholder="Your figure" /></div>
        <div className="space-y-1.5"><Label htmlFor="rv-rate">Close rate (%)</Label><Input id="rv-rate" inputMode="decimal" value={f.rate} onChange={e => setF(p => ({ ...p, rate: e.target.value }))} placeholder="Your figure" /></div>
      </div>
      <p className="text-xs text-muted-foreground">From your own records: what a typical job is worth, and how many booked enquiries usually go ahead.</p>
      <Button type="submit" size="sm" variant="outline" disabled={save.isPending}>{save.isPending && <Loader2 className="animate-spin" />}Save figures</Button>
    </form>
  )
}
