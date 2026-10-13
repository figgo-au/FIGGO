import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bot, CalendarCheck, CalendarDays, ChevronLeft, ChevronRight, Loader2, Phone, Plus, UserRound } from 'lucide-react'
import { BookingDialog } from '@/components/crm/BookingDialog'
import { EmptyState, PageHeader } from '@/components/crm/common'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { useAvailability, useBookings, useCrmMutation } from '@/lib/crm/api'
import { addDays, dayLabel, localDay, localTime, todayIn, weekStart } from '@/lib/crm/dates'
import type { Booking } from '@/lib/crm/types'
import { useBusiness } from '@/lib/queries'
import { cn } from '@/lib/utils'

// Every booking in one week: inspections, appointments, call-backs, whoever made them
// (the team, or the AI in a chat or on a call). The same calendar the AI books into.

const VIA: Record<Booking['created_via'], { label: string; Icon: typeof Bot }> = {
  staff: { label: 'Booked by the team', Icon: UserRound },
  ai_chat: { label: 'Booked by the AI in a chat', Icon: Bot },
  ai_voice: { label: 'Booked by the AI on a call', Icon: Phone },
  customer: { label: 'Booked by the customer', Icon: UserRound },
}

export function BookingsPage() {
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'
  const today = todayIn(tz)
  const [anchor, setAnchor] = useState(() => weekStart(today))
  const [creating, setCreating] = useState(false)
  const [open, setOpen] = useState<Booking | null>(null)
  const end = addDays(anchor, 7)
  const q = useBookings(anchor, end)
  const days = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(anchor, i)), [anchor])
  const live = (q.data?.bookings ?? []).filter(b => b.status !== 'cancelled')
  const byDay = (d: string) => live.filter(b => localDay(b.starts_at, tz) === d)
  const weekLabel = `${dayLabel(anchor, { day: 'numeric', month: 'short' })} – ${dayLabel(addDays(anchor, 6), { day: 'numeric', month: 'short', year: 'numeric' })}`

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Customers" title="Bookings"
        description="Inspections, appointments and call-backs, whether you booked them or the AI did."
        actions={<Button onClick={() => setCreating(true)}><Plus />New booking</Button>} />

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1">
          <Button variant="outline" size="icon" onClick={() => setAnchor(a => addDays(a, -7))} aria-label="Previous week"><ChevronLeft /></Button>
          <Button variant="outline" size="icon" onClick={() => setAnchor(a => addDays(a, 7))} aria-label="Next week"><ChevronRight /></Button>
          <Button variant="ghost" onClick={() => setAnchor(weekStart(today))} disabled={anchor === weekStart(today)}>This week</Button>
        </div>
        <p className="text-sm font-medium">{weekLabel}{q.isFetching && <Loader2 className="ml-2 inline size-3.5 animate-spin text-muted-foreground" />}</p>
      </div>

      {q.isPending ? <Skeleton className="mt-4 h-96 rounded-xl" /> : (
        <>
          {/* Desktop: seven columns. */}
          <div className="mt-4 hidden grid-cols-7 overflow-hidden rounded-xl border bg-card lg:grid">
            {days.map(d => (
              <div key={d} className={cn('min-h-80 border-r last:border-r-0', d === today && 'bg-brand-soft/40 dark:bg-brand/5')}>
                <div className="border-b px-3 py-2">
                  <p className={cn('text-xs font-medium', d === today ? 'text-brand dark:text-brand-bright' : 'text-muted-foreground')}>{dayLabel(d, { weekday: 'short' })}</p>
                  <p className="text-lg font-semibold tabular-nums">{dayLabel(d, { day: 'numeric' })}</p>
                </div>
                <div className="space-y-1.5 p-2">
                  {byDay(d).map(b => <BookingCard key={b.id} b={b} tz={tz} onOpen={() => setOpen(b)} />)}
                </div>
              </div>
            ))}
          </div>
          {/* Phones and tablets: a list by day. */}
          <div className="mt-4 space-y-4 lg:hidden">
            {live.length === 0 && <EmptyState icon={CalendarDays} title="Nothing booked this week">Bookings made by you or by the AI appear here.</EmptyState>}
            {days.filter(d => byDay(d).length).map(d => (
              <section key={d}>
                <h2 className={cn('mb-2 text-sm font-semibold', d === today && 'text-brand dark:text-brand-bright')}>{d === today ? 'Today' : dayLabel(d, { weekday: 'long', day: 'numeric', month: 'short' })}</h2>
                <div className="space-y-2">{byDay(d).map(b => <BookingCard key={b.id} b={b} tz={tz} onOpen={() => setOpen(b)} />)}</div>
              </section>
            ))}
          </div>
          {live.length === 0 && <p className="mt-4 hidden text-center text-sm text-muted-foreground lg:block">Nothing booked this week yet.</p>}
        </>
      )}
      <BookingDialog open={creating} onOpenChange={setCreating} />
      <BookingDetail booking={open} tz={tz} onClose={() => setOpen(null)} />
    </div>
  )
}

function BookingCard({ b, tz, onOpen }: { b: Booking; tz: string; onOpen: () => void }) {
  const ai = b.created_via.startsWith('ai')
  return (
    <button onClick={onOpen}
      className={cn('w-full rounded-lg border-l-[3px] bg-background p-2 text-left text-xs shadow-xs ring-1 ring-border transition-all hover:-translate-y-px hover:shadow-sm',
        b.status === 'completed' ? 'border-l-st-published opacity-75' : b.status === 'no_show' ? 'border-l-st-expired opacity-60' : ai ? 'border-l-pop' : 'border-l-brand')}>
      <p className="font-semibold tabular-nums">{localTime(b.starts_at, tz)}<span className="font-normal text-muted-foreground"> – {localTime(b.ends_at, tz)}</span></p>
      <p className="mt-0.5 truncate font-medium">{b.contact.name || b.contact.phone_display}</p>
      <p className="line-clamp-2 text-muted-foreground">{b.kind_label}{b.member ? ` · ${b.member.name.split(' ')[0]}` : ''}</p>
      {ai && <p className="mt-1 inline-flex items-center gap-1 text-[11px] text-pop-ink"><Bot className="size-3" />AI booked</p>}
    </button>
  )
}

function BookingDetail({ booking, tz, onClose }: { booking: Booking | null; tz: string; onClose: () => void }) {
  return (
    <Dialog open={!!booking} onOpenChange={o => !o && onClose()}>
      <DialogContent>
        {booking && <DetailBody b={booking} tz={tz} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function DetailBody({ b, tz, onClose }: { b: Booking; tz: string; onClose: () => void }) {
  const [moving, setMoving] = useState(false)
  const [day, setDay] = useState(localDay(b.starts_at, tz))
  const slots = useAvailability(moving ? b.kind : undefined, day, 1, b.member_id ?? undefined)
  const act = useCrmMutation((body: { path: string; method: string; json?: unknown }) => api<Booking>(body.path, { method: body.method, json: body.json }),
    { success: 'Updated', onSuccess: onClose })
  const via = VIA[b.created_via]
  const [now] = useState(() => Date.now())
  const past = new Date(b.ends_at).getTime() < now

  return (
    <>
      <DialogHeader>
        <DialogTitle>{b.kind_label}</DialogTitle>
        <DialogDescription>{b.label} – {localTime(b.ends_at, tz)}{b.status !== 'confirmed' && ` · ${b.status.replace('_', '-')}`}</DialogDescription>
      </DialogHeader>
      <div className="space-y-3 text-sm">
        <Link to={`/app/contacts/${b.contact.id}`} onClick={onClose} className="flex items-center justify-between rounded-lg border px-3 py-2 hover:bg-subtle">
          <span><span className="font-medium">{b.contact.name || 'Unnamed contact'}</span><span className="block text-xs text-muted-foreground">{[b.contact.phone_display, b.contact.email].filter(Boolean).join(' · ')}</span></span>
          <ChevronRight className="size-4 text-muted-foreground" />
        </Link>
        {b.member && <p><span className="text-muted-foreground">With </span>{b.member.name}</p>}
        {b.notes && <p className="whitespace-pre-wrap rounded-lg bg-subtle px-3 py-2">{b.notes}</p>}
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground"><via.Icon className="size-3.5" />{via.label}</p>
      </div>
      {moving ? (
        <div className="space-y-2 border-t pt-3">
          <div className="flex items-center gap-2"><Input type="date" value={day} onChange={e => setDay(e.target.value)} className="h-8 w-44" aria-label="New date" /><span className="text-xs text-muted-foreground">Free times:</span></div>
          <div className="grid grid-cols-4 gap-1.5 sm:grid-cols-6">
            {slots.isPending ? <Loader2 className="size-4 animate-spin" /> : slots.data?.slots.length ? slots.data.slots.map(s => (
              <Button key={s.token} variant="outline" size="sm" disabled={act.isPending} onClick={() => act.mutate({ path: `/api/bookings/${b.id}`, method: 'PATCH', json: { start: s.start } })}>{localTime(s.start, tz)}</Button>
            )) : <p className="col-span-full text-xs text-muted-foreground">No free times that day.</p>}
          </div>
        </div>
      ) : b.status === 'confirmed' && (
        <div className="flex flex-wrap gap-2 border-t pt-3">
          <Button variant="outline" size="sm" onClick={() => setMoving(true)}><CalendarCheck />Move</Button>
          {past && <Button variant="outline" size="sm" onClick={() => act.mutate({ path: `/api/bookings/${b.id}`, method: 'PATCH', json: { status: 'completed' } })}>Mark done</Button>}
          {past && <Button variant="outline" size="sm" onClick={() => act.mutate({ path: `/api/bookings/${b.id}`, method: 'PATCH', json: { status: 'no_show' } })}>No-show</Button>}
          <Button variant="destructive" size="sm" className="sm:ml-auto" onClick={() => { if (window.confirm('Cancel this booking?')) act.mutate({ path: `/api/bookings/${b.id}/cancel`, method: 'POST' }) }}>Cancel booking</Button>
        </div>
      )}
    </>
  )
}
