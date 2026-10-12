import { useState, type FormEvent } from 'react'
import { Check, Copy, ExternalLink, Loader2, Pencil, Plus } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { PageHeader, Section } from '@/components/crm/common'
import { WebsiteWidgetSettings } from '@/components/crm/WebsiteWidgetSettings'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useCrmMutation, useCrmSettings, useKnowledge } from '@/lib/crm/api'
import type { CrmSettings, KnowledgeItem } from '@/lib/crm/types'
import { cn } from '@/lib/utils'

// The AI front desk: what it's called, the owner's own rules, and the facts it may give
// customers. It answers only from what's written here, so an unanswered question becomes
// "let me check with the team", never a guess.

export function AssistantTab() {
  const conf = useCrmSettings()
  return (
    <div className="mx-auto max-w-5xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Settings" title="AI front desk"
        description="Answers your website chat, Instagram, Facebook and WhatsApp messages and phone calls, books people in, and hands over when a person is needed." />
      {conf.isPending || !conf.data ? <Skeleton className="mt-8 h-96 rounded-xl" /> : (
        <div className="mt-8 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="space-y-6">
            <Behaviour key={JSON.stringify(conf.data.assistant)} conf={conf.data} />
            <Knowledge />
            <WebsiteWidgetSettings key={JSON.stringify(conf.data.widget)} conf={conf.data} />
          </div>
          <ChatLink slug={conf.data.public_slug} />
        </div>
      )}
    </div>
  )
}

function Behaviour({ conf }: { conf: CrmSettings }) {
  const [a, setA] = useState(conf.assistant)
  const save = useCrmMutation((assistant: CrmSettings['assistant']) => api('/api/crm/settings', { method: 'PUT', json: { assistant } }), { success: 'Saved' })
  const dirty = JSON.stringify(a) !== JSON.stringify(conf.assistant)
  return (
    <Section title="How it behaves" action={
      <label className="flex items-center gap-2 text-sm"><Switch checked={a.enabled} onCheckedChange={v => { const next = { ...a, enabled: v }; setA(next); save.mutate(next) }} aria-label="AI front desk on" />{a.enabled ? 'On' : 'Off'}</label>
    }>
      {!a.enabled && <p className="mb-4 rounded-md bg-st-awaiting-soft px-3 py-2 text-sm text-st-awaiting">Off: new messages still arrive in the inbox and you’re notified, but nobody answers until you do.</p>}
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5"><Label htmlFor="a-name">Its name (optional)</Label><Input id="a-name" value={a.name} onChange={e => setA({ ...a, name: e.target.value })} placeholder="e.g. Wren" />
          <p className="text-xs text-muted-foreground">It always says it’s an AI assistant.</p></div>
        <div className="space-y-1.5"><Label htmlFor="a-handover">When it hands over, say</Label><Input id="a-handover" value={a.handover_note} onChange={e => setA({ ...a, handover_note: e.target.value })} placeholder="e.g. Sophie will call you back today" /></div>
      </div>
      <div className="mt-4 space-y-1.5">
        <Label htmlFor="a-extra">Your rules</Label>
        <Textarea id="a-extra" rows={3} value={a.extra_instructions} onChange={e => setA({ ...a, extra_instructions: e.target.value })}
          placeholder="e.g. Never discuss commission rates. Always offer an appraisal to anyone thinking of selling." />
      </div>
      <div className="mt-4 flex justify-end"><Button disabled={!dirty || save.isPending} onClick={() => save.mutate(a)}>{save.isPending && <Loader2 className="animate-spin" />}Save</Button></div>
    </Section>
  )
}

function Knowledge() {
  const q = useKnowledge()
  const [draft, setDraft] = useState({ title: '', body: '' })
  const [editing, setEditing] = useState<string | null>(null)
  const add = useCrmMutation((b: typeof draft) => api<KnowledgeItem>('/api/knowledge', { method: 'POST', json: b }),
    { success: 'Added. The AI will use it from the next message.', onSuccess: () => setDraft({ title: '', body: '' }) })
  const patch = useCrmMutation(({ id, ...b }: { id: string; title?: string; body?: string; active?: boolean }) => api(`/api/knowledge/${id}`, { method: 'PATCH', json: b }),
    { onSuccess: () => setEditing(null) })
  const items = q.data?.items ?? []
  const asked = new Set(items.map(i => i.title))
  const submit = (e: FormEvent) => { e.preventDefault(); if (draft.title.trim() && draft.body.trim()) add.mutate(draft) }

  return (
    <Section title="What it knows" description="The facts it can give customers. Anything not here, it offers to check with the team.">
      {q.isPending ? <Skeleton className="h-32" /> : (
        <>
          {items.length > 0 && (
            <ul className="mb-5 divide-y rounded-lg border">
              {items.map(it => editing === it.id ? (
                <EditItem key={it.id} it={it} onSave={b => patch.mutate({ id: it.id, ...b })} onCancel={() => setEditing(null)} />
              ) : (
                <li key={it.id} className={cn('flex gap-3 px-3 py-2.5', !it.active && 'opacity-50')}>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium">{it.title}</p>
                    <p className="line-clamp-2 text-sm text-muted-foreground">{it.body}</p>
                  </div>
                  <div className="flex shrink-0 items-start gap-1">
                    <Button size="icon-sm" variant="ghost" onClick={() => setEditing(it.id)} aria-label={`Edit ${it.title}`}><Pencil /></Button>
                    <Switch checked={it.active} onCheckedChange={v => patch.mutate({ id: it.id, active: v })} aria-label={`Use ${it.title}`} className="mt-1" />
                  </div>
                </li>
              ))}
            </ul>
          )}
          {q.data && q.data.starters.some(s => !asked.has(s)) && (
            <div className="mb-4">
              <p className="mb-2 text-xs font-medium text-muted-foreground">Questions customers often ask. Click one to answer it:</p>
              <div className="flex flex-wrap gap-1.5">
                {q.data.starters.filter(s => !asked.has(s)).map(s => (
                  <button key={s} onClick={() => setDraft({ title: s, body: '' })} className="rounded-full border px-2.5 py-1 text-left text-xs hover:border-brand/50 hover:bg-brand-soft dark:hover:bg-brand/15">{s}</button>
                ))}
              </div>
            </div>
          )}
          <form onSubmit={submit} className="space-y-2 rounded-lg bg-subtle p-3">
            <Input value={draft.title} onChange={e => setDraft(d => ({ ...d, title: e.target.value }))} placeholder="Question or topic, e.g. Parking" aria-label="Question or topic" />
            <Textarea value={draft.body} onChange={e => setDraft(d => ({ ...d, body: e.target.value }))} rows={3} placeholder="The answer, in your own words" aria-label="Answer" />
            <div className="flex justify-end"><Button type="submit" size="sm" disabled={!draft.title.trim() || !draft.body.trim() || add.isPending}>{add.isPending ? <Loader2 className="animate-spin" /> : <Plus />}Add answer</Button></div>
          </form>
        </>
      )}
    </Section>
  )
}

function EditItem({ it, onSave, onCancel }: { it: KnowledgeItem; onSave: (b: { title: string; body: string }) => void; onCancel: () => void }) {
  const [t, setT] = useState(it.title)
  const [b, setB] = useState(it.body)
  return (
    <li className="space-y-2 p-3">
      <Input value={t} onChange={e => setT(e.target.value)} aria-label="Question or topic" />
      <Textarea value={b} onChange={e => setB(e.target.value)} rows={3} aria-label="Answer" />
      <div className="flex justify-end gap-2"><Button size="sm" variant="ghost" onClick={onCancel}>Cancel</Button><Button size="sm" onClick={() => onSave({ title: t, body: b })}>Save</Button></div>
    </li>
  )
}

function ChatLink({ slug }: { slug: string }) {
  const links = useQuery({ queryKey: ['crm-links'], queryFn: () => api<{ chat: string; hub: string; hub_stats: { view: number; submit: number } }>('/api/links') })
  const chat = links.data?.chat ?? `${window.location.origin}/c/${slug}`
  return (
    <Section title="Your links" description="Put these in your Instagram bio, Google profile and email signature. No app or account needed for customers.">
      <LinkRow label="Chat with your front desk" url={chat} />
      {links.data && <LinkRow label={`Link in bio (${links.data.hub_stats.view} views, ${links.data.hub_stats.submit} enquiries)`} url={links.data.hub} />}
    </Section>
  )
}

function LinkRow({ label, url }: { label: string; url: string }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); setCopied(true); setTimeout(() => setCopied(false), 1500) } catch { toast.error('Couldn’t copy. Select the link instead.') }
  }
  return (
    <div className="mb-4 last:mb-0">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      <p className="mt-1 break-all rounded-md bg-subtle px-3 py-2 font-mono text-xs">{url}</p>
      <div className="mt-2 flex gap-2">
        <Button size="sm" variant="outline" onClick={copy}>{copied ? <Check /> : <Copy />}{copied ? 'Copied' : 'Copy'}</Button>
        <Button size="sm" variant="outline" render={<a href={url} target="_blank" rel="noreferrer" />} nativeButton={false}><ExternalLink />Open</Button>
      </div>
    </div>
  )
}
