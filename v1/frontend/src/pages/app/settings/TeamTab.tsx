import { useState, type FormEvent } from 'react'
import { Loader2, Pencil, Plus, Users } from 'lucide-react'
import { ContactAvatar, EmptyState, PageHeader } from '@/components/crm/common'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Switch } from '@/components/ui/switch'
import { api } from '@/lib/api'
import { useCrmMeta, useCrmMutation, useTeam } from '@/lib/crm/api'
import type { Member } from '@/lib/crm/types'
import { display } from '@/lib/crm/phone'

// Who works here: leads are assigned to them, bookings are made with them, and in real
// estate the sales agent / property manager split is what a rental-to-sales referral moves
// a customer between.

export function TeamTab() {
  const team = useTeam()
  const meta = useCrmMeta()
  const roles = meta.data?.roles ?? []
  const [form, setForm] = useState({ name: '', role: 'staff', email: '', phone: '' })
  const add = useCrmMutation((b: typeof form) => api<Member>('/api/team', { method: 'POST', json: { ...b, email: b.email || null, phone: b.phone || null } }),
    { success: m => `${m.name} added`, onSuccess: () => setForm({ name: '', role: 'staff', email: '', phone: '' }) })
  const patch = useCrmMutation(({ id, ...body }: { id: string } & Record<string, unknown>) => api(`/api/team/${id}`, { method: 'PATCH', json: body }))
  const submit = (e: FormEvent) => { e.preventDefault(); if (form.name.trim()) add.mutate(form) }
  const [editing, setEditing] = useState<string | null>(null)

  return (
    <div className="mx-auto max-w-5xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Settings" title="Team" description="The people leads are assigned to and bookings are made with." />
      <div className="mt-8 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        {team.isPending ? <Skeleton className="h-64 rounded-xl" /> : !team.data?.members.length ? (
          <EmptyState icon={Users} title="Just you so far">Add the people who take calls, run appointments or sell, so leads and bookings can go to the right person.</EmptyState>
        ) : (
          <ul className="divide-y overflow-hidden rounded-xl border bg-card">
            {team.data.members.map(m => (
              <li key={m.id} className="px-4 py-3 sm:px-5">
                <div className="flex flex-wrap items-center gap-3">
                  <ContactAvatar name={m.name} id={m.id} />
                  <div className="min-w-40 flex-1">
                    <p className="truncate text-sm font-medium">{m.name}</p>
                    <p className="truncate text-xs text-muted-foreground">{[m.email, display(m.phone_e164)].filter(Boolean).join(' · ') || 'No email or mobile yet'}</p>
                  </div>
                  <select value={m.role} onChange={e => patch.mutate({ id: m.id, role: e.target.value })} aria-label={`${m.name}'s role`}
                    className="order-2 h-8 rounded-md border bg-background px-2 text-sm sm:order-none">
                    {roles.map(r => <option key={r.id} value={r.id}>{r.label}</option>)}
                  </select>
                  <label className="order-2 flex items-center gap-2 text-xs text-muted-foreground sm:order-none">
                    <Switch checked={m.active} onCheckedChange={v => patch.mutate({ id: m.id, active: v })} aria-label={`${m.name} active`} />Active
                  </label>
                  {/* On a phone the pencil sits beside the name; the role and switch take the next line. */}
                  <Button variant="ghost" size="icon-sm" className="order-1 sm:order-none" aria-label={`Edit ${m.name}'s details`} aria-expanded={editing === m.id}
                    onClick={() => setEditing(editing === m.id ? null : m.id)}><Pencil /></Button>
                </div>
                {editing === m.id && <MemberDetails member={m} onDone={() => setEditing(null)} />}
              </li>
            ))}
          </ul>
        )}
        <form onSubmit={submit} className="h-fit space-y-4 rounded-xl border bg-card p-5">
          <h2 className="text-sm font-semibold">Add someone</h2>
          <div className="space-y-1.5"><Label htmlFor="m-name">Name</Label><Input id="m-name" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} /></div>
          <div className="space-y-1.5">
            <Label htmlFor="m-role">Role</Label>
            <select id="m-role" value={form.role} onChange={e => setForm(f => ({ ...f, role: e.target.value }))} className="h-9 w-full rounded-md border bg-background px-2 text-sm">
              {roles.map(r => <option key={r.id} value={r.id}>{r.label}</option>)}
            </select>
          </div>
          <div className="space-y-1.5"><Label htmlFor="m-email">Email</Label><Input id="m-email" type="email" value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))} /></div>
          <div className="space-y-1.5"><Label htmlFor="m-phone">Mobile</Label><Input id="m-phone" type="tel" value={form.phone} onChange={e => setForm(f => ({ ...f, phone: e.target.value }))} /></div>
          <Button type="submit" className="w-full" disabled={!form.name.trim() || add.isPending}>
            {add.isPending ? <Loader2 className="animate-spin" /> : <Plus />}Add to team
          </Button>
        </form>
      </div>
    </div>
  )
}

// A member's name, email and mobile, edited in place under their row. The server checks the
// mobile is an Australian number and the email looks like one; its message is shown as is.
function MemberDetails({ member, onDone }: { member: Member; onDone: () => void }) {
  const [f, setF] = useState({ name: member.name, email: member.email ?? '', phone: display(member.phone_e164) ?? '' })
  const save = useCrmMutation((b: typeof f) => api<Member>(`/api/team/${member.id}`, { method: 'PATCH', json: { name: b.name, email: b.email.trim() || null, phone: b.phone.trim() || null } }),
    { success: m => `${m.name} updated`, onSuccess: onDone })
  const submit = (e: FormEvent) => { e.preventDefault(); if (f.name.trim()) save.mutate(f) }
  const id = (k: string) => `md-${member.id}-${k}`
  return (
    <form onSubmit={submit} className="mt-3 grid gap-3 rounded-lg border bg-subtle/60 p-3 sm:grid-cols-3">
      <div className="space-y-1"><Label htmlFor={id('name')}>Name</Label>
        <Input id={id('name')} value={f.name} onChange={e => setF(v => ({ ...v, name: e.target.value }))} required maxLength={120} /></div>
      <div className="space-y-1"><Label htmlFor={id('email')}>Email</Label>
        <Input id={id('email')} type="email" value={f.email} onChange={e => setF(v => ({ ...v, email: e.target.value }))} maxLength={254} /></div>
      <div className="space-y-1"><Label htmlFor={id('phone')}>Mobile</Label>
        <Input id={id('phone')} type="tel" inputMode="tel" value={f.phone} onChange={e => setF(v => ({ ...v, phone: e.target.value }))} maxLength={40} /></div>
      <div className="flex justify-end gap-2 sm:col-span-3">
        <Button type="button" variant="ghost" size="sm" onClick={onDone}>Cancel</Button>
        <Button type="submit" size="sm" disabled={!f.name.trim() || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />}Save</Button>
      </div>
    </form>
  )
}
