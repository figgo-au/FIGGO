import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Bath, BedDouble, Building2, CalendarCheck, Car, Plus, Search, Users } from 'lucide-react'
import { Chips, EmptyState, PageHeader } from '@/components/crm/common'
import { ListingDialog } from '@/components/crm/ListingDialog'
import { ListingStatusBadge } from '@/components/crm/ListingStatusBadge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { useListings, type Listing } from '@/lib/crm/realEstate'
import { cn } from '@/lib/utils'

// The agency's listing book. What's here is what the AI talks about: it searches these when
// someone asks "anything three-bedroom in Balmain?", and quotes each price exactly as typed.

type TypeFilter = 'all' | 'for_sale' | 'for_rent'
type StatusFilter = 'active' | 'draft' | 'closed' | 'all'

export function ListingsPage() {
  const [type, setType] = useState<TypeFilter>('all')
  const [status, setStatus] = useState<StatusFilter>('active')
  const [q, setQ] = useState('')
  const [adding, setAdding] = useState(false)
  const navigate = useNavigate()
  const query = useListings({ type: type === 'all' ? undefined : type, status: status === 'all' || status === 'closed' ? undefined : status, q })
  const counts = query.data?.counts
  const rows = (query.data?.listings ?? []).filter(l => status !== 'closed' || ['sold', 'leased', 'withdrawn'].includes(l.status))
  const empty = !!counts && type === 'all' && !q && Object.values(counts).every(n => n === 0)

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Listings" title="Listings"
        description="Your listing book. The AI answers questions from these details, word for word, and tells the people looking for a place like each one."
        actions={<Button onClick={() => setAdding(true)}><Plus />Add listing</Button>} />

      <div className="mt-6 flex flex-col gap-3 2xl:flex-row 2xl:items-center 2xl:justify-between">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <Chips label="Type" value={type} onChange={setType} items={[['all', 'Sale & rent'], ['for_sale', 'For sale'], ['for_rent', 'For rent']]} />
          <span className="hidden h-6 w-px bg-border sm:block" aria-hidden />
          <Chips label="Status" value={status} onChange={setStatus}
            counts={counts ? { active: counts.available + counts.under_offer, draft: counts.draft, closed: counts.sold + counts.leased + counts.withdrawn } : undefined}
            items={[['active', 'On the market'], ['draft', 'Drafts'], ['closed', 'Sold & leased'], ['all', 'All']]} />
        </div>
        <div className="relative sm:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input value={q} onChange={e => setQ(e.target.value)} placeholder="Search address or suburb" className="pl-9" aria-label="Search listings" />
        </div>
      </div>

      {query.isPending ? (
        <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{[0, 1, 2, 3, 4, 5].map(i => <Skeleton key={i} className="h-48 rounded-xl" />)}</div>
      ) : empty ? (
        <EmptyState icon={Building2} title="No listings yet" className="mt-6"
          action={<Button onClick={() => setAdding(true)}><Plus />Add your first listing</Button>}>
          Add what you have for sale and for rent. The AI can then answer “what have you got in Balmain?” with your real listings, and book inspections.
        </EmptyState>
      ) : rows.length === 0 ? (
        <p className="mt-10 text-center text-sm text-muted-foreground">Nothing matches. Try another filter.</p>
      ) : (
        <ul className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {rows.map((l, i) => <li key={l.id} className="animate-in fade-in slide-in-from-bottom-1 fill-mode-both duration-300" style={{ animationDelay: `${Math.min(i, 12) * 30}ms` }}><ListingCard l={l} /></li>)}
        </ul>
      )}

      <ListingDialog open={adding} onOpenChange={setAdding} onSaved={l => navigate(`/app/listings/${l.id}`)} />
    </div>
  )
}

function ListingCard({ l }: { l: Listing }) {
  const muted = ['sold', 'leased', 'withdrawn'].includes(l.status)
  return (
    <Link to={`/app/listings/${l.id}`}
      className={cn('flex h-full flex-col rounded-xl border bg-card p-4 transition-all hover:-translate-y-0.5 hover:border-brand/40 hover:shadow-[0_10px_30px_-12px_oklch(0.3_0.1_264/0.25)]', muted && 'opacity-75')}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-muted-foreground">{l.type === 'for_sale' ? 'For sale' : 'For rent'}</span>
        <span className="flex items-center gap-1.5">
          {l.is_sample && <span className="rounded border px-1 text-[10px] text-muted-foreground">Sample</span>}
          <ListingStatusBadge status={l.status} />
        </span>
      </div>
      <p className="mt-2 font-medium leading-snug">{l.address}</p>
      {l.headline && <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">{l.headline}</p>}
      <p className="mt-3 flex items-center gap-3 text-sm text-muted-foreground">
        <span className="inline-flex items-center gap-1" title="Bedrooms"><BedDouble className="size-4" aria-hidden />{l.beds}<span className="sr-only"> bedrooms</span></span>
        <span className="inline-flex items-center gap-1" title="Bathrooms"><Bath className="size-4" aria-hidden />{l.baths}<span className="sr-only"> bathrooms</span></span>
        <span className="inline-flex items-center gap-1" title="Car spaces"><Car className="size-4" aria-hidden />{l.parking}<span className="sr-only"> car spaces</span></span>
      </p>
      <p className="mt-2 text-sm font-semibold tabular-nums">{l.price_text || <span className="font-normal text-muted-foreground">No price published</span>}</p>
      <div className="min-h-3 flex-1" />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t pt-3 text-xs text-muted-foreground">
        {l.agent_name && <span>{l.agent_name}</span>}
        {l.matches.total > 0 && (
          <span className="inline-flex items-center gap-1 text-foreground"><Users className="size-3.5 text-brand" aria-hidden />
            {l.matches.total} looking · {l.matches.can_alert === 0 ? 'none' : l.matches.can_alert === l.matches.total ? 'all' : l.matches.can_alert} agreed to alerts</span>
        )}
        {l.inspections > 0 && <span className="inline-flex items-center gap-1"><CalendarCheck className="size-3.5" aria-hidden />{l.inspections} inspection{l.inspections === 1 ? '' : 's'}</span>}
        {l.alerts.task > 0 && <span className="text-st-awaiting">{l.alerts.task} to call</span>}
      </div>
    </Link>
  )
}
