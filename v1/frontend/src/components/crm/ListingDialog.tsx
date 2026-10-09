import { useState, type FormEvent, type ReactNode } from 'react'
import { Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useCrmMutation, useTeam } from '@/lib/crm/api'
import { alertSummary, LISTING_STATUS_LABEL, type AlertCounts, type Listing, type ListingStatus, type ListingType } from '@/lib/crm/realEstate'
import { cn } from '@/lib/utils'

// Add or edit a listing. The price is typed exactly as the agency advertises it: that text is
// the only price the AI ever says (underquoting rules). The numbers underneath are optional
// and only power search ("under $2.5m"); left blank, they're read from the price text.

const KINDS: [string, string][] = [['house', 'House'], ['apartment', 'Apartment'], ['townhouse', 'Townhouse'], ['terrace', 'Terrace'],
  ['semi', 'Semi'], ['unit', 'Unit'], ['land', 'Land'], ['other', 'Other']]
const STATUSES: ListingStatus[] = ['draft', 'available', 'under_offer', 'sold', 'leased', 'withdrawn']
const SELECT = 'h-9 w-full rounded-md border bg-background px-2 text-sm'

export function ListingDialog({ open, onOpenChange, listing, onSaved }: {
  open: boolean; onOpenChange: (v: boolean) => void; listing?: Listing | null; onSaved?: (l: Listing) => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{listing ? 'Edit listing' : 'Add a listing'}</DialogTitle>
          <DialogDescription>
            The AI answers questions about it from exactly these details. When it goes live, people who asked for a place like it hear about it.
          </DialogDescription>
        </DialogHeader>
        <ListingForm listing={listing ?? null} close={() => onOpenChange(false)} onSaved={onSaved} />
      </DialogContent>
    </Dialog>
  )
}

function Field({ id, label, hint, children, className }: { id?: string; label: string; hint?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <div className={cn('space-y-1.5', className)}>
      <Label htmlFor={id}>{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}

const num = (v: string) => (v.trim() === '' ? null : Math.max(0, Math.round(Number(v.replace(/[^\d.]/g, '')))))

function ListingForm({ listing, close, onSaved }: { listing: Listing | null; close: () => void; onSaved?: (l: Listing) => void }) {
  const team = useTeam()
  const [type, setType] = useState<ListingType>(listing?.type ?? 'for_sale')
  const [f, setF] = useState({
    status: listing?.status ?? 'available', address: listing?.address ?? '', suburb: listing?.suburb ?? '',
    postcode: listing?.postcode ?? '', property_kind: listing?.property_kind ?? '', beds: String(listing?.beds ?? 3),
    baths: String(listing?.baths ?? 1), parking: String(listing?.parking ?? 1), headline: listing?.headline ?? '',
    description: listing?.description ?? '', features: (listing?.features ?? []).join(', '), price_text: listing?.price_text ?? '',
    price_min: listing?.price_min != null ? String(listing.price_min) : '', price_max: listing?.price_max != null ? String(listing.price_max) : '',
    rent_pw: listing?.rent_pw != null ? String(listing.rent_pw) : '', available_from: listing?.available_from ?? '',
    open_home: listing?.open_home ?? '', agent_member_id: listing?.agent_member_id ?? '',
  })
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF(p => ({ ...p, [k]: e.target.value }))

  const save = useCrmMutation(
    (body: Record<string, unknown>) => api<{ listing: Listing; alerts: AlertCounts | null }>(
      listing ? `/api/listings/${listing.id}` : '/api/listings', { method: listing ? 'PATCH' : 'POST', json: body }),
    {
      onSuccess: r => {
        const sent = alertSummary(r.alerts)
        toast.success(listing ? 'Listing saved' : 'Listing added', sent ? { description: sent } : undefined)
        close()
        onSaved?.(r.listing)
      },
    })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const sale = type === 'for_sale'
    save.mutate({
      type, status: f.status, address: f.address.trim(), suburb: f.suburb.trim(), postcode: f.postcode.trim() || null,
      property_kind: f.property_kind || null, beds: num(f.beds) ?? 0, baths: num(f.baths) ?? 0, parking: num(f.parking) ?? 0,
      headline: f.headline.trim() || null, description: f.description.trim() || null,
      features: f.features.split(',').map(s => s.trim()).filter(Boolean).slice(0, 20),
      price_text: f.price_text.trim() || null,
      price_min: sale ? num(f.price_min) : null, price_max: sale ? num(f.price_max) : null, rent_pw: sale ? null : num(f.rent_pw),
      available_from: sale ? null : f.available_from.trim() || null, open_home: f.open_home.trim() || null,
      agent_member_id: f.agent_member_id || null,
    })
  }

  const members = team.data?.members.filter(m => m.active) ?? []
  const ordered = [...members].sort((a, b) => {
    const want = type === 'for_rent' ? 'property_manager' : 'sales_agent'
    return Number(b.role === want) - Number(a.role === want)
  })

  return (
    <form onSubmit={submit} className="space-y-5">
      <div role="radiogroup" aria-label="Listing type" className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-1">
        {([['for_sale', 'For sale'], ['for_rent', 'For rent']] as const).map(([v, l]) => (
          <button key={v} type="button" role="radio" aria-checked={type === v} onClick={() => setType(v)}
            className={cn('rounded-md py-1.5 text-sm transition-all', type === v ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground')}>{l}</button>
        ))}
      </div>

      <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
        <Field id="l-address" label="Address"><Input id="l-address" required value={f.address} onChange={set('address')} placeholder="14 Cameron Street, Balmain" /></Field>
        <Field id="l-status" label="Status">
          <select id="l-status" value={f.status} onChange={set('status')} className={SELECT}>
            {STATUSES.map(s => <option key={s} value={s}>{LISTING_STATUS_LABEL[s]}</option>)}
          </select>
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field id="l-suburb" label="Suburb"><Input id="l-suburb" required value={f.suburb} onChange={set('suburb')} placeholder="Balmain" /></Field>
        <Field id="l-postcode" label="Postcode"><Input id="l-postcode" value={f.postcode} onChange={set('postcode')} inputMode="numeric" placeholder="2041" /></Field>
        <Field id="l-kind" label="Property type">
          <select id="l-kind" value={f.property_kind} onChange={set('property_kind')} className={SELECT}>
            <option value="">—</option>{KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Field>
      </div>
      <div className="grid grid-cols-3 gap-4">
        <Field id="l-beds" label="Bedrooms"><Input id="l-beds" type="number" min={0} max={20} value={f.beds} onChange={set('beds')} /></Field>
        <Field id="l-baths" label="Bathrooms"><Input id="l-baths" type="number" min={0} max={20} value={f.baths} onChange={set('baths')} /></Field>
        <Field id="l-parking" label="Car spaces"><Input id="l-parking" type="number" min={0} max={20} value={f.parking} onChange={set('parking')} /></Field>
      </div>

      <div className="space-y-3 rounded-lg border bg-subtle p-4">
        <Field id="l-price" label={type === 'for_sale' ? 'Price, as you advertise it' : 'Rent, as you advertise it'}
          hint={<>The AI says exactly this and nothing else. Leave it blank and it won’t quote a price at all.</>}>
          <Input id="l-price" value={f.price_text} onChange={set('price_text')}
            placeholder={type === 'for_sale' ? '$2.1m - $2.3m, or Auction' : '$780 per week'} />
        </Field>
        {type === 'for_sale' ? (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="l-min" label="Lowest, for search (optional)"><Input id="l-min" inputMode="numeric" value={f.price_min} onChange={set('price_min')} placeholder="2100000" /></Field>
            <Field id="l-max" label="Highest, for search (optional)"><Input id="l-max" inputMode="numeric" value={f.price_max} onChange={set('price_max')} placeholder="2300000" /></Field>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="l-rent" label="Weekly rent, for search (optional)"><Input id="l-rent" inputMode="numeric" value={f.rent_pw} onChange={set('rent_pw')} placeholder="780" /></Field>
            <Field id="l-avail" label="Available from"><Input id="l-avail" value={f.available_from} onChange={set('available_from')} placeholder="now, or 12 October" /></Field>
          </div>
        )}
        <p className="text-xs text-muted-foreground">The numbers only decide who it suits (“under $2.5m”). Blank, they’re read from the price above. They’re never said out loud.</p>
      </div>

      <Field id="l-headline" label="One-line summary"><Input id="l-headline" value={f.headline} onChange={set('headline')} placeholder="Freestanding Victorian terrace, renovated kitchen, private courtyard" /></Field>
      <Field id="l-desc" label="Description" hint="What the AI can tell people when they ask for more."><Textarea id="l-desc" rows={3} value={f.description} onChange={set('description')} /></Field>
      <Field id="l-features" label="Features" hint="Separate with commas."><Input id="l-features" value={f.features} onChange={set('features')} placeholder="north-facing garden, new kitchen, walk to ferry" /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="l-open" label="Open home / inspections"><Input id="l-open" value={f.open_home} onChange={set('open_home')} placeholder="Saturday 10:00am - 10:30am" /></Field>
        <Field id="l-agent" label="Agent">
          <select id="l-agent" value={f.agent_member_id} onChange={set('agent_member_id')} className={SELECT}>
            <option value="">—</option>
            {ordered.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        </Field>
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={close}>Cancel</Button>
        <Button type="submit" disabled={save.isPending || !f.address.trim() || !f.suburb.trim()}>
          {save.isPending && <Loader2 className="animate-spin" />}{listing ? 'Save' : f.status === 'available' ? 'Add and go live' : 'Add listing'}
        </Button>
      </DialogFooter>
    </form>
  )
}
