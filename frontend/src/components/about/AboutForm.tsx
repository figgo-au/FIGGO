import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ImagePlus, LoaderCircle, Plus, Trash2, X } from 'lucide-react'
import { Notice } from '@/components/app/page'
import { FormField, textareaClass } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ApiError } from '@/lib/api'
import {
  EMPTY_PROFILE, LIMITS, LOGO_TYPES, MAX_COLOURS, TONES, getProfile, logoProblem, logoUrl,
  removeLogo, saveProfile, uploadLogo, validateProfile, type Profile, type ProfileValues,
} from '@/lib/businessProfile'
import { describedBy } from '@/lib/forms'
import { cn } from '@/lib/utils'

// The About section's form: the logo, what the business does, where it is and how to reach
// it, who it sells to, how it sounds and its colours. Used straight after set-up (SetupPage,
// step 2) and in Settings (AboutPage). Every field may be left empty.

type Load = { kind: 'loading' } | { kind: 'failed'; message: string } | { kind: 'ready' }

const failed = (e: unknown) => e instanceof ApiError ? e.message
  : 'Couldn’t reach FIGGO. Check your internet connection and try again.'

export function AboutForm({ submitLabel, onSaved, secondary, compact = false }: {
  submitLabel: string; onSaved: () => void; secondary?: ReactNode; compact?: boolean
}) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [values, setValues] = useState<ProfileValues>(EMPTY_PROFILE)
  const [hasLogo, setHasLogo] = useState(false)
  const [logoVersion, setLogoVersion] = useState(() => Date.now())
  const [logoBusy, setLogoBusy] = useState(false)
  const [logoError, setLogoError] = useState<string | null>(null)
  const [submitted, setSubmitted] = useState(false)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    getProfile(controller.signal)
      .then((p: Profile) => {
        const { has_logo, ...rest } = p
        setValues(rest)
        setHasLogo(has_logo)
        setLoad({ kind: 'ready' })
      })
      .catch((e: unknown) => { if (!controller.signal.aborted) setLoad({ kind: 'failed', message: failed(e) }) })
    return () => controller.abort()
  }, [attempt])

  const errors = validateProfile(values)
  const shown = (field: keyof ProfileValues) => (submitted ? errors[field] : undefined)
  const set = <K extends keyof ProfileValues>(field: K, value: ProfileValues[K]) => setValues(v => ({ ...v, [field]: value }))

  async function chooseLogo(file: File | undefined) {
    if (!file) return
    const problem = logoProblem(file)
    setLogoError(problem)
    if (problem) return
    setLogoBusy(true)
    try {
      await uploadLogo(file)
      setHasLogo(true)
      setLogoVersion(Date.now())
    } catch (e) {
      setLogoError(failed(e))
    } finally {
      setLogoBusy(false)
      if (fileInput.current) fileInput.current.value = ''
    }
  }

  async function dropLogo() {
    setLogoBusy(true)
    setLogoError(null)
    try {
      await removeLogo()
      setHasLogo(false)
    } catch (e) {
      setLogoError(failed(e))
    } finally {
      setLogoBusy(false)
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (saving) return
    setSubmitted(true)
    setFormError(null)
    if (Object.keys(errors).length) return
    setSaving(true)
    try {
      await saveProfile(values)
      onSaved()
    } catch (err) {
      setFormError(failed(err))
    } finally {
      setSaving(false)
    }
  }

  if (load.kind === 'loading') {
    return <p role="status" className="flex items-center gap-2 text-muted-foreground"><LoaderCircle className="size-4 animate-spin" aria-hidden="true" />Loading your details…</p>
  }
  if (load.kind === 'failed') {
    return <Notice onRetry={() => { setLoad({ kind: 'loading' }); setAttempt(a => a + 1) }}>{load.message}</Notice>
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-6">
      {formError && <Notice>{formError}</Notice>}

      <div className="space-y-2">
        <Label htmlFor="logo">Logo</Label>
        <div className="flex flex-wrap items-center gap-4">
          <div className="grid size-20 shrink-0 place-items-center overflow-hidden rounded-lg border bg-muted">
            {hasLogo
              ? <img src={logoUrl(logoVersion)} alt="Your logo" className="size-full object-contain p-1.5" />
              : <ImagePlus className="size-6 text-muted-foreground" aria-hidden="true" />}
          </div>
          <div className="flex flex-wrap gap-2">
            <input ref={fileInput} id="logo" type="file" accept={LOGO_TYPES.join(',')} className="sr-only"
              onChange={e => void chooseLogo(e.target.files?.[0])} disabled={logoBusy} aria-describedby="logo-hint" />
            <Button type="button" variant="outline" size="sm" disabled={logoBusy} onClick={() => fileInput.current?.click()}>
              {logoBusy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <ImagePlus aria-hidden="true" />}
              {hasLogo ? 'Change logo' : 'Add your logo'}
            </Button>
            {hasLogo && (
              <Button type="button" variant="ghost" size="sm" disabled={logoBusy} onClick={() => void dropLogo()}>
                <Trash2 aria-hidden="true" />Remove
              </Button>
            )}
          </div>
        </div>
        {logoError
          ? <p className="text-sm text-destructive" role="alert">{logoError}</p>
          : <p id="logo-hint" className="text-sm text-muted-foreground">A PNG with a see-through background looks best. FIGGO adds it to your pictures where it suits.</p>}
      </div>

      <FormField id="about" label="What does your business do?" error={shown('about')}
        hint="A sentence or two, in your own words. FIGGO uses it when it writes for you.">
        <textarea id="about" value={values.about} maxLength={LIMITS.about + 50} rows={compact ? 3 : 4}
          onChange={e => set('about', e.target.value)} className={textareaClass}
          placeholder="For example: A family café in Newtown. Coffee roasted next door, cakes baked every morning."
          aria-invalid={!!shown('about')} aria-describedby={describedBy('about', shown('about'), 'hint')} />
      </FormField>

      <div className="grid gap-5 sm:grid-cols-2">
        <FormField id="address" label="Address or area you serve" error={shown('address')}>
          <Input id="address" autoComplete="street-address" value={values.address} maxLength={LIMITS.address + 20}
            onChange={e => set('address', e.target.value)} placeholder="12 King St, Newtown NSW"
            aria-invalid={!!shown('address')} aria-describedby={describedBy('address', shown('address'))} />
        </FormField>
        <FormField id="phone" label="Phone" error={shown('phone')}>
          <Input id="phone" type="tel" autoComplete="tel" value={values.phone} maxLength={LIMITS.phone + 10}
            onChange={e => set('phone', e.target.value)} placeholder="02 9000 0000"
            aria-invalid={!!shown('phone')} aria-describedby={describedBy('phone', shown('phone'))} />
        </FormField>
      </div>

      <FormField id="website" label="Website or booking link" error={shown('website')}>
        <Input id="website" type="url" inputMode="url" autoComplete="url" value={values.website} maxLength={LIMITS.website + 20}
          onChange={e => set('website', e.target.value)} placeholder="yourbusiness.com.au"
          aria-invalid={!!shown('website')} aria-describedby={describedBy('website', shown('website'))} />
      </FormField>

      <FormField id="audience" label="Who are your customers?" error={shown('audience')}
        hint="Who you'd most like to reach: local families, young professionals, first-home buyers…">
        <Input id="audience" value={values.audience} maxLength={LIMITS.audience + 20}
          onChange={e => set('audience', e.target.value)}
          aria-invalid={!!shown('audience')} aria-describedby={describedBy('audience', shown('audience'), 'hint')} />
      </FormField>

      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">How should your posts sound?</legend>
        <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="How your posts sound">
          {TONES.map(t => (
            <button key={t.value} type="button" role="radio" aria-checked={values.tone === t.value}
              onClick={() => set('tone', values.tone === t.value ? '' : t.value)}
              className={cn('min-h-10 rounded-md border px-3 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
                values.tone === t.value ? 'border-primary bg-leaf-soft font-medium text-foreground' : 'bg-card text-muted-foreground hover:bg-muted hover:text-foreground')}>
              {t.label}
            </button>
          ))}
        </div>
      </fieldset>

      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">Brand colours <span className="font-normal text-muted-foreground">(up to {MAX_COLOURS})</span></legend>
        <div className="flex flex-wrap items-center gap-2">
          {values.colours.map((colour, i) => (
            <span key={i} className="inline-flex items-center gap-1 rounded-md border bg-card p-1 pr-1.5">
              <input type="color" value={colour} aria-label={`Brand colour ${i + 1}`}
                onChange={e => set('colours', values.colours.map((c, n) => n === i ? e.target.value : c))}
                className="size-8 cursor-pointer rounded border-0 bg-transparent p-0" />
              <span className="font-mono text-xs text-muted-foreground uppercase">{colour}</span>
              <button type="button" aria-label={`Remove colour ${i + 1}`} onClick={() => set('colours', values.colours.filter((_, n) => n !== i))}
                className="grid size-7 place-items-center rounded text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring">
                <X className="size-3.5" aria-hidden="true" />
              </button>
            </span>
          ))}
          {values.colours.length < MAX_COLOURS && (
            <Button type="button" variant="outline" size="sm" onClick={() => set('colours', [...values.colours, '#0e4d3c'])}>
              <Plus aria-hidden="true" />Add a colour
            </Button>
          )}
        </div>
        {shown('colours') && <p className="text-sm text-destructive">{shown('colours')}</p>}
      </fieldset>

      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <Button type="submit" size="lg" disabled={saving || logoBusy}>{saving ? 'Saving…' : submitLabel}</Button>
        {secondary}
      </div>
    </form>
  )
}
