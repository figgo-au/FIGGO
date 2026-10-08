import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Download, Loader2, Plus, Search, Users } from 'lucide-react'
import { Chips, ClassificationBadge, ContactAvatar, EmptyState, PageHeader, SourceTag, StageBadge } from '@/components/crm/common'
import { ago, STAGE_LABEL, STAGES } from '@/lib/crm/format'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useContacts, useCrmMutation } from '@/lib/crm/api'
import type { Contact, Stage } from '@/lib/crm/types'

// The customer directory: every lead and customer from every channel, in one list. The
// pipeline chips double as the filter, so the owner sees where people are at a glance.

type StageFilter = 'all' | Stage
const PAGE = 50

export function ContactsPage() {
  const [stage, setStage] = useState<StageFilter>('all')
  const [q, setQ] = useState('')
  const [limit, setLimit] = useState(PAGE)
  const [adding, setAdding] = useState(false)
  const list = useContacts({ q, stage: stage === 'all' ? undefined : stage, limit })
  const byStage = list.data?.by_stage
  const counts = byStage ? { all: Object.values(byStage).reduce((a, b) => a + b, 0), ...byStage } : undefined
  const rows = list.data?.contacts ?? []
  const nobodyYet = counts?.all === 0 && !q

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Customers" title="Contacts"
        description="Everyone who has messaged, called, booked or enquired, from every channel."
        actions={<>
          <Button variant="outline" render={<a href="/api/contacts/export.csv" download />} nativeButton={false}>
            <Download /> Export
          </Button>
          <Button onClick={() => setAdding(true)}><Plus /> Add contact</Button>
        </>} />

      {nobodyYet ? (
        <EmptyState icon={Users} title="No contacts yet" className="mt-8"
          action={<Button onClick={() => setAdding(true)}><Plus /> Add your first contact</Button>}>
          People appear here on their own when they message you on Instagram or WhatsApp, chat on your
          booking page, call, or fill in a reel enquiry form. You can also add someone yourself.
        </EmptyState>
      ) : (<>
        <div className="mt-6 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <Chips label="Pipeline stage" value={stage} onChange={v => { setStage(v); setLimit(PAGE) }} counts={counts}
            items={[['all', 'Everyone'], ...STAGES.map(s => [s, STAGE_LABEL[s]] as [Stage, string])]} />
          <label className="relative lg:w-72">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
            <span className="sr-only">Search contacts</span>
            <Input value={q} onChange={e => { setQ(e.target.value); setLimit(PAGE) }} placeholder="Name, phone or email" className="h-9 pl-9" />
          </label>
        </div>

        {list.isPending ? <Skeleton className="mt-4 h-96 rounded-xl" /> : rows.length === 0 ? (
          <EmptyState icon={Search} title="Nobody matches" className="mt-4">Try another name or number, or clear the filter.</EmptyState>
        ) : (
          <div className="mt-4 overflow-hidden rounded-xl border bg-card">
            <div className="hidden grid-cols-[minmax(0,2.2fr)_minmax(0,1.6fr)_minmax(0,1fr)_minmax(0,1.2fr)_minmax(0,0.9fr)] gap-4 border-b bg-subtle px-5 py-2.5 text-xs font-medium text-muted-foreground md:grid">
              <span>Name</span><span>Contact</span><span>Stage</span><span>Came from</span><span className="text-right">Last activity</span>
            </div>
            <ul className="divide-y">
              {rows.map((c, i) => <ContactRow key={c.id} c={c} i={i} />)}
            </ul>
            {list.data && list.data.total > rows.length && (
              <div className="border-t p-3 text-center">
                <Button variant="ghost" onClick={() => setLimit(l => l + PAGE)} disabled={list.isFetching}>
                  {list.isFetching && <Loader2 className="animate-spin" />}Show more ({list.data.total - rows.length} left)
                </Button>
              </div>
            )}
          </div>
        )}
      </>)}
      <AddContactDialog open={adding} onOpenChange={setAdding} />
    </div>
  )
}

function ContactRow({ c, i }: { c: Contact; i: number }) {
  return (
    <li style={{ animationDelay: `${Math.min(i, 12) * 25}ms` }} className="animate-in fade-in fill-mode-both duration-300">
      <Link to={`/app/contacts/${c.id}`}
        className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-4 py-3 transition-colors hover:bg-subtle focus-visible:bg-subtle focus-visible:outline-none md:grid-cols-[minmax(0,2.2fr)_minmax(0,1.6fr)_minmax(0,1fr)_minmax(0,1.2fr)_minmax(0,0.9fr)] md:gap-4 md:px-5">
        <span className="flex min-w-0 items-center gap-3 md:col-span-1">
          <ContactAvatar name={c.name} id={c.id} />
          <span className="min-w-0">
            <span className="block truncate text-sm font-medium">{c.name || c.phone_display || c.email}</span>
            <ClassificationBadge value={c.classification} className="mt-0.5" />
          </span>
        </span>
        <span className="hidden min-w-0 text-sm text-muted-foreground md:block">
          <span className="block truncate">{c.phone_display || '—'}</span>
          {c.email && <span className="block truncate text-xs">{c.email}</span>}
        </span>
        <span className="flex flex-col items-end gap-1 md:items-start"><StageBadge stage={c.stage} /><span className="text-xs text-muted-foreground md:hidden">{ago(c.last_activity_at)}</span></span>
        <span className="hidden md:block"><SourceTag source={c.source} /></span>
        <span className="hidden text-right text-sm text-muted-foreground md:block" title={new Date(c.last_activity_at).toLocaleString('en-AU')}>{ago(c.last_activity_at)}</span>
      </Link>
    </li>
  )
}

export function AddContactDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', phone: '', email: '', notes: '' })
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm(f => ({ ...f, [k]: e.target.value }))
  const create = useCrmMutation(
    (body: typeof form) => api<Contact>('/api/contacts', { method: 'POST', json: { ...body, notes: body.notes || null } }),
    { success: 'Contact added', onSuccess: c => { onOpenChange(false); setForm({ name: '', phone: '', email: '', notes: '' }); navigate(`/app/contacts/${c.id}`) } },
  )
  const empty = !form.name.trim() && !form.phone.trim() && !form.email.trim()
  const submit = (e: FormEvent) => { e.preventDefault(); if (!empty) create.mutate(form) }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add a contact</DialogTitle>
          <DialogDescription>A name, a phone number or an email is enough. Numbers are matched however they're typed.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4">
          <div className="space-y-1.5"><Label htmlFor="c-name">Name</Label><Input id="c-name" value={form.name} onChange={set('name')} autoFocus /></div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5"><Label htmlFor="c-phone">Phone</Label><Input id="c-phone" type="tel" inputMode="tel" value={form.phone} onChange={set('phone')} placeholder="0412 345 678" /></div>
            <div className="space-y-1.5"><Label htmlFor="c-email">Email</Label><Input id="c-email" type="email" value={form.email} onChange={set('email')} /></div>
          </div>
          <div className="space-y-1.5"><Label htmlFor="c-notes">Notes</Label><Textarea id="c-notes" rows={3} value={form.notes} onChange={set('notes')} placeholder="What they're after, how they found you…" /></div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" disabled={empty || create.isPending}>{create.isPending && <Loader2 className="animate-spin" />}Add contact</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
