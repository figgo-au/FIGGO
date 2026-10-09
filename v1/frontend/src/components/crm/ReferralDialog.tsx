import { useState, type FormEvent } from 'react'
import { Loader2, Search } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useContacts, useCrmMutation, useTeam } from '@/lib/crm/api'
import type { Referral } from '@/lib/crm/realEstate'
import type { Contact } from '@/lib/crm/types'
import { cn } from '@/lib/utils'
import { ContactAvatar } from './common'

// Pass a rental client who's thinking of selling to a sales agent (or the other way round).
// The share is what the referrer earns of the sale commission; it's only worked out into
// dollars once the sale and commission are entered, never estimated.

type Who = Pick<Contact, 'id' | 'name' | 'phone_display'>
const SELECT = 'h-9 w-full rounded-md border bg-background px-2 text-sm'

export function ReferralDialog({ open, onOpenChange, contact, onSaved }: {
  open: boolean; onOpenChange: (v: boolean) => void; contact?: Who | null; onSaved?: (r: Referral) => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>New referral</DialogTitle>
          <DialogDescription>A rental client who might sell, passed to the sales team. The agent gets a notification.</DialogDescription>
        </DialogHeader>
        <ReferralForm contact={contact ?? null} close={() => onOpenChange(false)} onSaved={onSaved} />
      </DialogContent>
    </Dialog>
  )
}

function ReferralForm({ contact, close, onSaved }: { contact: Who | null; close: () => void; onSaved?: (r: Referral) => void }) {
  const team = useTeam()
  const members = team.data?.members.filter(m => m.active) ?? []
  const pms = members.filter(m => m.role === 'property_manager')
  const sales = members.filter(m => ['sales_agent', 'owner'].includes(m.role))
  const [who, setWho] = useState<Who | null>(contact)
  const [q, setQ] = useState('')
  const matches = useContacts({ q, limit: 5 })
  const [f, setF] = useState({ kind: 'rental_to_sales', from: '', to: '', address: '', share: '', notes: '' })
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF(p => ({ ...p, [k]: e.target.value }))
  const from = f.from || (f.kind === 'rental_to_sales' ? pms[0]?.id : sales[0]?.id) || ''
  const to = f.to || (f.kind === 'rental_to_sales' ? sales[0]?.id : pms[0]?.id) || ''

  const save = useCrmMutation((body: Record<string, unknown>) => api<Referral>('/api/referrals', { method: 'POST', json: body }),
    { success: r => `Referred to ${r.to_member?.name ?? 'the team'}`, onSuccess: r => { close(); onSaved?.(r) } })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!who) return
    save.mutate({ contact_id: who.id, kind: f.kind, from_member_id: from || null, to_member_id: to || null,
      property_address: f.address.trim() || null, notes: f.notes.trim() || null,
      share_pct: f.share.trim() === '' ? null : Number(f.share) })
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="space-y-1.5">
        <Label>Who</Label>
        {who ? (
          <div className="flex items-center gap-3 rounded-lg border px-3 py-2">
            <ContactAvatar name={who.name} id={who.id} className="size-7" />
            <span className="min-w-0 flex-1 truncate text-sm font-medium">{who.name || who.phone_display}</span>
            {!contact && <Button type="button" size="sm" variant="ghost" onClick={() => setWho(null)}>Change</Button>}
          </div>
        ) : (
          <div>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input value={q} onChange={e => setQ(e.target.value)} placeholder="Search contacts by name or number" className="pl-9" aria-label="Search contacts" autoFocus />
            </div>
            <ul className="mt-1.5 max-h-44 overflow-y-auto rounded-lg border empty:hidden">
              {(matches.data?.contacts ?? []).map(c => (
                <li key={c.id}><button type="button" onClick={() => setWho(c)} className="flex w-full items-center gap-3 px-3 py-2 text-left text-sm hover:bg-subtle">
                  <ContactAvatar name={c.name} id={c.id} className="size-6" />{c.name || c.phone_display}<span className="ml-auto text-xs text-muted-foreground">{c.phone_display}</span>
                </button></li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="r-kind">Kind</Label>
        <select id="r-kind" value={f.kind} onChange={e => setF(p => ({ ...p, kind: e.target.value, from: '', to: '' }))} className={SELECT}>
          <option value="rental_to_sales">Rental → sales (thinking of selling)</option>
          <option value="sales_to_rental">Sales → rentals (wants it managed)</option>
          <option value="other">Other</option>
        </select>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="r-from">Referred by</Label>
          <select id="r-from" value={from} onChange={set('from')} className={SELECT}>
            <option value="">—</option>{members.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="r-to">Passed to</Label>
          <select id="r-to" value={to} onChange={set('to')} className={SELECT}>
            <option value="">—</option>{members.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-[1fr_8rem]">
        <div className="space-y-1.5"><Label htmlFor="r-address">Property</Label><Input id="r-address" value={f.address} onChange={set('address')} placeholder="3/41 Mansfield Street, Rozelle" /></div>
        <div className="space-y-1.5"><Label htmlFor="r-share">Share %</Label><Input id="r-share" inputMode="decimal" value={f.share} onChange={set('share')} placeholder="e.g. 20" /></div>
      </div>
      <p className={cn('-mt-2 text-xs text-muted-foreground')}>The referrer’s share of the sale commission, as your office agrees it.</p>
      <div className="space-y-1.5"><Label htmlFor="r-notes">Notes</Label><Textarea id="r-notes" rows={2} value={f.notes} onChange={set('notes')} placeholder="Tenant leaving in November; owner thinking of selling." /></div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={close}>Cancel</Button>
        <Button type="submit" disabled={!who || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />}Refer</Button>
      </DialogFooter>
    </form>
  )
}
