import { useState } from 'react'
import { Check, Copy, Eye, Globe, Loader2 } from 'lucide-react'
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

// Settings > AI front desk > Website widget: the chat bubble for the business's own site.
// The owner lists the sites it may appear on (the server refuses to show it anywhere else),
// copies one line into their site, and sees how many people opened it and enquired.

type Widget = CrmSettings['widget']
interface WidgetLinks {
  script: string; snippet: string; live: boolean; hosts: string[]; page: string | null
  stats: { view: number; submit: number } | null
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
  const live = links.data?.widget.live ?? false
  const toggle = (on: boolean) => {
    if (on && !list.length) { toast.error('Add your website first, then switch it on.'); return }
    const next = { ...draft, enabled: on }
    setW(next); save.mutate(next)
  }

  return (
    <Section title="Website widget"
      description="A chat bubble on your own website. Visitors chat with your front desk or leave their details, and it all lands in your inbox and contacts."
      action={<label className="flex items-center gap-2 text-sm"><Switch checked={w.enabled} onCheckedChange={toggle} aria-label="Website widget on" />{w.enabled ? 'On' : 'Off'}</label>}>
      <p className="mb-4 flex items-start gap-2 rounded-md bg-subtle px-3 py-2 text-sm">
        <Globe className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
        {live
          ? <span>Showing on {links.data!.widget.hosts.join(', ')}.{links.data!.widget.stats && <> Opened {links.data!.widget.stats.view} times, {links.data!.widget.stats.submit} {links.data!.widget.stats.submit === 1 ? 'enquiry' : 'enquiries'}.</>}</span>
          : <span className="text-muted-foreground">{w.enabled ? 'Add your website below and save to start showing it.' : 'Off: not showing on any website.'}</span>}
      </p>

      <div className="space-y-1.5">
        <Label htmlFor="wg-domains">Your website</Label>
        <Textarea id="wg-domains" rows={2} value={domains} onChange={e => setDomains(e.target.value)} placeholder="example.com.au" />
        <p className="text-xs text-muted-foreground">One address per line. The version with www. is included automatically. It won’t show on any other site.</p>
      </div>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5"><Label htmlFor="wg-label">Button text</Label>
          <Input id="wg-label" maxLength={40} value={w.label} onChange={e => setW({ ...w, label: e.target.value })} /></div>
        <div className="space-y-1.5"><Label htmlFor="wg-pos">Where on the page</Label>
          <select id="wg-pos" value={w.position} onChange={e => setW({ ...w, position: e.target.value as Widget['position'] })} className="h-9 w-full rounded-md border bg-background px-2 text-sm">
            <option value="right">Bottom right</option><option value="left">Bottom left</option>
          </select></div>
      </div>
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <Button variant="outline" onClick={() => setPreview(true)}><Eye />Preview</Button>
        <Button disabled={!dirty || save.isPending} onClick={() => save.mutate(draft)}>{save.isPending && <Loader2 className="animate-spin" />}Save</Button>
      </div>

      {links.data && <Install snippet={links.data.widget.snippet} />}
      <PreviewDialog open={preview} onOpenChange={setPreview} slug={conf.public_slug} />
    </Section>
  )
}

function Install({ snippet }: { snippet: string }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try { await navigator.clipboard.writeText(snippet); setCopied(true); setTimeout(() => setCopied(false), 1500) } catch { toast.error('Couldn’t copy. Select the code instead.') }
  }
  return (
    <div className="mt-6 border-t pt-5">
      <p className="text-sm font-medium">Add it to your website</p>
      <p className="mt-1 text-xs text-muted-foreground">Paste this one line into your site, once, on every page. Your settings above apply straight away, with no need to paste it again.</p>
      <pre className="mt-2 overflow-x-auto rounded-md bg-subtle px-3 py-2 font-mono text-xs">{snippet}</pre>
      <Button size="sm" variant="outline" className="mt-2" onClick={copy}>{copied ? <Check /> : <Copy />}{copied ? 'Copied' : 'Copy code'}</Button>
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
