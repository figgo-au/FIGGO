import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Loader2, Mail, Pencil, Phone, Send, UserRound } from 'lucide-react'
import { ClassificationBadge, ContactAvatar, EmptyState, SourceTag } from '@/components/crm/common'
import { activityIcon, ago, CLASS_LABEL, fullTime, interestLines, STAGE_LABEL, STAGES } from '@/lib/crm/format'
import { ContactLinks } from '@/components/crm/ContactLinks'
import { ReferButton } from '@/components/crm/ReferButton'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useContact, useCrmMutation, useTeam, useTimeline } from '@/lib/crm/api'
import type { Activity, Classification, ContactDetail, Stage } from '@/lib/crm/types'
import { useBusiness } from '@/lib/queries'
import { cn } from '@/lib/utils'

// One customer, one story: who they are and where they're up to on the left, everything
// that has happened (messages, calls, bookings, notes, stage changes) on the right.

export function ContactDetailPage() {
  const { id } = useParams()
  const contact = useContact(id)
  if (contact.isPending) return <div className="mx-auto max-w-6xl px-4 py-10 sm:px-8"><Skeleton className="h-[32rem] rounded-xl" /></div>
  if (contact.isError || !contact.data) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-8">
        <EmptyState icon={UserRound} title="Contact not found" action={<Button render={<Link to="/app/contacts" />} nativeButton={false}>Back to contacts</Button>}>
          It may have been removed, or the link is from another business.
        </EmptyState>
      </div>
    )
  }
  return <Detail c={contact.data} />
}

function Detail({ c }: { c: ContactDetail }) {
  const patch = useCrmMutation((body: Record<string, unknown>) => api(`/api/contacts/${c.id}`, { method: 'PATCH', json: body }))
  const team = useTeam()
  const [editing, setEditing] = useState(false)

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 sm:py-10">
      <Link to="/app/contacts" className="-my-2 inline-flex items-center gap-1.5 py-2 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" />Contacts</Link>

      <div className="mt-4 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-center gap-4">
          <ContactAvatar name={c.name} id={c.id} className="size-14 text-base" />
          <div className="min-w-0">
            <h1 className="truncate text-2xl font-semibold tracking-[-0.02em]">{c.name || c.phone_display || c.email}</h1>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
              <SourceTag source={c.source} />
              <ClassificationBadge value={c.classification} />
              <span className="text-xs text-muted-foreground">Added {ago(c.created_at)}</span>
            </div>
          </div>
        </div>
        <div className="flex gap-2">
          {c.phone_e164 && <Button variant="outline" render={<a href={`tel:${c.phone_e164}`} />} nativeButton={false}><Phone />Call</Button>}
          {c.email && <Button variant="outline" render={<a href={`mailto:${c.email}`} />} nativeButton={false}><Mail />Email</Button>}
          <ReferButton contact={c} />
          <Button variant="outline" onClick={() => setEditing(true)}><Pencil />Edit</Button>
        </div>
      </div>

      <StagePicker value={c.stage} onChange={s => patch.mutate({ stage: s })} />

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
        <div className="space-y-6">
          <section className="rounded-xl border bg-card p-5">
            <dl className="space-y-4 text-sm">
              <Field label="Phone">{c.phone_display || <Muted>Not given yet</Muted>}</Field>
              <Field label="Email">{c.email || <Muted>Not given yet</Muted>}</Field>
              <Field label="Lead quality">
                <select value={c.classification} onChange={e => patch.mutate({ classification: e.target.value as Classification })}
                  className="h-8 w-full rounded-md border bg-background px-2 text-sm" aria-label="Lead quality">
                  {(Object.keys(CLASS_LABEL) as Classification[]).map(k => <option key={k} value={k}>{CLASS_LABEL[k]}</option>)}
                </select>
              </Field>
              <Field label="Looked after by">
                <select value={c.owner_member_id ?? ''} onChange={e => patch.mutate({ owner_member_id: e.target.value || null })}
                  className="h-8 w-full rounded-md border bg-background px-2 text-sm" aria-label="Looked after by">
                  <option value="">Nobody yet</option>
                  {team.data?.members.filter(m => m.active).map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
                </select>
              </Field>
              <Field label={c.stage === 'won' ? 'Won value' : 'Likely value'}>
                <MoneyInput key={`${c.stage === 'won'}-${c.won_value}-${c.value_estimate}`} value={c.stage === 'won' ? c.won_value : c.value_estimate}
                  onSave={v => patch.mutate(c.stage === 'won' ? { won_value: v } : { value_estimate: v })} />
              </Field>
              <div className="flex items-start justify-between gap-4 rounded-lg bg-subtle p-3">
                <div>
                  <p className="font-medium">Happy to hear about offers</p>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    {c.marketing_consent ? `Since ${fullTime(c.consent_at)}${c.consent_source ? ` (${c.consent_source.replace(/_/g, ' ')})` : ''}` :
                      c.opted_out_at ? `Opted out ${ago(c.opted_out_at)}` : 'Needed before new-listing alerts or offers are sent.'}
                  </p>
                </div>
                <Switch checked={c.marketing_consent} onCheckedChange={v => patch.mutate({ marketing_consent: v })} aria-label="Marketing consent" />
              </div>
              {c.tags.length > 0 && <Field label="Tags"><span className="flex flex-wrap gap-1">{c.tags.map(t => <span key={t} className="rounded-full border px-2 py-0.5 text-xs">{t}</span>)}</span></Field>}
              {Object.keys(c.interest ?? {}).length > 0 && (
                <Field label="Looking for"><InterestList interest={c.interest} /></Field>
              )}
            </dl>
          </section>
          {c.notes && (
            <section className="rounded-xl border bg-card p-5">
              <h2 className="text-sm font-semibold">Notes</h2>
              <p className="mt-2 whitespace-pre-wrap text-sm text-muted-foreground">{c.notes}</p>
            </section>
          )}
          <ContactLinks contactId={c.id} />
        </div>
        <Timeline contactId={c.id} />
      </div>
      <EditDialog c={c} open={editing} onOpenChange={setEditing} />
    </div>
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <div><dt className="mb-1 text-xs font-medium text-muted-foreground">{label}</dt><dd>{children}</dd></div>
}
const Muted = ({ children }: { children: ReactNode }) => <span className="text-muted-foreground">{children}</span>

function StagePicker({ value, onChange }: { value: Stage; onChange: (s: Stage) => void }) {
  const at = STAGES.indexOf(value)
  return (
    <div role="radiogroup" aria-label="Pipeline stage" className="mt-6 grid grid-cols-3 gap-1 rounded-xl border bg-card p-1 sm:grid-cols-6">
      {STAGES.map((s, i) => (
        <button key={s} role="radio" aria-checked={value === s} onClick={() => s !== value && onChange(s)}
          className={cn('relative rounded-lg px-2 py-2 text-sm transition-all',
            value === s ? (s === 'lost' ? 'bg-st-expired text-white' : 'bg-brand text-brand-foreground shadow-sm')
              : i < at && value !== 'lost' ? 'bg-brand-soft text-brand dark:bg-brand/15 dark:text-brand-bright' : 'text-muted-foreground hover:bg-subtle hover:text-foreground')}>
          {STAGE_LABEL[s]}
        </button>
      ))}
    </div>
  )
}

function MoneyInput({ value, onSave }: { value: number | null; onSave: (v: number | null) => void }) {
  const [text, setText] = useState(value != null ? String(value) : '')
  const commit = () => {
    const n = text.trim() === '' ? null : Number(text.replace(/[$,\s]/g, ''))
    if (n !== null && (Number.isNaN(n) || n < 0)) { setText(value != null ? String(value) : ''); return }
    if (n !== value) onSave(n)
  }
  return (
    <div className="relative">
      <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-sm text-muted-foreground">$</span>
      <Input value={text} onChange={e => setText(e.target.value)} onBlur={commit} onKeyDown={e => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
        inputMode="decimal" placeholder="—" className="h-8 pl-6" aria-label="Value in dollars" />
    </div>
  )
}

function InterestList({ interest }: { interest: Record<string, unknown> }) {
  const lines = interestLines(interest)
  return lines.length ? <ul className="space-y-0.5 text-sm">{lines.map(l => <li key={l}>{l}</li>)}</ul> : <Muted>Nothing noted yet</Muted>
}

const ACTOR: Record<Activity['actor'], string> = { ai: 'AI', staff: 'You', customer: 'Customer', system: '' }

function Timeline({ contactId }: { contactId: string }) {
  const tl = useTimeline(contactId)
  const tz = useBusiness().data?.profile.timezone
  const [note, setNote] = useState('')
  const add = useCrmMutation((text: string) => api(`/api/contacts/${contactId}/notes`, { method: 'POST', json: { text } }),
    { onSuccess: () => setNote('') })
  const submit = (e: FormEvent) => { e.preventDefault(); if (note.trim()) add.mutate(note.trim()) }

  return (
    <section className="rounded-xl border bg-card">
      <div className="border-b p-4 sm:p-5">
        <h2 className="text-sm font-semibold">Activity</h2>
        <form onSubmit={submit} className="mt-3 flex items-end gap-2">
          <Textarea value={note} onChange={e => setNote(e.target.value)} rows={2} placeholder="Add a note for the team…" aria-label="New note"
            onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) submit(e) }} className="min-h-0 resize-none" />
          <Button type="submit" size="icon" disabled={!note.trim() || add.isPending} aria-label="Save note">
            {add.isPending ? <Loader2 className="animate-spin" /> : <Send />}
          </Button>
        </form>
      </div>
      {tl.isPending ? <div className="p-5"><Skeleton className="h-40" /></div> : (
        <ol className="relative p-4 sm:p-5">
          {(tl.data?.activities ?? []).map((a, i, all) => {
            const Icon = activityIcon(a.kind)
            return (
              <li key={a.id} className="relative flex gap-3 pb-5 last:pb-0">
                {i < all.length - 1 && <span aria-hidden className="absolute left-[15px] top-8 bottom-0 w-px bg-border" />}
                <span className={cn('grid size-8 shrink-0 place-items-center rounded-full border bg-background',
                  a.actor === 'ai' && 'border-brand/30 bg-brand-soft text-brand dark:bg-brand/15 dark:text-brand-bright',
                  a.kind === 'escalated' && 'border-pop/40 bg-pop-soft text-pop-ink')}>
                  <Icon className="size-3.5" aria-hidden />
                </span>
                <div className="min-w-0 flex-1 pt-1">
                  <p className={cn('text-sm', a.kind === 'note' && 'whitespace-pre-wrap rounded-lg bg-subtle px-3 py-2')}>{a.kind === 'note' ? String(a.payload.text ?? a.summary) : a.summary}</p>
                  <p className="mt-1 text-xs text-muted-foreground" title={fullTime(a.at, tz)}>
                    {ACTOR[a.actor] && <span className="font-medium">{ACTOR[a.actor]} · </span>}{ago(a.at)}
                  </p>
                </div>
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}

function EditDialog({ c, open, onOpenChange }: { c: ContactDetail; open: boolean; onOpenChange: (v: boolean) => void }) {
  const [form, setForm] = useState({ name: c.name ?? '', phone: c.phone_display, email: c.email ?? '', notes: c.notes ?? '' })
  const save = useCrmMutation((body: typeof form) => api(`/api/contacts/${c.id}`, {
    method: 'PATCH', json: { name: body.name || null, phone: body.phone || null, email: body.email || null, notes: body.notes || null },
  }), { success: 'Saved', onSuccess: () => onOpenChange(false) })
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm(f => ({ ...f, [k]: e.target.value }))
  return (
    <Dialog open={open} onOpenChange={o => { if (o) setForm({ name: c.name ?? '', phone: c.phone_display, email: c.email ?? '', notes: c.notes ?? '' }); onOpenChange(o) }}>
      <DialogContent>
        <DialogHeader><DialogTitle>Edit contact</DialogTitle></DialogHeader>
        <form onSubmit={e => { e.preventDefault(); save.mutate(form) }} className="space-y-4">
          <div className="space-y-1.5"><Label htmlFor="e-name">Name</Label><Input id="e-name" value={form.name} onChange={set('name')} /></div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5"><Label htmlFor="e-phone">Phone</Label><Input id="e-phone" type="tel" value={form.phone} onChange={set('phone')} /></div>
            <div className="space-y-1.5"><Label htmlFor="e-email">Email</Label><Input id="e-email" type="email" value={form.email} onChange={set('email')} /></div>
          </div>
          <div className="space-y-1.5"><Label htmlFor="e-notes">Notes</Label><Textarea id="e-notes" rows={4} value={form.notes} onChange={set('notes')} /></div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" disabled={save.isPending}>{save.isPending && <Loader2 className="animate-spin" />}Save</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
