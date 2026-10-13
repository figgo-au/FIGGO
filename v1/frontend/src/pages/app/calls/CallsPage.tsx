import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Bot, CalendarCheck, Loader2, Moon, Phone, PhoneCall, PhoneMissed, Plus, Sparkles } from 'lucide-react'
import { ClassificationBadge, CopyButton, EmptyState, PageHeader, UrlText } from '@/components/crm/common'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { useCrmMutation } from '@/lib/crm/api'
import { ago, fullTime } from '@/lib/crm/format'
import type { Classification } from '@/lib/crm/types'
import { useBusiness } from '@/lib/queries'
import { cn } from '@/lib/utils'

// Every call the AI answered: who, when, how long, what was said, its summary and verdict,
// and any booking it made. Calls after hours are the ones that used to go to voicemail.

export interface CallRow {
  id: string; provider: 'browser' | 'twilio'; status: 'in_progress' | 'completed' | 'missed' | 'failed'
  started_at: string; duration_s: number | null; after_hours: boolean; language: string | null; is_test: boolean
  transcript: { who: 'ai' | 'caller'; text: string; at: string }[]; summary: string | null
  report: { summary: string; key_details: string[]; recommended_next_action: string } | null
  classification: Classification; from_display: string
  contact: { id: string; name: string | null; phone_display: string; stage: string } | null
  booking: { id: string; starts_at: string; kind: string } | null
}

// How long a call lasted, in words: "3 min 12 s" can't be mistaken for a time of day.
const dur = (s: number | null) => s == null ? '—' : s >= 60 ? `${Math.floor(s / 60)} min${s % 60 ? ` ${s % 60} s` : ''}` : `${s} s`

export function CallsPage() {
  const q = useQuery({ queryKey: ['crm-calls'], queryFn: () => api<{ calls: CallRow[] }>('/api/calls'), refetchInterval: 15_000 })
  const [open, setOpen] = useState<CallRow | null>(null)
  const calls = q.data?.calls ?? []
  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Customers" title="Calls"
        description="Your AI receptionist answers the phone, qualifies the caller and books them in, day or night."
        actions={<Button render={<Link to="/app/calls/try" />} nativeButton={false}><PhoneCall />Try a call</Button>} />
      <div className="mt-8 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        {q.isPending ? <Skeleton className="h-80 rounded-xl" /> : calls.length === 0 ? (
          <EmptyState icon={Phone} title="No calls yet" action={<Button render={<Link to="/app/calls/try" />} nativeButton={false}><PhoneCall />Talk to your receptionist</Button>}>
            Try a call in your browser to hear how it answers. Once your phone line is connected, every call lands here with a summary.
          </EmptyState>
        ) : (
          <ul className="divide-y overflow-hidden rounded-xl border bg-card">
            {calls.map(c => (
              <li key={c.id}>
                <button onClick={() => setOpen(c)} className="flex w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-subtle sm:px-5">
                  <span className={cn('grid size-9 shrink-0 place-items-center rounded-full', c.status === 'missed' ? 'bg-st-failed-soft text-st-failed' : 'bg-brand-soft text-brand dark:bg-brand/20 dark:text-brand-bright')}>
                    {c.status === 'missed' ? <PhoneMissed className="size-4" /> : <Bot className="size-4" />}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">{c.contact?.name || c.from_display || 'Unknown caller'}{c.is_test && <span className="ml-2 rounded border px-1 text-[10px] font-normal text-muted-foreground">Test</span>}</span>
                    <span className="block truncate text-xs text-muted-foreground">{c.summary || (c.status === 'missed' ? 'Hung up before speaking' : c.status === 'in_progress' ? 'On the line now' : 'No summary')}</span>
                  </span>
                  <span className="hidden flex-col items-end gap-1 sm:flex">
                    <ClassificationBadge value={c.classification} />
                    <span className="flex items-center gap-2 text-xs text-muted-foreground">
                      {c.after_hours && <span className="inline-flex items-center gap-1"><Moon className="size-3" />After hours</span>}
                      {c.booking && <span className="inline-flex items-center gap-1 text-st-published"><CalendarCheck className="size-3" />Booked</span>}
                    </span>
                  </span>
                  <span className="w-20 shrink-0 text-right text-xs text-muted-foreground"><span className="block">{ago(c.started_at)}</span><span className="tabular-nums">{dur(c.duration_s)}</span></span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <PhoneLine />
      </div>
      <CallSheet call={open} onClose={() => setOpen(null)} />
    </div>
  )
}

function CallSheet({ call, onClose }: { call: CallRow | null; onClose: () => void }) {
  const tz = useBusiness().data?.profile.timezone
  return (
    <Sheet open={!!call} onOpenChange={o => !o && onClose()}>
      <SheetContent side="right" className="w-full gap-0 overflow-y-auto p-0 data-[side=right]:sm:max-w-lg">
        {call && (
          <>
            <SheetHeader className="border-b p-5">
              <SheetTitle>{call.contact?.name || call.from_display || 'Caller'}</SheetTitle>
              <SheetDescription>{fullTime(call.started_at, tz)} · {dur(call.duration_s)}{call.after_hours ? ' · after hours' : ''}{call.provider === 'browser' ? ' · test call' : ''}</SheetDescription>
            </SheetHeader>
            <div className="space-y-5 p-5">
              {call.report && (
                <div className="rounded-lg border p-3">
                  <p className="flex items-center gap-1.5 text-xs font-semibold"><Sparkles className="size-3.5 text-brand" />AI summary</p>
                  <p className="mt-1.5 text-sm">{call.report.summary}</p>
                  {call.report.key_details.length > 0 && <ul className="mt-1.5 list-disc pl-4 text-xs text-muted-foreground">{call.report.key_details.map(d => <li key={d}>{d}</li>)}</ul>}
                  <p className="mt-1.5 text-xs"><span className="font-medium">Next: </span>{call.report.recommended_next_action}</p>
                  <ClassificationBadge value={call.classification} className="mt-2" />
                </div>
              )}
              <div className="flex flex-wrap gap-2">
                {call.contact && <Button size="sm" variant="outline" render={<Link to={`/app/contacts/${call.contact.id}`} />} nativeButton={false}>Open contact</Button>}
                {call.booking && <Button size="sm" variant="outline" render={<Link to="/app/bookings" />} nativeButton={false}><CalendarCheck />{fullTime(call.booking.starts_at, tz)}</Button>}
                {call.contact?.phone_display && <Button size="sm" variant="outline" render={<a href={`tel:${call.contact.phone_display.replace(/[^\d+]/g, '')}`} />} nativeButton={false}><Phone />Call back</Button>}
              </div>
              <div>
                <p className="text-xs font-medium text-muted-foreground">Transcript</p>
                <ol className="mt-2 space-y-2">
                  {call.transcript.map((t, i) => (
                    <li key={i} className={cn('flex', t.who === 'caller' ? 'justify-start' : 'justify-end')}>
                      <span className={cn('max-w-[85%] rounded-2xl px-3 py-2 text-sm', t.who === 'caller' ? 'rounded-bl-md bg-muted' : 'rounded-br-md bg-brand-soft dark:bg-brand/20')}>
                        <span className="mb-0.5 block text-[10px] text-muted-foreground">{t.who === 'caller' ? 'Caller' : 'AI receptionist'}</span>{t.text}
                      </span>
                    </li>
                  ))}
                </ol>
                <p className="mt-3 text-[11px] text-muted-foreground">Calls aren’t recorded. This is what was heard and said.</p>
              </div>
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  )
}

interface NumbersInfo { numbers: { id: string; e164: string; display: string; language: string; voice_enabled: boolean }[]; twilio_configured: boolean; webhook_url: string; status_url: string; app_url_set: boolean }

function PhoneLine() {
  const q = useQuery({ queryKey: ['crm-numbers'], queryFn: () => api<NumbersInfo>('/api/phone-numbers') })
  const [num, setNum] = useState('')
  const add = useCrmMutation((n: string) => api('/api/phone-numbers', { method: 'POST', json: { number: n } }), { success: 'Number added', onSuccess: () => { setNum(''); void q.refetch() } })
  const submit = (e: FormEvent) => { e.preventDefault(); if (num.trim()) add.mutate(num.trim()) }
  const d = q.data
  return (
    <section className="rounded-xl border bg-card p-5">
      <h2 className="flex items-center gap-2 text-sm font-semibold"><Phone className="size-4 text-brand" />Your phone line</h2>
      {!d ? <Loader2 className="mt-3 size-4 animate-spin text-muted-foreground" /> : (
        <>
          {d.numbers.length > 0 && (
            <ul className="mt-3 space-y-1.5">{d.numbers.map(n => <li key={n.id} className="flex items-center justify-between rounded-md bg-subtle px-3 py-2 text-sm"><span className="font-medium tabular-nums">{n.display}</span><span className={cn('text-xs', d.twilio_configured ? 'text-st-published' : 'text-st-awaiting')}>{d.twilio_configured ? 'Answering' : 'Waiting for Twilio'}</span></li>)}</ul>
          )}
          {!d.twilio_configured ? (
            <p className="mt-3 text-sm text-muted-foreground">Real calls need a Twilio number (about A$6 a month plus call time). Once it’s connected, set its voice webhook to:</p>
          ) : <p className="mt-3 text-sm text-muted-foreground">Twilio is connected. Each number’s voice webhook should be:</p>}
          <p className="mt-2 rounded-md bg-subtle px-2.5 py-1.5 font-mono text-[11px]"><UrlText url={d.webhook_url} /></p>
          <CopyButton text={d.webhook_url} label="Copy webhook" what="the address" className="mt-2" />
          <p className="mt-3 text-[11px] text-muted-foreground">Status callback:</p>
          <p className="mt-1 rounded-md bg-subtle px-2.5 py-1.5 font-mono text-[11px]"><UrlText url={d.status_url} /></p>
          <CopyButton text={d.status_url} label="Copy status callback" what="the address" className="mt-2" />
          <form onSubmit={submit} className="mt-4 flex gap-2">
            <Input value={num} onChange={e => setNum(e.target.value)} placeholder="Your Twilio number" className="h-8" aria-label="Phone number" />
            <Button size="sm" type="submit" disabled={!num.trim() || add.isPending}>{add.isPending ? <Loader2 className="animate-spin" /> : <Plus />}Add</Button>
          </form>
          <p className="mt-3 text-[11px] text-muted-foreground">Or forward your existing number to it when you’re busy or closed, and the AI catches the calls you’d have missed.</p>
        </>
      )}
    </section>
  )
}
