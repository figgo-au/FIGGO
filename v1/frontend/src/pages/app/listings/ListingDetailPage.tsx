import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Bath, BedDouble, BellRing, Building2, CalendarCheck, Car, Check, Loader2, Megaphone, Pencil, Phone, ShieldCheck, Trash2, Users } from 'lucide-react'
import { toast } from 'sonner'
import { ContactAvatar, EmptyState, Section, StageBadge } from '@/components/crm/common'
import { ListingDialog } from '@/components/crm/ListingDialog'
import { ListingStatusBadge } from '@/components/crm/ListingStatusBadge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { resetChat, sendMessage, useChat } from '@/lib/chat'
import { useCrmMutation } from '@/lib/crm/api'
import { ago } from '@/lib/crm/format'
import { alertSummary, LISTING_STATUS_LABEL, useListing, type AlertCounts, type Listing, type ListingDetail, type ListingStatus } from '@/lib/crm/realEstate'
import { cn } from '@/lib/utils'

// One listing: what the AI knows about it, who's looking for a place like it (and whether
// they've been told), and the inspections booked. Going live tells the people who agreed
// to hear about new listings: by message if their chat is still open, otherwise as a call
// for the team to make.

const STATUSES: ListingStatus[] = ['draft', 'available', 'under_offer', 'sold', 'leased', 'withdrawn']
const CHANNEL_NAME: Record<string, string> = { instagram_dm: 'Instagram', facebook_dm: 'Facebook', whatsapp: 'WhatsApp' }

export function ListingDetailPage() {
  const { id } = useParams()
  const q = useListing(id)
  const [editing, setEditing] = useState(false)
  const navigate = useNavigate()

  if (q.isPending) return <div className="mx-auto max-w-6xl px-4 py-10 sm:px-8"><Skeleton className="h-96 rounded-xl" /></div>
  if (!q.data) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-8">
        <EmptyState icon={Building2} title="Listing not found" action={<Button render={<Link to="/app/listings" />} nativeButton={false}>Back to listings</Button>}>
          It may have been deleted.
        </EmptyState>
      </div>
    )
  }
  const { listing: l } = q.data
  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 sm:py-10">
      <Link to="/app/listings" className="-my-2 inline-flex items-center gap-1 py-2 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" />Listings</Link>
      <header className="mt-3 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            {l.type === 'for_sale' ? 'For sale' : 'For rent'} · {l.suburb}
            {l.is_sample && <span className="rounded border px-1 text-[10px]">Sample</span>}
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">{l.address}</h1>
          <div className="mt-2 flex items-center gap-2"><ListingStatusBadge status={l.status} />{l.listed_at && <span className="text-xs text-muted-foreground">Listed {ago(l.listed_at)}</span>}</div>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <StatusSelect l={l} />
          <Promote l={l} />
          <Button variant="outline" onClick={() => setEditing(true)}><Pencil />Edit</Button>
        </div>
      </header>

      <div className="mt-8 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_24rem]">
        <Details l={l} />
        <div className="space-y-6">
          <People d={q.data} />
          <Inspections d={q.data} />
          <Remove l={l} onDone={() => navigate('/app/listings')} />
        </div>
      </div>
      <ListingDialog open={editing} onOpenChange={setEditing} listing={l} />
    </div>
  )
}

function StatusSelect({ l }: { l: Listing }) {
  const change = useCrmMutation((status: ListingStatus) => api<{ listing: Listing; alerts: AlertCounts | null }>(`/api/listings/${l.id}`, { method: 'PATCH', json: { status } }), {
    onSuccess: (r, status) => {
      const sent = alertSummary(r.alerts)
      toast.success(`Now ${LISTING_STATUS_LABEL[status].toLowerCase()}`, sent ? { description: sent } : undefined)
    },
  })
  return (
    <label className="relative">
      <span className="sr-only">Status</span>
      <select value={l.status} disabled={change.isPending} onChange={e => change.mutate(e.target.value as ListingStatus)}
        className="h-9 rounded-md border bg-background pl-2 pr-7 text-sm">
        {STATUSES.map(s => <option key={s} value={s}>{LISTING_STATUS_LABEL[s]}</option>)}
      </select>
    </label>
  )
}

/** Start a campaign for this listing: the details become the brief, typed into New campaign. */
function Promote({ l }: { l: Listing }) {
  const qc = useQueryClient()
  const chat = useChat()
  const navigate = useNavigate()
  if (!['available', 'under_offer', 'draft'].includes(l.status)) return null
  const go = () => {
    if (chat.sending) { toast.error('A campaign is being written right now. Try again when it’s done.'); return }
    const what = l.type === 'for_sale' ? 'New listing campaign' : 'Campaign for a rental listing'
    const bits = [`${what} for ${l.address}: ${l.beds} bed, ${l.baths} bath, ${l.parking} car${l.property_kind ? `, ${l.property_kind}` : ''}.`]
    if (l.headline) bits.push(`${l.headline.replace(/\.$/, '')}.`)
    if (l.price_text) bits.push(l.type === 'for_sale' ? `Price guide: ${l.price_text}.` : `Rent: ${l.price_text}${l.available_from ? `, available ${l.available_from}` : ''}.`)
    else bits.push('No price is published: don’t mention one.')
    if (l.open_home) bits.push(`Open home: ${l.open_home}.`)
    if (l.agent_name) bits.push(`Agent: ${l.agent_name}.`)
    if (chat.messages.length) resetChat()
    void sendMessage(bits.join(' '), qc)
    navigate('/app/campaign')
  }
  return <Button variant="outline" onClick={go}><Megaphone />Promote</Button>
}

function Details({ l }: { l: Listing }) {
  return (
    <section className="rounded-xl border bg-card">
      <div className="border-b p-5">
        <p className="text-xs font-medium text-muted-foreground">{l.type === 'for_sale' ? 'Price guide' : 'Rent'}</p>
        <p className="mt-1 text-2xl font-semibold tabular-nums">{l.price_text || <span className="text-base font-normal text-muted-foreground">Not published</span>}</p>
        <p className="mt-1.5 flex items-center gap-1.5 text-xs text-muted-foreground"><ShieldCheck className="size-3.5 text-st-published" aria-hidden />
          {l.price_text ? 'The AI says exactly this, never another figure.' : 'The AI won’t give or guess a price; it offers to have the agent call.'}</p>
        {l.type === 'for_rent' && l.available_from && <p className="mt-2 text-sm">Available {l.available_from}</p>}
      </div>
      <div className="space-y-5 p-5">
        <p className="flex flex-wrap items-center gap-4 text-sm">
          <span className="inline-flex items-center gap-1.5"><BedDouble className="size-4 text-muted-foreground" aria-hidden />{l.beds} bed</span>
          <span className="inline-flex items-center gap-1.5"><Bath className="size-4 text-muted-foreground" aria-hidden />{l.baths} bath</span>
          <span className="inline-flex items-center gap-1.5"><Car className="size-4 text-muted-foreground" aria-hidden />{l.parking} car</span>
          {l.property_kind && <span className="capitalize text-muted-foreground">{l.property_kind}</span>}
        </p>
        {l.headline && <p className="font-medium">{l.headline}</p>}
        {l.description && <p className="whitespace-pre-line text-sm text-muted-foreground">{l.description}</p>}
        {l.features.length > 0 && (
          <ul className="flex flex-wrap gap-1.5">{l.features.map(f => <li key={f} className="rounded-full border px-2.5 py-0.5 text-xs">{f}</li>)}</ul>
        )}
        <dl className="grid gap-3 border-t pt-4 text-sm sm:grid-cols-2">
          <div><dt className="text-xs text-muted-foreground">Open home / inspections</dt><dd className="mt-0.5">{l.open_home || '—'}</dd></div>
          <div><dt className="text-xs text-muted-foreground">Agent</dt><dd className="mt-0.5">{l.agent_name || '—'}</dd></div>
          {l.ref && <div><dt className="text-xs text-muted-foreground">Reference</dt><dd className="mt-0.5 font-mono text-xs">{l.ref}</dd></div>}
          {l.postcode && <div><dt className="text-xs text-muted-foreground">Postcode</dt><dd className="mt-0.5">{l.postcode}</dd></div>}
        </dl>
      </div>
    </section>
  )
}

function People({ d }: { d: ListingDetail }) {
  const l = d.listing
  const notify = useCrmMutation(() => api<{ alerts: AlertCounts }>(`/api/listings/${l.id}/alerts`, { method: 'POST' }), {
    onSuccess: r => { toast.success(alertSummary(r.alerts) ?? 'Everyone who can be told already has been') },
  })
  const mark = useCrmMutation(({ id, status }: { id: string; status: 'done' | 'skipped' }) => api(`/api/listing-alerts/${id}`, { method: 'PATCH', json: { status } }))
  const waiting = d.people.filter(p => !p.alert && !p.problem).length
  return (
    <Section title="People looking for a place like this"
      description="Matched on what they told the AI or your team: buying or renting, suburb, bedrooms and budget."
      action={l.status === 'available' && waiting > 0 ? (
        <Button size="sm" onClick={() => notify.mutate()} disabled={notify.isPending}>{notify.isPending ? <Loader2 className="animate-spin" /> : <BellRing />}Tell {waiting}</Button>
      ) : undefined}>
      {d.people.length === 0 ? (
        <p className="flex items-start gap-2 text-sm text-muted-foreground"><Users className="mt-0.5 size-4 shrink-0" aria-hidden />
          Nobody yet. When the AI hears from someone looking for a place like this (and they agree to hear about new listings), they’ll show up here.</p>
      ) : (
        <ul className="-my-2 divide-y">
          {d.people.map(({ contact: c, problem, alert }) => c && (
            <li key={c.id} className="flex items-start gap-3 py-3">
              <ContactAvatar name={c.name} id={c.id} className="size-8" />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Link to={`/app/contacts/${c.id}`} className="truncate text-sm font-medium hover:underline">{c.name || c.phone_display || 'Unnamed'}</Link>
                  <StageBadge stage={c.stage} />
                </div>
                {alert?.status === 'sent' && <p className="mt-0.5 flex items-center gap-1 text-xs text-st-published"><Check className="size-3" aria-hidden />Told on {CHANNEL_NAME[alert.channel ?? ''] ?? 'message'} {ago(alert.sent_at)}</p>}
                {alert?.status === 'done' && <p className="mt-0.5 flex items-center gap-1 text-xs text-st-published"><Check className="size-3" aria-hidden />Told by the team</p>}
                {alert?.status === 'skipped' && <p className="mt-0.5 text-xs text-muted-foreground">Skipped</p>}
                {alert?.status === 'task' && (
                  <div className="mt-1 space-y-1.5">
                    <p className="text-xs text-st-awaiting">To call: their chat can’t be messaged now</p>
                    <div className="flex flex-wrap gap-1.5">
                      {c.phone_display && <Button size="sm" variant="outline" className="h-7" render={<a href={`tel:${c.phone_display.replace(/[^\d+]/g, '')}`} />} nativeButton={false}><Phone />{c.phone_display}</Button>}
                      <Button size="sm" variant="outline" className="h-7" onClick={() => mark.mutate({ id: alert.id, status: 'done' })}><Check />Done</Button>
                      <Button size="sm" variant="ghost" className="h-7" onClick={() => mark.mutate({ id: alert.id, status: 'skipped' })}>Skip</Button>
                    </div>
                  </div>
                )}
                {!alert && problem && <p className="mt-0.5 text-xs text-muted-foreground">{problem}</p>}
                {!alert && !problem && <p className="mt-0.5 text-xs text-muted-foreground">{l.status === 'available' ? 'Not told yet' : 'Will be told when it goes live'}</p>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Section>
  )
}

function Inspections({ d }: { d: ListingDetail }) {
  return (
    <Section title="Inspections" description="Booked for this property, by your team or the AI.">
      {d.bookings.length === 0 ? <p className="text-sm text-muted-foreground">None booked yet.</p> : (
        <ul className="-my-1 space-y-2">
          {d.bookings.map(b => (
            <li key={b.id} className={cn('flex items-center gap-3 text-sm', b.status === 'cancelled' && 'line-through opacity-60')}>
              <CalendarCheck className="size-4 shrink-0 text-brand" aria-hidden />
              <span className="min-w-0 flex-1 truncate">{b.contact ? <Link to={`/app/contacts/${b.contact.id}`} className="hover:underline">{b.contact.name}</Link> : 'Someone'}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{b.label}</span>
            </li>
          ))}
        </ul>
      )}
    </Section>
  )
}

function Remove({ l, onDone }: { l: Listing; onDone: () => void }) {
  const del = useCrmMutation(() => api(`/api/listings/${l.id}`, { method: 'DELETE' }), { success: 'Listing deleted', onSuccess: onDone })
  return (
    <button type="button" disabled={del.isPending}
      onClick={() => { if (window.confirm(`Delete ${l.address}? Its alerts go with it. Bookings stay, unlinked.`)) del.mutate(undefined) }}
      className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-st-failed">
      <Trash2 className="size-3.5" aria-hidden />Delete this listing
    </button>
  )
}
