import { useState, type ReactNode } from 'react'
import { Check, Copy, Eye, Film, Globe, Loader2 } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Section } from '@/components/crm/common'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useCrmMutation } from '@/lib/crm/api'
import type { CrmSettings } from '@/lib/crm/types'

// Settings > AI front desk > Website widget: what goes on the business's own website with
// one line of code. Two parts, switched on separately: the chat bubble, and a section of
// their latest published posts. The owner lists the sites they may appear on (the server
// refuses everywhere else), copies the code, and sees opens, enquiries and which posts show.

type Widget = CrmSettings['widget']
interface WidgetLinks {
  script: string; snippet: string; live: boolean; hosts: string[]; page: string | null
  stats: { view: number; submit: number } | null
  feed_live: boolean; feed_snippet: string
}
interface FeedPreview {
  count: number; published: number
  posts: { id: string; text: string; date: string | null; image: string | null; alt: string | null; is_reel: boolean }[]
}

export function WebsiteWidgetSettings({ conf }: { conf: CrmSettings }) {
  const links = useQuery({ queryKey: ['crm-links'], queryFn: () => api<{ widget: WidgetLinks }>('/api/links') })
  const [w, setW] = useState<Widget>(conf.widget)
  const [domains, setDomains] = useState(conf.widget.allowed_domains.join('\n'))
  const [preview, setPreview] = useState(false)
  const save = useCrmMutation((widget: Widget) => api<CrmSettings>('/api/crm/settings', { method: 'PUT', json: { widget } }), { success: 'Saved' })

  const list = domains.split(/[\n,]+/).map(d => d.trim()).filter(Boolean)
  const draft: Widget = { ...w, allowed_domains: list }
  const dirty = JSON.stringify(draft) !== JSON.stringify(conf.widget)
  const l = links.data?.widget
  const switchOn = (next: Widget, on: boolean) => {
    if (on && !list.length) { toast.error('Add your website first, then switch it on.'); return }
    setW(next); save.mutate({ ...next, allowed_domains: list })
  }
  const showing = [l?.live && 'the chat bubble', l?.feed_live && 'your latest posts'].filter(Boolean)

  return (
    <Section title="Website widget"
      description="Put your front desk and your latest posts on your own website with one line of code. Chats and enquiries land in your inbox and contacts.">
      <p className="mb-4 flex items-start gap-2 rounded-md bg-subtle px-3 py-2 text-sm">
        <Globe className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
        {showing.length && l
          ? <span>Showing {showing.join(' and ')} on {l.hosts.join(', ')}.{l.live && l.stats && <> Chat opened {l.stats.view} times, {l.stats.submit} {l.stats.submit === 1 ? 'enquiry' : 'enquiries'}.</>}</span>
          : <span className="text-muted-foreground">Not showing on any website yet. Add your website, then switch on a part below.</span>}
      </p>

      <div className="space-y-1.5">
        <Label htmlFor="wg-domains">Your website</Label>
        <Textarea id="wg-domains" rows={2} value={domains} onChange={e => setDomains(e.target.value)} placeholder="example.com.au" />
        <p className="text-xs text-muted-foreground">One address per line. The version with www. is included automatically. Nothing shows on any other site.</p>
      </div>

      <Part title="Chat bubble" note="A button in the corner that opens a chat with your front desk, or a form to leave details."
        on={w.enabled} onToggle={on => switchOn({ ...w, enabled: on }, on)} label="Chat bubble on">
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5"><Label htmlFor="wg-label">Button text</Label>
            <Input id="wg-label" maxLength={40} value={w.label} onChange={e => setW({ ...w, label: e.target.value })} /></div>
          <div className="space-y-1.5"><Label htmlFor="wg-pos">Where on the page</Label>
            <select id="wg-pos" value={w.position} onChange={e => setW({ ...w, position: e.target.value as Widget['position'] })} className="h-9 w-full rounded-md border bg-background px-2 text-sm">
              <option value="right">Bottom right</option><option value="left">Bottom left</option>
            </select></div>
        </div>
        <Button variant="outline" size="sm" className="mt-3" onClick={() => setPreview(true)}><Eye />Preview the chat</Button>
      </Part>

      <Part title="Latest posts" note="Your most recent published posts, shown where you put them on your page. New posts appear by themselves."
        on={w.feed.enabled} onToggle={on => switchOn({ ...w, feed: { ...w.feed, enabled: on } }, on)} label="Latest posts on">
        <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_10rem]">
          <div className="space-y-1.5"><Label htmlFor="wg-feed-title">Heading <span className="font-normal text-muted-foreground">(optional)</span></Label>
            <Input id="wg-feed-title" maxLength={60} value={w.feed.title} onChange={e => setW({ ...w, feed: { ...w.feed, title: e.target.value } })} /></div>
          <div className="space-y-1.5"><Label htmlFor="wg-feed-count">How many</Label>
            <select id="wg-feed-count" value={w.feed.count} onChange={e => setW({ ...w, feed: { ...w.feed, count: Number(e.target.value) } })} className="h-9 w-full rounded-md border bg-background px-2 text-sm">
              {[3, 6, 9, 12].map(n => <option key={n} value={n}>{n} posts</option>)}
            </select></div>
        </div>
        <FeedPreviewList />
        {l && <CodeLine label="Put this where the posts should appear (for example on your home page):" code={l.feed_snippet} />}
      </Part>

      <div className="mt-4 flex justify-end">
        <Button disabled={!dirty || save.isPending} onClick={() => save.mutate(draft)}>{save.isPending && <Loader2 className="animate-spin" />}Save</Button>
      </div>

      {l && <Install snippet={l.snippet} />}
      <PreviewDialog open={preview} onOpenChange={setPreview} slug={conf.public_slug} />
    </Section>
  )
}

function Part({ title, note, on, onToggle, label, children }: {
  title: string; note: string; on: boolean; onToggle: (on: boolean) => void; label: string; children: ReactNode
}) {
  return (
    <div className="mt-5 rounded-lg border p-4">
      <div className="flex items-start justify-between gap-4">
        <div><p className="text-sm font-medium">{title}</p><p className="mt-0.5 text-xs text-muted-foreground">{note}</p></div>
        <label className="flex shrink-0 items-center gap-2 text-sm"><Switch checked={on} onCheckedChange={onToggle} aria-label={label} />{on ? 'On' : 'Off'}</label>
      </div>
      <div className="mt-4">{children}</div>
    </div>
  )
}

/** The posts the website would show right now, from the same code that serves the website. */
function FeedPreviewList() {
  const q = useQuery({ queryKey: ['crm-site-feed'], queryFn: () => api<FeedPreview>('/api/site-feed/preview') })
  if (!q.data) return null
  const { posts, published } = q.data
  if (!posts.length) {
    return <p className="mt-4 rounded-md bg-subtle px-3 py-2 text-xs text-muted-foreground">Nothing published yet. Your posts appear here, and on your website, once they go out.</p>
  }
  return (
    <div className="mt-4">
      <p className="text-xs text-muted-foreground">Showing the latest {posts.length} of {published} published.</p>
      <ul className="mt-2 grid grid-cols-3 gap-2 sm:grid-cols-6">
        {posts.map(p => (
          <li key={p.id} className="relative overflow-hidden rounded-md border bg-subtle" title={p.text}>
            {p.image ? <img src={p.image} alt={p.alt ?? ''} className="aspect-4/5 w-full object-cover" loading="lazy" />
              : <div className="flex aspect-4/5 items-center p-1.5 text-[10px] leading-tight text-muted-foreground">{p.text.slice(0, 80)}</div>}
            {p.is_reel && <span className="absolute left-1 top-1 inline-flex items-center gap-0.5 rounded-full bg-black/60 px-1.5 text-[10px] text-white"><Film className="size-2.5" />Reel</span>}
          </li>
        ))}
      </ul>
    </div>
  )
}

function CodeLine({ label, code }: { label: string; code: string }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try { await navigator.clipboard.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 1500) } catch { toast.error('Couldn’t copy. Select the code instead.') }
  }
  return (
    <div className="mt-4">
      <p className="text-xs text-muted-foreground">{label}</p>
      <pre className="mt-1.5 overflow-x-auto rounded-md bg-subtle px-3 py-2 font-mono text-xs">{code}</pre>
      <Button size="sm" variant="outline" className="mt-2" onClick={copy}>{copied ? <Check /> : <Copy />}{copied ? 'Copied' : 'Copy code'}</Button>
    </div>
  )
}

function Install({ snippet }: { snippet: string }) {
  return (
    <div className="mt-6 border-t pt-5">
      <p className="text-sm font-medium">Add it to your website</p>
      <CodeLine label="Paste this one line into your site, once, on every page. It runs both parts; your settings above apply straight away, with no need to paste it again." code={snippet} />
      <div className="mt-4 divide-y rounded-lg border text-sm">
        {GUIDES.map(([name, steps]) => (
          <details key={name} className="group px-3 py-2">
            <summary className="cursor-pointer font-medium marker:text-muted-foreground">{name}</summary>
            <p className="mt-1.5 text-muted-foreground">{steps}</p>
          </details>
        ))}
      </div>
      <p className="mt-2 text-[11px] text-muted-foreground">Menus move from time to time. If a step doesn’t match, search your website builder’s help for “add custom code” or “code injection”.</p>
    </div>
  )
}

// Wix and Squarespace steps checked against their help centres on 13 Oct 2026
// (support.wix.com "Embedding custom code on your site"; support.squarespace.com "Using code injection").
const GUIDES: [string, string][] = [
  ['WordPress', 'Install a header-and-footer code plugin (for example WPCode), add a new snippet in its footer section, paste the code and save. Some themes have their own “custom code” box that works too.'],
  ['Wix', 'In your site’s dashboard go to Settings, then Custom Code (under Development & integrations), and click Add Custom Code. Paste it, choose All pages, place it in Body - end, and click Apply. Your site needs to be published with a connected domain.'],
  ['Squarespace', 'Open Code Injection (Website Tools, then Code Injection), paste the code into the Footer field and save. Code injection is on the Core, Plus and Advanced plans and some older plans.'],
  ['Anything else', 'Paste the code just before the closing </body> tag of your site’s template, or ask whoever looks after your website to add it.'],
]

function PreviewDialog({ open, onOpenChange, slug }: { open: boolean; onOpenChange: (v: boolean) => void; slug: string }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Website widget preview</DialogTitle>
          <DialogDescription>What a visitor sees when they open it. Sending is off here; to try a real conversation, use “Test as a customer” in the inbox.</DialogDescription>
        </DialogHeader>
        {open && <iframe title="Widget preview" src={`/c/${encodeURIComponent(slug)}?embed=1&preview=1`} className="h-130 w-full rounded-lg border" />}
      </DialogContent>
    </Dialog>
  )
}
