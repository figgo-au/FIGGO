import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Handshake, Loader2, Plus } from 'lucide-react'
import { Chips, ContactAvatar, EmptyState, PageHeader } from '@/components/crm/common'
import { ReferralDialog } from '@/components/crm/ReferralDialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useCrmMutation } from '@/lib/crm/api'
import { ago } from '@/lib/crm/format'
import { dollars, REFERRAL_STATUS_LABEL, referralMoney, useReferrals, type Referral, type ReferralStatus } from '@/lib/crm/realEstate'
import { cn } from '@/lib/utils'

// Rental clients who might sell, passed to sales, and what each referral earns. The dollar
// figures are worked out from what's entered (commission x share) and nothing else: a
// referral that hasn't sold, or has no commission typed in yet, shows a dash.

type Filter = 'all' | 'open' | 'won' | 'lost'
const STATUSES: ReferralStatus[] = ['new', 'contacted', 'appraisal', 'listed', 'won', 'lost']
const STATUS_STYLE: Record<ReferralStatus, string> = {
  new: 'bg-brand-soft text-brand dark:bg-brand/20 dark:text-brand-bright', contacted: 'bg-st-scheduled-soft text-st-scheduled',
  appraisal: 'bg-pop-soft text-pop-ink', listed: 'bg-st-awaiting-soft text-st-awaiting',
  won: 'bg-st-published text-white', lost: 'bg-st-expired-soft text-st-expired',
}

function StatusPill({ s }: { s: ReferralStatus }) {
  return <span className={cn('inline-flex h-5 items-center rounded-full px-2 text-xs font-medium whitespace-nowrap', STATUS_STYLE[s])}>{REFERRAL_STATUS_LABEL[s]}</span>
}

export function ReferralsPage() {
  const [filter, setFilter] = useState<Filter>('all')
  const [adding, setAdding] = useState(false)
  const [open, setOpen] = useState<Referral | null>(null)
  const q = useReferrals(filter === 'all' ? undefined : filter)
  const s = q.data?.summary
  const rows = q.data?.referrals ?? []
  const current = open ? rows.find(r => r.id === open.id) ?? open : null

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Listings" title="Referrals"
        description="Rental clients thinking of selling, passed to your sales team, and the share each one earns when it sells."
        actions={<Button onClick={() => setAdding(true)}><Plus />New referral</Button>} />

      <dl className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile label="Open" value={s ? String(s.open) : '—'} />
        <Tile label="Sold" value={s ? String(s.won) : '—'} />
        <Tile label="Commission on sold referrals" value={dollars(s?.commission_total)} />
        <Tile label="Referral share earned" value={dollars(s?.referral_total)} accent />
      </dl>
      <p className="mt-2 text-xs text-muted-foreground">
        Worked out from what’s entered on each sold referral: commission × share. Nothing is estimated.
        {s && s.won_without_amounts > 0 && <> {s.won_without_amounts} sold referral{s.won_without_amounts === 1 ? ' has' : 's have'} no commission entered yet.</>}
      </p>

      <div className="mt-6"><Chips label="Show" value={filter} onChange={setFilter}
        items={[['all', 'All'], ['open', 'Open'], ['won', 'Sold'], ['lost', 'Didn’t go ahead']]}
        counts={s ? { open: s.open, won: s.won, lost: s.lost } : undefined} /></div>

      {q.isPending ? <Skeleton className="mt-4 h-64 rounded-xl" /> : rows.length === 0 ? (
        <EmptyState icon={Handshake} title={filter === 'all' ? 'No referrals yet' : 'Nothing here'} className="mt-4"
          action={filter === 'all' ? <Button onClick={() => setAdding(true)}><Plus />Refer someone</Button> : undefined}>
          {filter === 'all' ? 'When a tenant or landlord mentions selling, refer them to a sales agent here (or from their contact page) and track it through to the sale.' : 'Try another filter.'}
        </EmptyState>
      ) : (
        <ul className="mt-4 divide-y overflow-hidden rounded-xl border bg-card">
          {rows.map(r => (
            <li key={r.id}>
              <button onClick={() => setOpen(r)} className="flex w-full flex-col gap-2 px-4 py-3 text-left transition-colors hover:bg-subtle sm:flex-row sm:items-center sm:gap-4 sm:px-5">
                <span className="flex min-w-0 flex-1 items-center gap-3">
                  <ContactAvatar name={r.contact?.name ?? null} id={r.contact_id} className="size-8" />
                  <span className="min-w-0">
                    <span className="flex items-center gap-2 text-sm font-medium">
                      <span className="truncate">{r.contact?.name || 'Unnamed'}</span>
                      {r.is_sample && <span className="rounded border px-1 text-[10px] font-normal text-muted-foreground">Sample</span>}
                    </span>
                    <span className="block truncate text-xs text-muted-foreground">{r.property_address || r.listing?.address || r.notes || 'No property yet'}</span>
                  </span>
                </span>
                <span className="flex items-center gap-1.5 text-xs text-muted-foreground sm:w-56">
                  <span className="truncate">{r.from_member?.name ?? '—'}</span><ArrowRight className="size-3 shrink-0" aria-hidden /><span className="truncate">{r.to_member?.name ?? '—'}</span>
                </span>
                <span className="flex items-center justify-between gap-3 sm:w-64 sm:justify-end">
                  <StatusPill s={r.status} />
                  <span className="text-right">
                    <span className="block text-sm font-semibold tabular-nums">{dollars(r.referral_amount)}</span>
                    <span className="block text-[11px] text-muted-foreground">{r.share_pct != null ? `${r.share_pct}% share` : 'No share set'}</span>
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <ReferralDialog open={adding} onOpenChange={setAdding} />
      <ReferralSheet r={current} onClose={() => setOpen(null)} />
    </div>
  )
}

function Tile({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div className={cn('rounded-xl border bg-card p-4', accent && 'border-brand/30 bg-brand-soft/40 dark:bg-brand/10')}>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-xl font-semibold tabular-nums sm:text-2xl">{value}</dd>
    </div>
  )
}

function ReferralSheet({ r, onClose }: { r: Referral | null; onClose: () => void }) {
  return (
    <Sheet open={!!r} onOpenChange={o => !o && onClose()}>
      <SheetContent side="right" className="w-full gap-0 overflow-y-auto p-0 data-[side=right]:sm:max-w-md">
        {r && (
          <>
            <SheetHeader className="border-b p-5">
              <SheetTitle>{r.contact?.name || 'Referral'}</SheetTitle>
              <SheetDescription>{r.from_member?.name ?? 'Someone'} → {r.to_member?.name ?? 'the team'} · referred {ago(r.created_at)}</SheetDescription>
            </SheetHeader>
            {/* Keyed so each referral opens with its own values, not the last one's edits. */}
            <ReferralEdit key={r.id} r={r} onClose={onClose} />
          </>
        )}
      </SheetContent>
    </Sheet>
  )
}

const n = (v: string) => (v.trim() === '' ? null : Number(v.replace(/[^\d.]/g, '')))
const str = (v: number | null) => (v == null ? '' : String(v))

function ReferralEdit({ r, onClose }: { r: Referral; onClose: () => void }) {
  const [f, setF] = useState({
    status: r.status, share: str(r.share_pct), price: str(r.sale_price), rate: str(r.commission_rate_pct),
    amount: str(r.commission_amount), address: r.property_address ?? '', notes: r.notes ?? '',
  })
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF(p => ({ ...p, [k]: e.target.value }))
  const preview = referralMoney({ share_pct: n(f.share), sale_price: n(f.price), commission_rate_pct: n(f.rate), commission_amount: n(f.amount) })
  const save = useCrmMutation((body: Record<string, unknown>) => api<Referral>(`/api/referrals/${r.id}`, { method: 'PATCH', json: body }),
    { success: 'Referral saved', onSuccess: onClose })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    save.mutate({ status: f.status, share_pct: n(f.share), sale_price: n(f.price), commission_rate_pct: n(f.rate),
      commission_amount: n(f.amount), property_address: f.address.trim() || null, notes: f.notes.trim() || null })
  }
  return (
    <form onSubmit={submit} className="space-y-5 p-5">
      <div className="space-y-1.5">
        <Label htmlFor="rs-status">Where it’s up to</Label>
        <select id="rs-status" value={f.status} onChange={e => setF(p => ({ ...p, status: e.target.value as ReferralStatus }))} className="h-9 w-full rounded-md border bg-background px-2 text-sm">
          {STATUSES.map(s => <option key={s} value={s}>{REFERRAL_STATUS_LABEL[s]}</option>)}
        </select>
      </div>
      <div className="space-y-1.5"><Label htmlFor="rs-address">Property</Label><Input id="rs-address" value={f.address} onChange={set('address')} /></div>

      <fieldset className="space-y-3 rounded-lg border bg-subtle p-4">
        <legend className="px-1 text-xs font-medium text-muted-foreground">The money</legend>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5"><Label htmlFor="rs-share">Share %</Label><Input id="rs-share" inputMode="decimal" value={f.share} onChange={set('share')} placeholder="e.g. 20" /></div>
          <div className="space-y-1.5"><Label htmlFor="rs-price">Sale price</Label><Input id="rs-price" inputMode="numeric" value={f.price} onChange={set('price')} placeholder="e.g. 1,950,000" /></div>
          <div className="space-y-1.5"><Label htmlFor="rs-rate">Commission %</Label><Input id="rs-rate" inputMode="decimal" value={f.rate} onChange={set('rate')} placeholder="e.g. 2.0" /></div>
          <div className="space-y-1.5"><Label htmlFor="rs-amount">Or commission $</Label><Input id="rs-amount" inputMode="numeric" value={f.amount} onChange={set('amount')} placeholder="e.g. 39,000" /></div>
        </div>
        <div className="rounded-md bg-background p-3 text-sm">
          <p className="flex justify-between"><span className="text-muted-foreground">Commission</span><span className="tabular-nums">{dollars(preview.commission)}</span></p>
          <p className="mt-1 flex justify-between font-semibold"><span>Referral share</span><span className="tabular-nums">{dollars(preview.referral)}</span></p>
          <p className="mt-2 text-[11px] text-muted-foreground">
            {preview.method === 'entered' ? 'Commission as entered' : preview.method === 'rate' ? 'Commission = sale price × commission %' : 'Enter the commission, or the sale price and commission %'}
            {preview.referral != null ? `, × ${n(f.share)}% share.` : '.'} As entered (you decide whether that includes GST).
          </p>
        </div>
      </fieldset>

      <div className="space-y-1.5"><Label htmlFor="rs-notes">Notes</Label><Textarea id="rs-notes" rows={3} value={f.notes} onChange={set('notes')} /></div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        {r.contact && <Button type="button" variant="ghost" size="sm" render={<Link to={`/app/contacts/${r.contact.id}`} />} nativeButton={false}>Open contact</Button>}
        <div className="ml-auto flex gap-2">
          <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={save.isPending}>{save.isPending && <Loader2 className="animate-spin" />}Save</Button>
        </div>
      </div>
    </form>
  )
}
