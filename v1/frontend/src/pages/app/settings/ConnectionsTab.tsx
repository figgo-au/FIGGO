import { useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { AlertCircle, CheckCircle2, FlaskConical, Link2, Loader2, Megaphone, MessagesSquare, RefreshCw, Store } from 'lucide-react'
import { toast } from 'sonner'
import { FacebookIcon, InstagramIcon, WhatsAppIcon } from '@/components/crm/BrandIcons'
import { PageHeader } from '@/components/crm/common'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Switch } from '@/components/ui/switch'
import { api } from '@/lib/api'
import { errorMessage, useCrmMutation } from '@/lib/crm/api'
import { ago } from '@/lib/crm/format'
import { cn } from '@/lib/utils'

// Where CareTide posts and listens: link Instagram, Facebook, WhatsApp and Google Business
// (through Zernio, which holds the platform sign-ins), choose what each is used for, and see
// what's happening. Test mode shows how a channel works before the real account is linked.

interface Connection {
  id: string; platform: string; provider: string; status: string; mode: 'live' | 'test'; handle: string | null
  inbox_enabled: boolean; auto_reply: boolean; last_synced_at: string | null; last_error: string | null
}
interface PlatformRow {
  platform: string; provider: string; label: string; uses: string[]; status: string
  connection: Connection | null; available: boolean; unavailable_reason: string
}
interface ConnectionsInfo { platforms: PlatformRow[]; messenger: string; inbox_sync: boolean; chat_link: string; twilio: boolean }

const ICON: Record<string, typeof InstagramIcon> = {
  instagram: InstagramIcon, facebook: FacebookIcon, whatsapp: WhatsAppIcon, googlebusiness: Store as unknown as typeof InstagramIcon,
  google_ads: Megaphone as unknown as typeof InstagramIcon,
}
const USE_LABEL: Record<string, string> = { posts: 'Posts', reels: 'Reels', stories: 'Stories', dms: 'Messages', insights: 'Insights', reviews: 'Reviews', ads: 'Ads', conversions: 'Conversions' }

export function ConnectionsTab() {
  const q = useQuery({ queryKey: ['crm-connections'], queryFn: () => api<ConnectionsInfo>('/api/connections') })
  const [params, setParams] = useSearchParams()
  useEffect(() => {
    const ok = params.get('connected'), err = params.get('error')
    if (ok) toast.success(`${ok[0].toUpperCase()}${ok.slice(1)} linked`)
    if (err) toast.error(`Linking didn't finish: ${err}`)
    if (ok || err) setParams({}, { replace: true })
  }, [params, setParams])

  return (
    <div className="mx-auto max-w-5xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Settings" title="Connections"
        description="The accounts CareTide posts to and answers messages on. Signing in happens on each platform's own page; we never see your password." />
      {q.isPending || !q.data ? <Skeleton className="mt-8 h-96 rounded-xl" /> : (
        <div className="mt-8 space-y-4">
          {q.data.platforms.map(p => <PlatformCard key={p.platform} p={p} />)}
          <div className="flex flex-wrap items-center gap-4 rounded-xl border bg-card p-4 sm:p-5">
            <span className="grid size-10 place-items-center rounded-lg bg-brand-soft text-brand dark:bg-brand/20 dark:text-brand-bright"><MessagesSquare className="size-5" /></span>
            <div className="min-w-0 flex-1">
              <p className="font-medium">Website chat</p>
              <p className="truncate text-sm text-muted-foreground">Always on. Share <a className="text-brand hover:underline" href={q.data.chat_link} target="_blank" rel="noreferrer">{q.data.chat_link.replace(/^https?:\/\//, '')}</a></p>
            </div>
            <span className="inline-flex items-center gap-1 text-sm text-st-published"><CheckCircle2 className="size-4" />Live</span>
          </div>
          {q.data.messenger !== 'zernio' && (
            <p className="rounded-lg bg-subtle px-4 py-3 text-xs text-muted-foreground">
              This server is in <span className="font-medium text-foreground">safe mode</span> for messages: replies to Instagram, Facebook and WhatsApp are recorded but not sent (MESSENGER=dryrun).
              {!q.data.inbox_sync && ' New DMs are pulled when you press Sync, or by Zernio’s webhook once the app has a public address.'}
            </p>
          )}
        </div>
      )}
    </div>
  )
}

function PlatformCard({ p }: { p: PlatformRow }) {
  const Icon = ICON[p.platform] ?? Link2
  const c = p.connection
  const start = useCrmMutation(() => api<{ auth_url: string }>(`/api/connections/${p.platform}/start`, { method: 'POST' }),
    { onSuccess: r => { window.location.href = r.auth_url } })
  const testMode = useCrmMutation(() => api(`/api/connections/${p.platform}/test-mode`, { method: 'POST' }), { success: `${p.label} in test mode` })
  const patch = useCrmMutation((b: Partial<Connection>) => api(`/api/connections/${c!.id}`, { method: 'PATCH', json: b }))
  const disconnect = useCrmMutation(() => api(`/api/connections/${c!.id}/disconnect`, { method: 'POST' }), { success: 'Disconnected' })
  const sync = useCrmMutation(() => api<{ ok: boolean; filed?: number; error?: string }>(`/api/connections/${c!.id}/sync`, { method: 'POST' }),
    { success: r => r.ok ? `Synced: ${r.filed ?? 0} new message${r.filed === 1 ? '' : 's'}` : `Sync failed: ${r.error}` })
  const connected = c?.status === 'connected'
  const live = connected && c?.mode === 'live'
  const hasDms = p.uses.includes('dms')

  return (
    <div className="rounded-xl border bg-card p-4 sm:p-5">
      <div className="flex flex-wrap items-start gap-4">
        <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-subtle"><Icon className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-medium">{p.label}</p>
            {live && <span className="inline-flex items-center gap-1 rounded-full bg-st-published-soft px-2 py-0.5 text-xs text-st-published"><CheckCircle2 className="size-3" />{c?.handle ? `@${c.handle.replace(/^@/, '')}` : 'Linked'}</span>}
            {connected && c?.mode === 'test' && <span className="inline-flex items-center gap-1 rounded-full bg-st-awaiting-soft px-2 py-0.5 text-xs text-st-awaiting"><FlaskConical className="size-3" />Test mode</span>}
            {c?.status === 'pending' && <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">Waiting for sign-in…</span>}
            {c?.status === 'error' && <span className="inline-flex items-center gap-1 rounded-full bg-st-failed-soft px-2 py-0.5 text-xs text-st-failed"><AlertCircle className="size-3" />Needs attention</span>}
          </div>
          <p className="mt-1 flex flex-wrap gap-1">{p.uses.map(u => <span key={u} className="rounded border px-1.5 py-px text-[11px] text-muted-foreground">{USE_LABEL[u] ?? u}</span>)}</p>
          {!p.available && <p className="mt-2 text-sm text-muted-foreground">{p.unavailable_reason}</p>}
          {c?.last_error && <p className="mt-2 text-sm text-st-failed">{c.last_error}</p>}
          {live && c?.last_synced_at && <p className="mt-1 text-xs text-muted-foreground">Messages last checked {ago(c.last_synced_at)}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          {!live && p.available && (
            <Button onClick={() => start.mutate()} disabled={start.isPending}>{start.isPending ? <Loader2 className="animate-spin" /> : <Link2 />}{c?.status === 'pending' ? 'Try again' : 'Link account'}</Button>
          )}
          {!connected && p.provider === 'zernio' && (
            <Button variant="outline" onClick={() => testMode.mutate()} disabled={testMode.isPending} title="See how it works without linking a real account"><FlaskConical />Test mode</Button>
          )}
          {live && hasDms && <Button variant="outline" onClick={() => sync.mutate()} disabled={sync.isPending}>{sync.isPending ? <Loader2 className="animate-spin" /> : <RefreshCw />}Sync</Button>}
          {connected && <Button variant="ghost" onClick={() => { if (window.confirm(`Stop using ${p.label} in CareTide?`)) disconnect.mutate() }}>Disconnect</Button>}
        </div>
      </div>
      {connected && hasDms && (
        <div className="mt-4 grid gap-3 border-t pt-4 sm:grid-cols-2">
          <Toggle label="Show messages in the inbox" note="New DMs arrive in Inbox and on each contact." checked={c!.inbox_enabled} onChange={v => patch.mutate({ inbox_enabled: v })} />
          <Toggle label="AI answers automatically" note="It books, answers from your facts, and hands over when a person is needed." checked={c!.auto_reply} onChange={v => patch.mutate({ auto_reply: v })} disabled={!c!.inbox_enabled} />
        </div>
      )}
      {start.isError && <p className="mt-3 text-sm text-st-failed">{errorMessage(start.error)}</p>}
    </div>
  )
}

function Toggle({ label, note, checked, onChange, disabled }: { label: string; note: string; checked: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <label className={cn('flex items-start justify-between gap-3 rounded-lg bg-subtle p-3', disabled && 'opacity-50')}>
      <span><span className="block text-sm font-medium">{label}</span><span className="block text-xs text-muted-foreground">{note}</span></span>
      <Switch checked={checked} onCheckedChange={onChange} disabled={disabled} aria-label={label} />
    </label>
  )
}
