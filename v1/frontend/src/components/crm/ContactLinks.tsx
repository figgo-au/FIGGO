import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CalendarPlus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useContact, useContactBookings, useConversations } from '@/lib/crm/api'
import { ago } from '@/lib/crm/format'
import { localTime } from '@/lib/crm/dates'
import { useBusiness } from '@/lib/queries'
import { cn } from '@/lib/utils'
import { BookingDialog } from './BookingDialog'
import { ChannelBadge } from './common'

// Everything linked to one contact that has its own screen: bookings, conversations and
// calls, each with a way to act on it from here.

export function ContactLinks({ contactId }: { contactId: string }) {
  return (
    <>
      <ContactConversations contactId={contactId} />
      <ContactBookings contactId={contactId} />
    </>
  )
}

function ContactConversations({ contactId }: { contactId: string }) {
  const q = useConversations({ contact_id: contactId })
  const rows = q.data?.conversations ?? []
  if (!rows.length) return null
  return (
    <section className="rounded-xl border bg-card p-5">
      <h2 className="text-sm font-semibold">Conversations</h2>
      <ul className="mt-3 space-y-2">
        {rows.map(c => (
          <li key={c.id}>
            <Link to={`/app/inbox/${c.id}`} className="block rounded-lg border px-3 py-2 text-sm hover:bg-subtle">
              <span className="flex items-center justify-between gap-2"><ChannelBadge channel={c.channel} /><span className="text-xs text-muted-foreground">{ago(c.updated_at)}</span></span>
              <span className="mt-1 line-clamp-2 block text-muted-foreground">{c.summary || c.last_message?.body}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

function ContactBookings({ contactId }: { contactId: string }) {
  const q = useContactBookings(contactId)
  const contact = useContact(contactId)
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'
  const [open, setOpen] = useState(false)
  const [now] = useState(() => Date.now())
  const rows = (q.data?.bookings ?? []).filter(b => b.status !== 'cancelled')
  const upcoming = rows.filter(b => new Date(b.ends_at).getTime() >= now)
  const past = rows.filter(b => new Date(b.ends_at).getTime() < now).slice(-3).reverse()
  return (
    <section className="rounded-xl border bg-card p-5">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Bookings</h2>
        <Button size="sm" variant="outline" onClick={() => setOpen(true)}><CalendarPlus />Book</Button>
      </div>
      {rows.length === 0 ? <p className="mt-2 text-sm text-muted-foreground">Nothing booked yet.</p> : (
        <ul className="mt-3 space-y-2">
          {[...upcoming, ...past].map(b => (
            <li key={b.id}>
              <Link to="/app/bookings" className={cn('block rounded-lg border px-3 py-2 text-sm hover:bg-subtle', b.status !== 'confirmed' && 'opacity-60')}>
                <span className="font-medium">{b.kind_label}</span>
                <span className="block text-xs text-muted-foreground">{b.label} – {localTime(b.ends_at, tz)}{b.status !== 'confirmed' ? ` · ${b.status.replace('_', '-')}` : ''}{b.member ? ` · with ${b.member.name}` : ''}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {contact.data && <BookingDialog open={open} onOpenChange={setOpen} contact={contact.data} />}
    </section>
  )
}
