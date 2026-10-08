import { useMemo, useState, type FormEvent } from 'react'
import { CalendarX2, Loader2, Search, UserPlus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useAvailability, useContacts, useCrmMutation, useCrmSettings, useTeam } from '@/lib/crm/api'
import { addDays, dayLabel, localTime, todayIn } from '@/lib/crm/dates'
import type { Booking, Contact } from '@/lib/crm/types'
import { useBusiness } from '@/lib/queries'
import { cn } from '@/lib/utils'
import { ContactAvatar } from './common'

// Book someone in: who, what, when. "When" shows only the times that are actually free
// (opening hours, buffers and other bookings already counted), the same list the AI
// offers customers. Staff can still type any time for the odd out-of-hours visit.

type Who = Pick<Contact, 'id' | 'name' | 'phone_display'>

export function BookingDialog({ open, onOpenChange, contact, onBooked }: {
  open: boolean; onOpenChange: (v: boolean) => void; contact?: Who | null; onBooked?: (b: Booking) => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>New booking</DialogTitle>
          <DialogDescription>Only free times are shown. Your opening hours and the gap between bookings are already counted.</DialogDescription>
        </DialogHeader>
        {/* Mounted only while open, so every opening starts from a clean form. */}
        <BookingForm contact={contact ?? null} close={() => onOpenChange(false)} onBooked={onBooked} />
      </DialogContent>
    </Dialog>
  )
}

function BookingForm({ contact, close, onBooked }: { contact: Who | null; close: () => void; onBooked?: (b: Booking) => void }) {
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'
  const conf = useCrmSettings()
  const team = useTeam()
  const kinds = conf.data?.booking.kinds ?? []
  const [kind, setKind] = useState('')
  const [who, setWho] = useState<Who | null>(contact)
  const [newPerson, setNewPerson] = useState(false)
  const [person, setPerson] = useState({ name: '', phone: '' })
  const [q, setQ] = useState('')
  const [day, setDay] = useState(() => todayIn(tz))
  const [slot, setSlot] = useState<string | null>(null)
  const [custom, setCustom] = useState('')
  const [memberId, setMemberId] = useState('')
  const [notes, setNotes] = useState('')

  const effectiveKind = kind || kinds[0]?.id
  const avail = useAvailability(effectiveKind, day, 1, memberId || undefined)
  const matches = useContacts({ q, limit: 5 })
  const book = useCrmMutation((body: Record<string, unknown>) => api<Booking>('/api/bookings', { method: 'POST', json: body }),
    { success: b => `Booked: ${b.label}`, onSuccess: b => { close(); onBooked?.(b) } })

  const ready = (who || (newPerson && (person.name.trim() || person.phone.trim()))) && effectiveKind && (slot || custom)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!ready) return
    book.mutate({
      kind: effectiveKind, member_id: memberId || null, notes: notes || null,
      ...(who ? { contact_id: who.id } : { new_contact: { name: person.name || null, phone: person.phone || null } }),
      ...(slot ? { start: slot } : { date: day, time: custom }),
    })
  }
  const days = useMemo(() => Array.from({ length: 14 }, (_, i) => addDays(todayIn(tz), i)), [tz])

  return (
        <form onSubmit={submit} className="space-y-5">
          <div className="space-y-2">
            <Label>Who</Label>
            {who ? (
              <div className="flex items-center gap-3 rounded-lg border bg-subtle px-3 py-2">
                <ContactAvatar name={who.name} id={who.id} className="size-8" />
                <span className="min-w-0 flex-1 truncate text-sm font-medium">{who.name || who.phone_display}</span>
                {!contact && <Button type="button" variant="ghost" size="sm" onClick={() => setWho(null)}>Change</Button>}
              </div>
            ) : newPerson ? (
              <div className="grid gap-2 sm:grid-cols-2">
                <Input placeholder="Name" value={person.name} onChange={e => setPerson(p => ({ ...p, name: e.target.value }))} aria-label="Name" autoFocus />
                <Input placeholder="Mobile" type="tel" value={person.phone} onChange={e => setPerson(p => ({ ...p, phone: e.target.value }))} aria-label="Mobile" />
                <button type="button" onClick={() => setNewPerson(false)} className="text-left text-xs text-muted-foreground hover:text-foreground sm:col-span-2">← Pick an existing contact instead</button>
              </div>
            ) : (
              <div className="space-y-2">
                <label className="relative block">
                  <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
                  <Input value={q} onChange={e => setQ(e.target.value)} placeholder="Search contacts by name or number" className="pl-9" aria-label="Search contacts" />
                </label>
                <ul className="max-h-40 overflow-y-auto rounded-lg border">
                  {(matches.data?.contacts ?? []).map(c => (
                    <li key={c.id}>
                      <button type="button" onClick={() => setWho(c)} className="flex w-full items-center gap-3 px-3 py-2 text-left text-sm hover:bg-subtle">
                        <ContactAvatar name={c.name} id={c.id} className="size-7 text-[10px]" />
                        <span className="min-w-0 flex-1 truncate">{c.name || c.phone_display}</span>
                        <span className="text-xs text-muted-foreground">{c.phone_display}</span>
                      </button>
                    </li>
                  ))}
                  <li><button type="button" onClick={() => setNewPerson(true)} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-brand hover:bg-subtle"><UserPlus className="size-4" />Someone new</button></li>
                </ul>
              </div>
            )}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="b-kind">What</Label>
              <select id="b-kind" value={effectiveKind ?? ''} onChange={e => { setKind(e.target.value); setSlot(null) }} className="h-9 w-full rounded-md border bg-background px-2 text-sm">
                {kinds.map(k => <option key={k.id} value={k.id}>{k.label} ({k.minutes} min)</option>)}
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="b-member">With</Label>
              <select id="b-member" value={memberId} onChange={e => { setMemberId(e.target.value); setSlot(null) }} className="h-9 w-full rounded-md border bg-background px-2 text-sm">
                <option value="">Anyone</option>
                {team.data?.members.filter(m => m.active).map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </div>
          </div>

          <div className="space-y-2">
            <Label>When</Label>
            <div className="flex gap-1.5 overflow-x-auto pb-1" role="group" aria-label="Day">
              {days.map(d => (
                <button key={d} type="button" aria-pressed={d === day} onClick={() => { setDay(d); setSlot(null) }}
                  className={cn('flex shrink-0 flex-col items-center rounded-lg border px-2.5 py-1.5 text-xs transition-colors',
                    d === day ? 'border-brand bg-brand text-brand-foreground' : 'bg-card hover:bg-subtle')}>
                  <span className="font-medium">{dayLabel(d, { weekday: 'short' })}</span>
                  <span className={cn('text-[11px]', d === day ? 'opacity-80' : 'text-muted-foreground')}>{dayLabel(d, { day: 'numeric', month: 'short' })}</span>
                </button>
              ))}
            </div>
            {avail.isPending ? <div className="grid h-16 place-items-center"><Loader2 className="size-4 animate-spin text-muted-foreground" /></div> : (
              (avail.data?.slots.length ?? 0) === 0 ? (
                <p className="flex items-center gap-2 rounded-lg bg-subtle px-3 py-3 text-sm text-muted-foreground"><CalendarX2 className="size-4" />No free times on {dayLabel(day)}. Try another day.</p>
              ) : (
                <div className="grid grid-cols-4 gap-1.5 sm:grid-cols-6" role="radiogroup" aria-label="Time">
                  {avail.data!.slots.map(s => (
                    <button key={s.token} type="button" role="radio" aria-checked={slot === s.start} onClick={() => { setSlot(s.start); setCustom('') }}
                      className={cn('rounded-md border px-2 py-1.5 text-sm tabular-nums transition-colors',
                        slot === s.start ? 'border-brand bg-brand text-brand-foreground' : 'hover:border-brand/50 hover:bg-brand-soft dark:hover:bg-brand/15')}>
                      {localTime(s.start, tz)}
                    </button>
                  ))}
                </div>
              )
            )}
            <details className="text-xs text-muted-foreground">
              <summary className="cursor-pointer select-none hover:text-foreground">A time outside these?</summary>
              <div className="mt-2 flex items-center gap-2">
                <Input type="time" value={custom} onChange={e => { setCustom(e.target.value); setSlot(null) }} className="h-8 w-32" aria-label="Custom time" />
                <span>on {dayLabel(day)}. Still refused if it clashes with another booking.</span>
              </div>
            </details>
          </div>

          <div className="space-y-1.5"><Label htmlFor="b-notes">Notes</Label><Textarea id="b-notes" rows={2} value={notes} onChange={e => setNotes(e.target.value)} placeholder="Address, access, what they want to see…" /></div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={close}>Cancel</Button>
            <Button type="submit" disabled={!ready || book.isPending}>{book.isPending && <Loader2 className="animate-spin" />}Book</Button>
          </DialogFooter>
        </form>
  )
}
