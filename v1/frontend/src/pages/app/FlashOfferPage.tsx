import { useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { CalendarDays, CheckCircle2, Loader2, ShieldCheck, Zap } from 'lucide-react'
import { PageHeader } from '@/components/crm/common'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { ApiError } from '@/lib/api'
import { addDays, dayLabel, todayIn } from '@/lib/crm/dates'
import { useBusiness } from '@/lib/queries'
import { stream } from '@/lib/sse'
import { cn } from '@/lib/utils'

// A same-week discount push, outside the regular calendar: what's on, the exact terms, when
// it ends, where it goes. The AI writes one post a day until the end date, using only the
// figures typed here; the posts wait for approval like any other.

const PLATFORMS: [string, string][] = [['instagram', 'Instagram'], ['facebook', 'Facebook'], ['google_business', 'Google Business Profile']]

export function FlashOfferPage() {
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'
  const qc = useQueryClient()
  const today = todayIn(tz)
  const days = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(today, i)), [today])
  const sunday = days.find(d => new Date(`${d}T12:00:00Z`).getUTCDay() === 0) ?? days[6]
  const [form, setForm] = useState({ offer: '', terms: '', ends_on: sunday, platforms: ['instagram', 'facebook'], how_to_claim: '' })
  const [status, setStatus] = useState<'idle' | 'writing' | 'done' | 'error'>('idle')
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const set = (k: 'offer' | 'terms' | 'how_to_claim') => (e: { target: { value: string } }) => setForm(f => ({ ...f, [k]: e.target.value }))
  const count = days.indexOf(form.ends_on) + 1

  async function submit(e: FormEvent) {
    e.preventDefault()
    setStatus('writing'); setError(null); setNote('Reading your offer…')
    let saved = false
    try {
      await stream('/api/campaigns/flash', form, ev => {
        if (ev.event === 'status' && typeof ev.data.message === 'string') setNote(ev.data.message)
        if (ev.event === 'tool_start') setNote('Writing the posts…')
        if (ev.event === 'result') saved = Boolean((ev.data as { campaign?: unknown }).campaign)
        if (ev.event === 'error') throw new ApiError(String(ev.data.message ?? 'Writing failed'), 500, null)
      })
      void qc.invalidateQueries({ predicate: q => ['campaigns', 'stats'].includes(q.queryKey[0] as string) })
      if (saved) setStatus('done')
      else { setStatus('error'); setError('The AI didn’t save a campaign this time. Check the terms and try again.') }
    } catch (err) {
      setStatus('error'); setError(err instanceof ApiError ? err.message : 'Something went wrong. Try again.')
    }
  }

  if (status === 'done') {
    return (
      <div className="mx-auto max-w-2xl px-4 py-10 sm:px-8">
        <div className="rounded-2xl border bg-card p-8 text-center animate-in fade-in zoom-in-95">
          <CheckCircle2 className="mx-auto size-12 text-st-published" />
          <h1 className="mt-4 text-2xl font-semibold">Your flash offer is written</h1>
          <p className="mt-2 text-muted-foreground">{count} post{count === 1 ? '' : 's'}, one a day until {dayLabel(form.ends_on, { weekday: 'long', day: 'numeric', month: 'long' })}. Each one waits for your approval.</p>
          <div className="mt-6 flex flex-wrap justify-center gap-2">
            <Button render={<Link to={`/app/calendar?day=${today}`} />} nativeButton={false}><CalendarDays />Review and approve</Button>
            <Button variant="outline" onClick={() => { setStatus('idle'); setForm(f => ({ ...f, offer: '', terms: '', how_to_claim: '' })) }}>Write another</Button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Marketing" title="Flash offer"
        description="A quick discount push for this week, on top of your regular posts. One post a day until it ends." />
      <form onSubmit={submit} className="mt-8 space-y-6 rounded-xl border bg-card p-5 sm:p-6">
        {error && <p role="alert" className="rounded-md bg-st-failed-soft px-3 py-2 text-sm text-st-failed">{error}</p>}
        <div className="space-y-1.5"><Label htmlFor="f-offer">What’s on</Label>
          <Input id="f-offer" value={form.offer} onChange={set('offer')} maxLength={120} placeholder="e.g. Spring colour special" required /></div>
        <div className="space-y-1.5"><Label htmlFor="f-terms">The exact terms</Label>
          <Textarea id="f-terms" rows={2} value={form.terms} onChange={set('terms')} maxLength={300} required placeholder="e.g. 20% off all colour services, Monday to Friday" />
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground"><ShieldCheck className="size-3.5" />The posts use these numbers word for word and never invent others.</p></div>
        <div className="space-y-2"><Label>Ends</Label>
          <div className="flex gap-1.5 overflow-x-auto pb-1" role="radiogroup" aria-label="End date">
            {days.map(d => (
              <button key={d} type="button" role="radio" aria-checked={form.ends_on === d} onClick={() => setForm(f => ({ ...f, ends_on: d }))}
                className={cn('flex shrink-0 flex-col items-center rounded-lg border px-3 py-1.5 text-xs transition-colors', form.ends_on === d ? 'border-brand bg-brand text-brand-foreground' : 'hover:bg-subtle')}>
                <span className="font-medium">{d === today ? 'Today' : dayLabel(d, { weekday: 'short' })}</span>
                <span className={cn('text-[11px]', form.ends_on === d ? 'opacity-80' : 'text-muted-foreground')}>{dayLabel(d, { day: 'numeric', month: 'short' })}</span>
              </button>
            ))}
          </div>
          <p className="text-xs text-muted-foreground">{count} post{count === 1 ? '' : 's'}, one a day from today.</p></div>
        <div className="space-y-2"><Label>Where</Label>
          <div className="flex flex-wrap gap-2">
            {PLATFORMS.map(([id, label]) => {
              const on = form.platforms.includes(id)
              return (
                <button key={id} type="button" aria-pressed={on} onClick={() => setForm(f => ({ ...f, platforms: on ? f.platforms.filter(p => p !== id) : [...f.platforms, id] }))}
                  className={cn('rounded-full border px-3 py-1.5 text-sm transition-colors', on ? 'border-brand bg-brand-soft text-brand dark:bg-brand/20 dark:text-brand-bright' : 'text-muted-foreground hover:text-foreground')}>{label}</button>
              )
            })}
          </div></div>
        <div className="space-y-1.5"><Label htmlFor="f-claim">How to claim <span className="font-normal text-muted-foreground">(optional)</span></Label>
          <Input id="f-claim" value={form.how_to_claim} onChange={set('how_to_claim')} maxLength={200} placeholder="e.g. Mention FLASH when you book" /></div>
        <div className="flex items-center justify-end gap-3 border-t pt-5">
          {status === 'writing' && <span className="text-sm text-muted-foreground">{note}</span>}
          <Button type="submit" size="lg" disabled={status === 'writing' || !form.offer.trim() || !form.terms.trim() || !form.platforms.length}>
            {status === 'writing' ? <Loader2 className="animate-spin" /> : <Zap />}Write the offer
          </Button>
        </div>
      </form>
    </div>
  )
}
