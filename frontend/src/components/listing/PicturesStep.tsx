import { useState, type FormEvent } from 'react'
import { Sparkles } from 'lucide-react'
import { Panel } from '@/components/app/page'
import { FormField, textareaClass } from '@/components/FormField'
import { Input } from '@/components/ui/input'
import { Pill } from '@/components/ui/pill'
import type { Business } from '@/lib/businessSetup'
import { describedBy } from '@/lib/forms'
import {
  COMING_SOON, LIMITS, PLACES, needsOffer, pictureCount, picturesFor, sharesInstagram, toggleTemplate,
  validatePictures, type ListingChoices, type Place, type PictureChoice, type PlatformId,
} from '@/lib/listingChoices'
import { cn } from '@/lib/utils'
import { CheckRow, OptionCard, PlaceIcon, StepNav } from './parts'
import { TemplateSketch } from './TemplateSketch'

// Step 2: the pictures. Where they'll be used (the profile image is chosen to start with),
// then for each place: a template or two (or FIGGO picks), anything the owner wants in them,
// and whether to add their logo and name. Facebook can simply reuse Instagram's.

export function PicturesStep({ business, choices, onChange, onNext, onBack }: {
  business: Business; choices: ListingChoices; onChange: (c: ListingChoices) => void
  onNext: () => void; onBack: () => void
}) {
  const [submitted, setSubmitted] = useState(false)
  const errors = validatePictures(choices)
  const shown = (field: keyof typeof errors) => (submitted ? errors[field] : undefined)

  const setPicture = (id: PlatformId, change: Partial<PictureChoice>) =>
    onChange({ ...choices, pictures: { ...choices.pictures, [id]: { ...choices.pictures[id], ...change } } })

  function submit(e: FormEvent) {
    e.preventDefault()
    setSubmitted(true)
    if (Object.keys(errors).length) {
      document.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
      return
    }
    onNext()
  }

  const chosen = PLACES.filter(p => choices.pictures[p.id].on)
  const count = pictureCount(choices)

  return (
    <form onSubmit={submit} noValidate className="space-y-6">
      <Panel title="Where will you use them?" description="Choose one or more. Each place gets pictures in its own shape.">
        <ul className="grid gap-3 sm:grid-cols-3">
          {PLACES.map(p => (
            <li key={p.id}>
              <OptionCard type="checkbox" checked={choices.pictures[p.id].on} onChange={on => setPicture(p.id, { on })}>
                <PlaceIcon id={p.id} />
                <span className="mt-3 pr-6 font-display font-semibold">{p.name}</span>
                <span className="mt-1 text-sm leading-snug text-muted-foreground">{p.blurb}</span>
                <span className="mt-auto pt-2 text-xs text-muted-foreground">{p.shape}</span>
              </OptionCard>
            </li>
          ))}
        </ul>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span className="text-sm text-muted-foreground">Coming soon:</span>
          {COMING_SOON.map(name => <Pill key={name} tone="attention">{name}</Pill>)}
        </div>
      </Panel>

      {chosen.map(p => (
        <PlacePanel key={p.id} place={p} business={business} choices={choices}
          onPicture={change => setPicture(p.id, change)} noteError={shown(`note_${p.id}`)} />
      ))}

      {needsOffer(choices) && (
        <Panel title="Your offer" description="A sale post shows your offer exactly as you write it here.">
          <div className="space-y-4">
            <FormField id="offer" label="The offer" error={shown('offer')} hint="For example: 20% off until Sunday. Only an offer you’re really running.">
              <Input id="offer" value={choices.offer.text} maxLength={LIMITS.offer + 20} autoComplete="off"
                onChange={e => onChange({ ...choices, offer: { ...choices.offer, text: e.target.value } })}
                aria-invalid={!!shown('offer')} aria-describedby={describedBy('offer', shown('offer'), 'hint')} />
            </FormField>
            <div>
              <CheckRow id="offer-confirmed" checked={choices.offer.confirmed}
                onChange={confirmed => onChange({ ...choices, offer: { ...choices.offer, confirmed } })}
                label="This is a real offer"
                hint="And any “was” price is one it really sold for. Australian Consumer Law protects shoppers from made-up deals." />
              {shown('confirmed') && <p className="mt-2 text-sm text-destructive">{shown('confirmed')}</p>}
            </div>
          </div>
        </Panel>
      )}

      <p role="status" className="rounded-3xl bg-leaf-soft px-5 py-4 text-sm leading-relaxed">
        {count
          ? <><span className="font-semibold">{count} {count === 1 ? 'picture' : 'pictures'}</span> so far. Next, you can add a reel.</>
          : 'No pictures chosen. That’s fine if you only want a reel: choose it next.'}
      </p>

      <StepNav next="Next: Reel" onBack={onBack} />
    </form>
  )
}

function PlacePanel({ place: p, business, choices, onPicture, noteError }: {
  place: Place; business: Business; choices: ListingChoices
  onPicture: (change: Partial<PictureChoice>) => void; noteError?: string
}) {
  const picture = choices.pictures[p.id]
  const shared = p.id === 'facebook' && sharesInstagram(choices)
  const made = picturesFor(choices, p.id)
  const noteId = `note-${p.id}`

  return (
    <Panel id={`place-${p.id}`}
      title={<span className="flex items-center gap-2.5"><PlaceIcon id={p.id} className="size-7" />{p.name}</span>}
      description={shared ? 'Same pictures as Instagram.' : `${p.shape} · ${made} ${made === 1 ? 'picture' : 'pictures'}`}>
      <div className="space-y-5">
        {p.id === 'facebook' && choices.pictures.instagram.on && (
          <CheckRow id="facebook-same" checked={picture.sameAsInstagram} onChange={sameAsInstagram => onPicture({ sameAsInstagram })}
            label="Use the same pictures as Instagram" hint="Nothing extra is made, so there’s no extra cost." />
        )}

        {!shared && (
          <>
            <TemplatePicker place={p} chosen={picture.templates} onChange={templates => onPicture({ templates })} />

            <FormField id={noteId} label="Anything you’d like in them? (optional)" error={noteError}
              hint="Colours, a setting, a mood. FIGGO always shows what you sell as it really is.">
              <textarea id={noteId} value={picture.note} onChange={e => onPicture({ note: e.target.value })}
                placeholder={p.notePlaceholder} className={cn(textareaClass, 'min-h-20')}
                aria-invalid={!!noteError} aria-describedby={describedBy(noteId, noteError, 'hint')} />
            </FormField>

            <CheckRow id={`logo-${p.id}`} checked={picture.logo} onChange={logo => onPicture({ logo })}
              label={`Add my logo and business name (${business.name})`}
              hint="Only where it suits the design, so it may not be on every picture." />
          </>
        )}
      </div>
    </Panel>
  )
}

// The templates for one place, as cards. "Let FIGGO choose" is chosen when none is.
function TemplatePicker({ place: p, chosen, onChange }: {
  place: Place; chosen: string[]; onChange: (templates: string[]) => void
}) {
  const one = p.maxTemplates === 1
  const full = !one && chosen.length >= p.maxTemplates
  const type = one ? 'radio' : 'checkbox'
  const name = `templates-${p.id}`
  const media = cn('overflow-hidden rounded-xl bg-muted', p.ratio === 'square' ? 'aspect-square' : 'aspect-[4/5]')

  return (
    <fieldset>
      <legend className="text-sm font-medium">Template (optional)</legend>
      <p className="mt-1 text-sm text-muted-foreground">
        {one ? 'Pick one, or let FIGGO choose.' : `Pick up to ${p.maxTemplates}: each one makes a picture. Or let FIGGO choose.`}
        {p.templates.some(t => !t.example) && ' The drawings show each layout; real examples are coming.'}
      </p>
      <ul className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3">
        <li>
          <OptionCard type={type} name={name} checked={chosen.length === 0} onChange={() => onChange([])}>
            <span className={cn(media, 'grid place-items-center bg-leaf-soft text-leaf-ink')}>
              <Sparkles aria-hidden="true" className="size-8" />
            </span>
            <span className="mt-2.5 pr-1 text-sm font-semibold">Let FIGGO choose</span>
            <span className="mt-0.5 text-[13px] leading-snug text-muted-foreground">The style that suits it best.</span>
          </OptionCard>
        </li>
        {p.templates.map(t => {
          const on = chosen.includes(t.id)
          return (
            <li key={t.id}>
              <OptionCard type={type} name={name} checked={on} disabled={full && !on}
                onChange={() => onChange(toggleTemplate(chosen, t.id, p.maxTemplates))}>
                <span className={media}>
                  {t.example
                    ? <img src={t.example.thumb ?? t.example.src} alt="" loading="lazy" className="size-full object-cover" />
                    : <TemplateSketch sketch={t.sketch} />}
                </span>
                <span className="mt-2.5 pr-1 text-sm font-semibold">{t.name}</span>
                <span className="mt-0.5 text-[13px] leading-snug text-muted-foreground">{t.blurb}</span>
                {t.needsOffer && <Pill tone="attention" className="mt-2 self-start">Needs a real offer</Pill>}
              </OptionCard>
            </li>
          )
        })}
      </ul>
      {full && <p className="mt-3 text-sm text-muted-foreground">That’s {p.maxTemplates}. Untick one to pick another.</p>}
    </fieldset>
  )
}
