import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, CircleDashed, ImagePlus, Info, Loader2, Palette, ShieldCheck, Trash2, Upload } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { api, ApiError } from '@/lib/api'
import { useBusiness } from '@/lib/queries'
import { useSession } from '@/lib/session'
import { PLATFORM_LABEL, type Platform } from '@/lib/types'
import { ensureRights, pickFiles, uploadFiles, type Asset, type BrandSettings } from '@/lib/uploads'
import { cn } from '@/lib/utils'

// Everything the agent writes from, and everything the pictures are made from: the
// business profile, connected accounts, logo and colours, the business's own photos and
// style references. New photos and a new logo redraw open posts on the server.

const card = 'rounded-xl border bg-card'

export function BusinessPage() {
  const business = useBusiness()
  const assets = useQuery({ queryKey: ['brandAssets'], queryFn: () => api<Asset[]>('/api/brand/assets') })
  const kit = useQuery({ queryKey: ['brandSettings'], queryFn: () => api<BrandSettings>('/api/brand/settings'), retry: false })
  const p = business.data?.profile
  const word = p?.industry === 'real_estate' ? 'agency' : 'business'

  return (
    <div className="mx-auto max-w-5xl px-4 py-6 sm:px-8 sm:py-10">
      <header>
        <p className="text-sm text-muted-foreground">Business</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">{p?.name ?? 'Your business'}</h1>
        <p className="mt-2 max-w-2xl text-sm text-muted-foreground">What every post is written from, and what its pictures are made from.</p>
      </header>

      {!p ? <Skeleton className="mt-8 h-80 rounded-xl" /> : (
        <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-[1fr_340px] [&>*]:min-w-0">
          <div className="space-y-6">
            {kit.data && !kit.data.rights_acknowledged_at && <RightsBanner text={kit.data.rights_text} />}
            {kit.data && <LogoAndColours kit={kit.data} logo={assets.data?.find(a => a.kind === 'logo')} />}
            <PhotoSection title={`Your ${word}`} kinds={['office', 'team']}
              note={`Real photos of your office and team. Posts about your ${word} use only these; with none, those posts are designed graphics. We never invent staff.`}
              assets={assets.data} buttons={[['office', 'Add office photos'], ['team', 'Add team photos']]} />
            <PhotoSection title="Your area" kinds={['locality']} withSuburb={p.suburb}
              note="Real photos of the suburbs you work in: streets, parks, the water. Local posts use these before any illustration; in a listing campaign they are marked “Location shot”."
              assets={assets.data} buttons={[['locality', 'Add local photos']]} />
            <PhotoSection title="Style references" kinds={['style']}
              note="Posts or posters you like the look of. It is easier to show your taste than describe it. These are never published."
              assets={assets.data} buttons={[['style', 'Add references']]} />
          </div>
          <div className="space-y-6">
            <Profile />
            <Accounts />
          </div>
        </div>
      )}
    </div>
  )
}

function Head({ title, note, icon: Icon }: { title: string; note?: string; icon?: typeof Info }) {
  return (
    <div className="border-b px-5 py-4">
      <h2 className="flex items-center gap-2 font-semibold tracking-tight">{Icon && <Icon className="size-4 text-brand" aria-hidden />}{title}</h2>
      {note && <p className="mt-1 text-sm text-muted-foreground">{note}</p>}
    </div>
  )
}

function Profile() {
  const p = useBusiness().data!.profile
  const list = (v: unknown) => (Array.isArray(v) ? v.filter(Boolean).join(', ') : typeof v === 'string' ? v : '')
  const team = Array.isArray(p.team) ? (p.team as { name: string; role: string }[]).map(m => `${m.name} (${m.role})`).join(', ') : ''
  const rows: [string, string][] = ([
    ['Industry', String(p.industry ?? '').replace(/_/g, ' ')],
    ['Based in', [p.suburb, p.state].filter(Boolean).join(' ')],
    ['Areas served', list(p.areas_served)],
    ['Team', team],
    ['Phone', list(p.phone)],
    ['Website', list(p.website)],
    ['Instagram', list(p.instagram_handle)],
    ['Timezone', String(p.timezone ?? '')],
  ] as [string, string][]).filter(([, v]) => v)
  const voice = typeof p.brand_voice === 'string' ? p.brand_voice : ''
  const avoid = Array.isArray(p.avoid) ? (p.avoid as string[]) : []
  return (
    <section className={card}>
      <Head title="Profile" />
      <dl className="divide-y text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="grid grid-cols-[7rem_1fr] gap-3 px-5 py-2.5">
            <dt className="text-muted-foreground">{k}</dt><dd className="min-w-0 break-words">{v}</dd>
          </div>
        ))}
      </dl>
      <div className="border-t px-5 py-4 text-sm">
        <p className="font-medium">How you sound</p>
        <p className="mt-1 text-muted-foreground">{voice || 'Not set, so posts use a neutral, friendly local tone.'}</p>
        {avoid.length > 0 && <p className="mt-2 text-muted-foreground"><span className="font-medium text-foreground">Never:</span> {avoid.join('; ')}</p>}
      </div>
    </section>
  )
}

function Accounts() {
  const b = useBusiness().data!
  const open = useSession().data?.open
  return (
    <section className={card}>
      <Head title="Connected accounts" />
      <ul className="divide-y text-sm">
        {(Object.entries(b.connected) as [Platform, boolean][]).map(([k, on]) => (
          <li key={k} className="flex items-center justify-between px-5 py-3">
            <span>{PLATFORM_LABEL[k] ?? k}</span>
            <span className={cn('inline-flex items-center gap-1.5 text-xs font-medium', on ? 'text-st-published' : 'text-muted-foreground')}>
              {on ? <CheckCircle2 className="size-3.5" /> : <CircleDashed className="size-3.5" />}{on ? 'Connected' : 'Not connected'}
            </span>
          </li>
        ))}
      </ul>
      {!b.live && (
        <p className="flex gap-2 border-t px-5 py-3 text-xs text-muted-foreground">
          <Info className="mt-px size-3.5 shrink-0" />Publishing is simulated: approved posts move through the calendar as they would live, but nothing reaches a real account yet.
        </p>
      )}
      {open && (
        <p className="flex gap-2 border-t px-5 py-3 text-xs text-muted-foreground">
          <Info className="mt-px size-3.5 shrink-0" />Local mode: sign-in is off on this server, so everything here belongs to the built-in demo business.
        </p>
      )}
    </section>
  )
}

function RightsBanner({ text }: { text: string }) {
  const qc = useQueryClient()
  const [busy, setBusy] = useState(false)
  return (
    <label className="flex cursor-pointer gap-3 rounded-xl border border-brand/30 bg-brand-soft p-4 text-sm">
      <input type="checkbox" disabled={busy} className="mt-0.5 size-4 accent-[var(--brand)]" onChange={async e => {
        if (!e.target.checked) return
        setBusy(true)
        try {
          await api('/api/brand/settings', { method: 'PUT', json: { rights_acknowledged: true } })
          toast.success('Thanks. You can add photos now.')
          await qc.invalidateQueries({ queryKey: ['brandSettings'] })
        } catch (err) { toast.error(err instanceof ApiError ? err.message : 'Could not save that.'); e.target.checked = false }
        finally { setBusy(false) }
      }} />
      <span><ShieldCheck className="mb-1 inline size-4 text-brand" /> {text}</span>
    </label>
  )
}

function useRefreshBrand() {
  const qc = useQueryClient()
  return () => Promise.all([
    qc.invalidateQueries({ queryKey: ['brandAssets'] }),
    qc.invalidateQueries({ queryKey: ['brandSettings'] }),
    qc.invalidateQueries({ queryKey: ['campaigns'] }),   // open posts are being redrawn
  ])
}

function LogoAndColours({ kit, logo }: { kit: BrandSettings; logo?: Asset }) {
  const refresh = useRefreshBrand()
  const [primary, setPrimary] = useState(kit.primary ?? kit.effective.primary)
  const [accent, setAccent] = useState(kit.accent ?? kit.effective.accent)
  const [busy, setBusy] = useState<'logo' | 'colours' | 'remove' | null>(null)
  // The server stores colours upper-case and the picker gives lower-case: compare loosely.
  const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase()
  const changed = !same(primary, kit.primary ?? kit.effective.primary) || !same(accent, kit.accent ?? kit.effective.accent)

  const uploadLogo = async () => {
    if (!(await ensureRights())) return
    const files = await pickFiles(false)
    if (!files.length) return
    setBusy('logo')
    const ok = await uploadFiles('/api/brand/assets', files, { kind: 'logo' })
    if (ok) toast.success('Logo saved. Your open posts are being redrawn.')
    await refresh(); setBusy(null)
  }
  const removeLogo = async () => {
    if (!logo || !window.confirm('Remove your logo from future posts?')) return
    setBusy('remove')
    try { await api(`/api/brand/assets/${logo.id}`, { method: 'DELETE' }); toast.success('Logo removed.') }
    catch (e) { toast.error(e instanceof ApiError ? e.message : 'Could not remove it.') }
    await refresh(); setBusy(null)
  }
  const saveColours = async () => {
    setBusy('colours')
    try { await api('/api/brand/settings', { method: 'PUT', json: { primary, accent } }); toast.success('Colours saved. Your open posts are being redrawn.') }
    catch (e) { toast.error(e instanceof ApiError ? e.message : 'Could not save the colours.') }
    await refresh(); setBusy(null)
  }

  return (
    <section className={card}>
      <Head icon={Palette} title="Logo and colours" note="Your logo sits small on every post; we never redraw it. Colours set the brand graphics and accents." />
      <div className="grid gap-6 p-5 sm:grid-cols-2">
        <div>
          <p className="text-sm font-medium">Logo</p>
          <div className="mt-3 flex items-center gap-4">
            <div className="grid size-20 place-items-center overflow-hidden rounded-xl border bg-subtle">
              {logo ? <img src={`/api/brand/assets/${logo.id}/file`} alt="Your logo" className="max-h-16 max-w-16 object-contain" />
                : <ImagePlus className="size-5 text-muted-foreground" aria-hidden />}
            </div>
            <div className="flex flex-col gap-2">
              <Button size="sm" variant="outline" disabled={!!busy} onClick={uploadLogo}>
                {busy === 'logo' ? <Loader2 className="animate-spin" /> : <Upload />}{logo ? 'Replace' : 'Upload logo'}
              </Button>
              {logo && <Button size="sm" variant="ghost" disabled={!!busy} onClick={removeLogo}><Trash2 /> Remove</Button>}
            </div>
          </div>
        </div>
        <div>
          <p className="text-sm font-medium">Colours</p>
          <div className="mt-3 flex flex-wrap items-center gap-4">
            {([['Main', primary, setPrimary], ['Accent', accent, setAccent]] as const).map(([label, v, set]) => (
              <label key={label} className="flex cursor-pointer items-center gap-2 text-sm">
                <span className="relative size-10 overflow-hidden rounded-lg border shadow-sm" style={{ background: v }}>
                  <input type="color" value={v} onChange={e => set(e.target.value)} className="absolute inset-0 size-full cursor-pointer opacity-0" aria-label={`${label} colour`} />
                </span>
                <span><span className="block font-medium">{label}</span><span className="font-mono text-xs uppercase text-muted-foreground">{v}</span></span>
              </label>
            ))}
          </div>
          {changed && <Button size="sm" className="mt-3" disabled={!!busy} onClick={saveColours}>{busy === 'colours' && <Loader2 className="animate-spin" />}Save colours</Button>}
          {kit.primary && !kit.colours_set_by_owner && <p className="mt-2 text-xs text-muted-foreground">Suggested from your logo. Change them if they are not quite right.</p>}
        </div>
      </div>
    </section>
  )
}

function PhotoSection({ title, note, kinds, assets, buttons, withSuburb }: {
  title: string; note: string; kinds: Asset['kind'][]; assets?: Asset[]
  buttons: [Asset['kind'], string][]; withSuburb?: string
}) {
  const refresh = useRefreshBrand()
  const [busy, setBusy] = useState<string | null>(null)
  const [suburb, setSuburb] = useState(withSuburb ?? '')
  const [over, setOver] = useState(false)
  const list = (assets ?? []).filter(a => kinds.includes(a.kind ?? 'style'))

  const add = async (kind: Asset['kind'], given?: File[]) => {
    if (kind !== 'style' && !(await ensureRights())) return
    const files = given ?? await pickFiles(true)
    if (!files.length) return
    setBusy(kind)
    const ok = await uploadFiles('/api/brand/assets', files, { kind, suburb: kind === 'locality' ? suburb.trim() : '' })
    if (ok) toast.success(`Added ${ok} photo${ok > 1 ? 's' : ''}.${kind === 'style' ? '' : ' Posts waiting for these are being updated.'}`)
    await refresh(); setBusy(null)
  }
  const remove = async (a: Asset) => {
    setBusy(a.id)
    try { await api(`/api/brand/assets/${a.id}`, { method: 'DELETE' }); toast.success('Removed.') }
    catch (e) { toast.error(e instanceof ApiError ? e.message : 'Could not remove it.') }
    await refresh(); setBusy(null)
  }

  return (
    <section className={card}>
      <Head title={title} note={note} />
      <div className="p-5"
        onDragOver={e => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
        onDrop={e => { e.preventDefault(); setOver(false); void add(buttons[0][0], [...e.dataTransfer.files]) }}>
        <div className="flex flex-wrap items-center gap-2">
          {withSuburb !== undefined && (
            <Input value={suburb} onChange={e => setSuburb(e.target.value)} placeholder="Suburb (optional)" aria-label="Suburb for these photos" className="h-8 w-44" />
          )}
          {buttons.map(([kind, label]) => (
            <Button key={kind} size="sm" variant="outline" disabled={!!busy} onClick={() => add(kind)}>
              {busy === kind ? <Loader2 className="animate-spin" /> : <ImagePlus />}{label}
            </Button>
          ))}
          <span className="text-xs text-muted-foreground">or drop images here · JPG, PNG or WebP up to 12 MB</span>
        </div>
        {list.length > 0 ? (
          <ul className={cn('mt-4 grid grid-cols-3 gap-3 rounded-lg transition-colors sm:grid-cols-4', over && 'bg-brand-soft ring-2 ring-brand')}>
            {list.map(a => (
              <li key={a.id} className="group relative overflow-hidden rounded-lg border bg-subtle animate-in fade-in zoom-in-95 duration-300">
                <img src={`/api/brand/assets/${a.id}/file`} alt={a.filename} loading="lazy" className="aspect-square w-full object-cover transition-transform duration-500 group-hover:scale-105" />
                <span className="absolute inset-x-0 bottom-0 truncate bg-gradient-to-t from-black/60 to-transparent px-2 pb-1.5 pt-4 text-[11px] text-white">
                  {a.kind === 'team' ? 'Team' : a.kind === 'office' ? 'Office' : a.kind === 'locality' ? (a.suburb || 'Local') : (a.note || a.filename)}
                </span>
                <button onClick={() => remove(a)} disabled={!!busy} aria-label={`Remove ${a.filename}`}
                  className="absolute right-1.5 top-1.5 grid size-7 place-items-center rounded-md bg-background/90 text-foreground shadow transition-opacity sm:opacity-0 sm:group-hover:opacity-100 sm:focus-visible:opacity-100">
                  {busy === a.id ? <Loader2 className="size-3.5 animate-spin" /> : <Trash2 className="size-3.5" />}
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <div className={cn('mt-4 rounded-lg border border-dashed px-4 py-8 text-center text-sm text-muted-foreground transition-colors', over && 'border-brand bg-brand-soft')}>
            No photos yet.
          </div>
        )}
      </div>
    </section>
  )
}
