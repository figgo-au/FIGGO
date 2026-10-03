import { useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Check, ImagePlus, Loader2, Wand2 } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { api, ApiError } from '@/lib/api'
import { SESSION_KEY } from '@/lib/session'
import { pickFiles, uploadFiles } from '@/lib/uploads'
import { cn } from '@/lib/utils'

// Values must match business/onboarding.py's INDUSTRIES and STATE_TIMEZONES.
const INDUSTRIES: [string, string][] = [
  ['real_estate', 'Real estate'], ['cafe', 'Café'], ['restaurant', 'Restaurant'], ['trades', 'Trades'],
  ['beauty', 'Beauty'], ['fitness', 'Fitness'], ['retail', 'Retail'], ['professional', 'Professional services'], ['other', 'Something else'],
]
const STATES = ['NSW', 'VIC', 'QLD', 'WA', 'SA', 'TAS', 'ACT', 'NT']

// One click, a believable business filled in, so a demo or a trial doesn't start with typing
// eleven fields. Fictional: no real agency, phone or address.
const DEMO: Record<string, string> = {
  name: 'Harper & Finch Property', industry: 'real_estate', suburb: 'Balmain', state: 'NSW',
  areas: 'Balmain, Rozelle, Birchgrove, Leichhardt', phone: '(02) 9818 4420',
  website: 'harperfinchproperty.com.au', instagram: '@harperfinchproperty',
  voice: 'Warm but direct. Knows Balmain and the surrounding streets well enough to be specific, not generic. '
    + 'Short sentences, no exclamation marks, confident without hype.',
  avoid: 'Superlatives, fake urgency, more than one emoji, guaranteed anything',
}

const selectCls = 'h-10 w-full rounded-lg border border-input bg-transparent px-3 text-base outline-none focus-visible:border-ring sm:text-sm focus-visible:ring-3 focus-visible:ring-ring/50'

export function OnboardingPage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [start, setStart] = useState<'today' | 'manual'>('today')
  // After the form: an optional logo-and-photos step, before anything is written, so the
  // first two weeks can already use them. `next` is where Continue or Skip goes.
  const [next, setNext] = useState<string | null>(null)
  const formRef = useRef<HTMLFormElement>(null)

  function fillDemo() {
    const form = formRef.current
    if (!form) return
    for (const [field, value] of Object.entries(DEMO)) {
      const el = form.elements.namedItem(field) as HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement | null
      if (el) el.value = value
    }
    ;(form.elements.namedItem('name') as HTMLInputElement | null)?.focus()
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (busy) return
    const f = new FormData(e.currentTarget)
    const text = (k: string) => String(f.get(k) ?? '').trim()
    const list = (k: string) => text(k).split(',').map(s => s.trim()).filter(Boolean)
    setBusy(true); setError(null)
    try {
      await api('/api/onboarding', {
        method: 'POST',
        json: {
          name: text('name'), industry: text('industry'), suburb: text('suburb'), state: text('state'),
          areas_served: list('areas'), phone: text('phone') || null, website: text('website') || null,
          instagram_handle: text('instagram').replace(/^@/, '') || null,
          brand_voice: text('voice') || null, avoid: list('avoid'), start_posting: start,
        },
      })
      qc.setQueryData(SESSION_KEY, (old: object | undefined) => ({ ...old, signed_in: true, needs_onboarding: false }))
      void qc.invalidateQueries({ queryKey: SESSION_KEY })
      // The dashboard starts writing the first two weeks when it sees this flag.
      setNext(start === 'today' ? '/app?firstTwoWeeks=1' : '/app')
      window.scrollTo({ top: 0 })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach the server. Check your connection.')
      setBusy(false)
    }
  }

  if (next) {
    return (
      <div className="min-h-dvh bg-subtle">
        <header className="border-b bg-background">
          <div className="mx-auto flex h-16 max-w-3xl items-center px-4 sm:px-6"><Logo /></div>
        </header>
        <PhotosStep onDone={() => navigate(next, { replace: true })} />
      </div>
    )
  }

  return (
    <div className="min-h-dvh bg-subtle">
      <header className="border-b bg-background">
        <div className="mx-auto flex h-16 max-w-3xl items-center px-4 sm:px-6"><Logo /></div>
      </header>
      <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6 sm:py-14">
        <h1 className="text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">Tell us about your business</h1>
        <p className="mt-2 text-muted-foreground">This is what every post is written from. You can change it later.</p>
        <Button type="button" variant="outline" className="mt-5 h-9" onClick={fillDemo}>
          <Wand2 /> Fill with demo data
        </Button>

        <form ref={formRef} onSubmit={submit} className="mt-8 space-y-6">
          {error && <p role="alert" className="rounded-md bg-st-failed-soft px-3 py-2.5 text-sm text-st-failed">{error}</p>}

          <Section title="The basics">
            <Field label="Business name" htmlFor="name" className="sm:col-span-2">
              <Input id="name" name="name" required minLength={2} maxLength={120} autoComplete="organization" className="h-10" />
            </Field>
            <Field label="What kind of business?" htmlFor="industry">
              <select id="industry" name="industry" required defaultValue="" className={selectCls}>
                <option value="" disabled>Choose one</option>
                {INDUSTRIES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </Field>
            <Field label="Suburb" htmlFor="suburb">
              <Input id="suburb" name="suburb" required maxLength={80} className="h-10" />
            </Field>
            <Field label="State" htmlFor="state">
              <select id="state" name="state" required defaultValue="" className={selectCls}>
                <option value="" disabled>Choose one</option>
                {STATES.map(s => <option key={s}>{s}</option>)}
              </select>
            </Field>
            <Field label="Other areas you serve" htmlFor="areas" hint="Optional. Separate with commas.">
              <Input id="areas" name="areas" className="h-10" />
            </Field>
          </Section>

          <Section title="Contact and online">
            <Field label="Phone" htmlFor="phone" hint="Optional. Used in posts that ask people to call.">
              <Input id="phone" name="phone" type="tel" autoComplete="tel" maxLength={40} className="h-10" />
            </Field>
            <Field label="Website" htmlFor="website" hint="Optional">
              {/* Plain text, not type="url": owners type "mybusiness.com.au", which a url input rejects. */}
              <Input id="website" name="website" inputMode="url" autoComplete="url" placeholder="mybusiness.com.au" maxLength={200} className="h-10" />
            </Field>
            <Field label="Instagram handle" htmlFor="instagram" hint="Optional">
              <Input id="instagram" name="instagram" placeholder="@" maxLength={60} className="h-10" />
            </Field>
          </Section>

          <Section title="How you sound">
            <Field label="Describe your voice" htmlFor="voice" hint="Optional. For example: warm and local, no jargon, a bit of humour." className="sm:col-span-2">
              <Textarea id="voice" name="voice" maxLength={2000} rows={3} />
            </Field>
            <Field label="Anything to avoid?" htmlFor="avoid" hint="Optional. Separate with commas." className="sm:col-span-2">
              <Input id="avoid" name="avoid" className="h-10" />
            </Field>
          </Section>

          <fieldset className="rounded-xl border bg-card p-5 sm:p-6">
            <legend className="sr-only">When to start</legend>
            <h2 className="font-semibold tracking-tight">When should we start?</h2>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {([
                ['today', 'Start today', 'We write your first two weeks right away, ready for you to approve.'],
                ['manual', "I'll start it myself", 'Nothing is written until you ask for a campaign.'],
              ] as const).map(([v, title, body]) => (
                <label key={v} className={cn('flex cursor-pointer gap-3 rounded-lg border p-4 transition-colors',
                  start === v ? 'border-brand bg-brand-soft/60' : 'hover:bg-subtle')}>
                  <input type="radio" name="start" value={v} checked={start === v} onChange={() => setStart(v)} className="mt-1 accent-[var(--brand)]" />
                  <span>
                    <span className="block text-sm font-medium">{title}</span>
                    <span className="mt-1 block text-sm text-muted-foreground">{body}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="flex justify-end">
            <Button type="submit" disabled={busy} className="h-10 px-5">
              {busy && <Loader2 className="animate-spin" />} Continue
            </Button>
          </div>
        </form>
      </main>
    </div>
  )
}

const RIGHTS = 'I confirm that I own or have permission to upload and use these images for marketing, '
  + 'and that I have the necessary permission for identifiable people shown in them.'

/** Optional, and recommended: a logo and two or three real photos. Real photos replace the
 *  brand graphics on the posts that can use them; the AI asks for anything else it needs. */
function PhotosStep({ onDone }: { onDone: () => void }) {
  const [rights, setRights] = useState(false)
  const [kind, setKind] = useState<'team' | 'office' | 'locality'>('team')
  const [busy, setBusy] = useState<'logo' | 'photos' | null>(null)
  const [logo, setLogo] = useState(false)
  const [photos, setPhotos] = useState(0)
  const [error, setError] = useState<string | null>(null)

  async function upload(what: 'logo' | 'photos') {
    if (!rights) { setError('Please tick the permission box first.'); return }
    const files = await pickFiles(what === 'photos')
    if (!files.length) return
    setBusy(what); setError(null)
    try {
      await api('/api/brand/settings', { method: 'PUT', json: { rights_acknowledged: true } })
      const ok = await uploadFiles('/api/brand/assets', files, { kind: what === 'logo' ? 'logo' : kind })
      if (what === 'logo') setLogo(ok > 0)
      else setPhotos(n => n + ok)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach the server.')
    }
    setBusy(null)
  }

  return (
    <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6 sm:py-14 animate-in fade-in slide-in-from-bottom-2 duration-500">
      <h1 className="text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">Make your posts look like you</h1>
      <p className="mt-2 text-muted-foreground">
        Optional, and recommended: your logo and two or three real photos of your team, your office or the
        streets you work in. Posts use real photos instead of graphics, and the AI will ask for anything else
        it needs as it writes. You can add more any time on the Business page.
      </p>

      <div className="mt-10 space-y-6">
        {error && <p role="alert" className="rounded-md bg-st-failed-soft px-3 py-2.5 text-sm text-st-failed">{error}</p>}
        <label className="flex cursor-pointer gap-3 rounded-xl border bg-card p-5 text-sm">
          <input type="checkbox" checked={rights} onChange={e => setRights(e.target.checked)} className="mt-0.5 accent-[var(--brand)]" />
          <span>{RIGHTS}</span>
        </label>

        <Section title="Your logo">
          <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
            <Button type="button" variant="outline" className="h-10" disabled={!!busy} onClick={() => upload('logo')}>
              {busy === 'logo' ? <Loader2 className="animate-spin" /> : <ImagePlus />} {logo ? 'Replace logo' : 'Add your logo'}
            </Button>
            {logo && <span className="inline-flex items-center gap-1 text-sm text-st-published"><Check className="size-4" /> Logo added</span>}
            <p className="w-full text-xs text-muted-foreground">It sits small on every post, and your brand colours are suggested from it.</p>
          </div>
        </Section>

        <Section title="Two or three photos">
          <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
            <select value={kind} onChange={e => setKind(e.target.value as typeof kind)} aria-label="What the photos show" className={cn(selectCls, 'w-auto')}>
              <option value="team">Your team</option>
              <option value="office">Your office</option>
              <option value="locality">Your area</option>
            </select>
            <Button type="button" variant="outline" className="h-10" disabled={!!busy} onClick={() => upload('photos')}>
              {busy === 'photos' ? <Loader2 className="animate-spin" /> : <ImagePlus />} Add photos
            </Button>
            {photos > 0 && <span className="inline-flex items-center gap-1 text-sm text-st-published"><Check className="size-4" /> {photos} photo{photos > 1 ? 's' : ''} added</span>}
          </div>
        </Section>

        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" className="h-10" disabled={!!busy} onClick={onDone}>Skip for now</Button>
          <Button type="button" className="h-10 px-5" disabled={!!busy} onClick={onDone}>Continue</Button>
        </div>
      </div>
    </main>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border bg-card p-5 sm:p-6">
      <h2 className="font-semibold tracking-tight">{title}</h2>
      <div className="mt-5 grid gap-5 sm:grid-cols-2">{children}</div>
    </section>
  )
}

function Field({ label, htmlFor, hint, className, children }:
  { label: string; htmlFor: string; hint?: string; className?: string; children: React.ReactNode }) {
  return (
    <div className={cn('space-y-2', className)}>
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}
