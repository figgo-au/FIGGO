import { useState } from 'react'
import { Loader2, Plus, Trash2 } from 'lucide-react'
import { PageHeader, Section } from '@/components/crm/common'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Switch } from '@/components/ui/switch'
import { api } from '@/lib/api'
import { useCrmMutation, useCrmSettings } from '@/lib/crm/api'
import type { BookingKind, CrmSettings } from '@/lib/crm/types'

// When the business can be booked, and what for. The AI only ever offers times inside
// these hours, so this page is what keeps it from booking a Sunday you're closed.

const DAYS: [keyof CrmSettings['hours'], string][] = [
  ['mon', 'Monday'], ['tue', 'Tuesday'], ['wed', 'Wednesday'], ['thu', 'Thursday'], ['fri', 'Friday'], ['sat', 'Saturday'], ['sun', 'Sunday'],
]

export function HoursTab() {
  const conf = useCrmSettings()
  return (
    <div className="mx-auto max-w-5xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Settings" title="Hours & bookings" description="Your opening hours and what customers can book. The AI never offers a time outside these." />
      {conf.isPending || !conf.data ? <Skeleton className="mt-8 h-96 rounded-xl" /> : <Editor key={JSON.stringify(conf.data.hours) + JSON.stringify(conf.data.booking)} conf={conf.data} />}
    </div>
  )
}

function Editor({ conf }: { conf: CrmSettings }) {
  const [hours, setHours] = useState(conf.hours)
  const [kinds, setKinds] = useState<BookingKind[]>(conf.booking.kinds)
  const [rules, setRules] = useState({ buffer_minutes: conf.booking.buffer_minutes, lead_minutes: conf.booking.lead_minutes, horizon_days: conf.booking.horizon_days })
  const save = useCrmMutation((patch: Partial<CrmSettings>) => api('/api/crm/settings', { method: 'PUT', json: patch }), { success: 'Saved' })
  const dirty = JSON.stringify(hours) !== JSON.stringify(conf.hours) || JSON.stringify(kinds) !== JSON.stringify(conf.booking.kinds)
    || rules.buffer_minutes !== conf.booking.buffer_minutes || rules.lead_minutes !== conf.booking.lead_minutes || rules.horizon_days !== conf.booking.horizon_days

  const setSpan = (day: keyof CrmSettings['hours'], i: number, j: 0 | 1, v: string) =>
    setHours(h => ({ ...h, [day]: h[day].map((s, k) => k === i ? (j === 0 ? [v, s[1]] : [s[0], v]) as [string, string] : s) }))

  return (
    <div className="mt-8 space-y-6">
      <Section title="Opening hours" description="Times are in your business's own timezone, and stay put when daylight saving changes.">
        <div className="divide-y">
          {DAYS.map(([d, name]) => (
            <div key={d} className="flex flex-wrap items-center gap-3 py-2.5">
              <label className="flex w-36 items-center gap-3 text-sm font-medium">
                <Switch checked={hours[d].length > 0} onCheckedChange={on => setHours(h => ({ ...h, [d]: on ? [['09:00', '17:00']] : [] }))} aria-label={`Open on ${name}`} />{name}
              </label>
              {hours[d].length === 0 ? <span className="text-sm text-muted-foreground">Closed</span> : (
                <div className="flex flex-wrap items-center gap-2">
                  {hours[d].map(([o, c], i) => (
                    <span key={i} className="flex items-center gap-1.5">
                      <Input type="time" value={o} onChange={e => setSpan(d, i, 0, e.target.value)} className="h-8 w-[8.5rem]" aria-label={`${name} opens`} />
                      <span className="text-muted-foreground">to</span>
                      <Input type="time" value={c} onChange={e => setSpan(d, i, 1, e.target.value)} className="h-8 w-[8.5rem]" aria-label={`${name} closes`} />
                      {hours[d].length > 1 && <Button variant="ghost" size="icon-sm" onClick={() => setHours(h => ({ ...h, [d]: h[d].filter((_, k) => k !== i) }))} aria-label="Remove these hours"><Trash2 /></Button>}
                    </span>
                  ))}
                  {hours[d].length < 3 && <Button variant="ghost" size="sm" onClick={() => setHours(h => ({ ...h, [d]: [...h[d], ['13:00', '17:00']] }))}><Plus />Split shift</Button>}
                </div>
              )}
            </div>
          ))}
        </div>
      </Section>

      <Section title="What people can book" description="How long each takes, and whether the AI may book it without you.">
        <ul className="space-y-2">
          {kinds.map((k, i) => (
            <li key={i} className="grid grid-cols-[minmax(0,1fr)_6rem_auto_auto] items-center gap-2 sm:gap-3">
              <Input value={k.label} onChange={e => setKinds(ks => ks.map((x, j) => j === i ? { ...x, label: e.target.value } : x))} aria-label="Booking name" className="h-8" />
              <label className="relative"><Input type="number" min={5} max={480} step={5} value={k.minutes}
                onChange={e => setKinds(ks => ks.map((x, j) => j === i ? { ...x, minutes: Number(e.target.value) } : x))} aria-label="Minutes" className="h-8 pr-9" />
                <span className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">min</span></label>
              <label className="flex items-center gap-2 text-xs text-muted-foreground" title="Let the AI book this without asking you">
                <Switch checked={k.self_book} onCheckedChange={v => setKinds(ks => ks.map((x, j) => j === i ? { ...x, self_book: v } : x))} aria-label={`AI can book ${k.label}`} /><span className="hidden sm:inline">AI can book</span>
              </label>
              <Button variant="ghost" size="icon-sm" disabled={kinds.length <= 1} onClick={() => setKinds(ks => ks.filter((_, j) => j !== i))} aria-label={`Remove ${k.label}`}><Trash2 /></Button>
            </li>
          ))}
        </ul>
        <Button variant="outline" size="sm" className="mt-3" onClick={() => setKinds(ks => [...ks, { id: `type_${Date.now().toString(36)}`, label: 'New booking type', minutes: 30, self_book: true }])}><Plus />Add a type</Button>
      </Section>

      <Section title="Booking rules">
        <div className="grid gap-4 sm:grid-cols-3">
          <NumberField label="Gap after each booking" suffix="min" value={rules.buffer_minutes} onChange={v => setRules(r => ({ ...r, buffer_minutes: v }))} />
          <NumberField label="Earliest bookable" suffix="min from now" value={rules.lead_minutes} onChange={v => setRules(r => ({ ...r, lead_minutes: v }))} />
          <NumberField label="Book up to" suffix="days ahead" value={rules.horizon_days} onChange={v => setRules(r => ({ ...r, horizon_days: v }))} />
        </div>
      </Section>

      <div className="sticky bottom-0 -mx-4 flex items-center justify-end gap-3 border-t bg-background/90 px-4 py-3 backdrop-blur sm:-mx-8 sm:px-8">
        <span className="text-xs text-muted-foreground">{dirty ? 'Unsaved changes' : 'All changes saved'}</span>
        <Button disabled={!dirty || save.isPending}
          onClick={() => save.mutate({ hours, booking: { ...conf.booking, ...rules, kinds } })}>
          {save.isPending && <Loader2 className="animate-spin" />}Save changes
        </Button>
      </div>
    </div>
  )
}

function NumberField({ label, suffix, value, onChange }: { label: string; suffix: string; value: number; onChange: (v: number) => void }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <span className="flex items-center gap-2"><Input type="number" min={0} value={value} onChange={e => onChange(Number(e.target.value))} className="h-8 w-24" /><span className="text-xs text-muted-foreground">{suffix}</span></span>
    </label>
  )
}
