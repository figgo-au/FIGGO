import { useEffect, useState, type FormEvent } from 'react'
import { Ban, Check, Clapperboard, Play, Sparkles } from 'lucide-react'
import { Notice, Panel } from '@/components/app/page'
import { FormField, textareaClass } from '@/components/FormField'
import { Pill } from '@/components/ui/pill'
import type { Business } from '@/lib/businessSetup'
import { getCredits, type Credits } from '@/lib/credits'
import { describedBy } from '@/lib/forms'
import {
  REEL_NAME, REEL_SECONDS, REEL_SHAPES, REEL_TEMPLATES, pictureCount, validateReel, type ListingChoices,
  type ReelSeconds, type ReelShape, type ReelTemplate,
} from '@/lib/listingChoices'
import { cn } from '@/lib/utils'
import { CheckRow, OptionCard, StepNav } from './parts'
import { MotionPreview, ReelPreviewDialog } from './ReelPreview'

// Step 3: the product reel. Make one or not; if so, how long and what shape (each second
// uses one of the month's reel credits), a style (pointing at a card plays it; tapping opens
// it large, with "Use this style"), anything the owner wants in it, and whether to end with
// their logo and name.

export function ReelStep({ business, choices, photo, onChange, onNext, onBack }: {
  business: Business; choices: ListingChoices; photo: string | null
  onChange: (c: ListingChoices) => void; onNext: () => void; onBack: () => void
}) {
  const [submitted, setSubmitted] = useState(false)
  const [open, setOpen] = useState<ReelTemplate | null>(null)
  const reel = choices.reel
  const errors = validateReel(choices)
  const shown = (field: keyof typeof errors) => (submitted ? errors[field] : undefined)
  const setReel = (change: Partial<ListingChoices['reel']>) => onChange({ ...choices, reel: { ...reel, ...change } })

  function submit(e: FormEvent) {
    e.preventDefault()
    setSubmitted(true)
    if (Object.keys(errors).length) {
      document.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
      return
    }
    onNext()
  }

  return (
    <>
    <form onSubmit={submit} noValidate className="space-y-6">
      <Panel title={`Make a ${REEL_NAME.toLowerCase()}?`} description="A short video of your product, with sound, for Reels on Instagram and Facebook.">
        <ul className="grid gap-3 sm:grid-cols-2">
          <li>
            <OptionCard type="radio" name="reel" checked={reel.on} onChange={() => setReel({ on: true })}>
              <span aria-hidden="true" className="grid size-9 place-items-center rounded-xl bg-leaf-soft text-leaf-ink"><Clapperboard className="size-5" /></span>
              <span className="mt-3 pr-6 font-display font-semibold">Yes, make a reel</span>
              <span className="mt-1 text-sm text-muted-foreground">Made from your photo, so it shows your real product.</span>
            </OptionCard>
          </li>
          <li>
            <OptionCard type="radio" name="reel" checked={!reel.on} onChange={() => setReel({ on: false })}>
              <span aria-hidden="true" className="grid size-9 place-items-center rounded-xl bg-muted text-muted-foreground"><Ban className="size-5" /></span>
              <span className="mt-3 pr-6 font-display font-semibold">No reel this time</span>
              <span className="mt-1 text-sm text-muted-foreground">You can make one later from the product’s page.</span>
            </OptionCard>
          </li>
        </ul>
      </Panel>

      {reel.on && (
        <>
          <LengthAndShape seconds={reel.seconds} shape={reel.shape} pictures={pictureCount(choices)}
            onSeconds={seconds => setReel({ seconds })} onShape={shape => setReel({ shape })} />

          <Panel title="Pick a style (optional)" description="Point at a style to see it move; tap it to see it large. Or let FIGGO choose.">
            <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <li>
                <button type="button" aria-pressed={reel.template === null} onClick={() => setReel({ template: null })}
                  className={cardClass(reel.template === null)}>
                  <span className="grid aspect-[9/16] w-full place-items-center rounded-xl bg-leaf-soft text-leaf-ink">
                    <Sparkles aria-hidden="true" className="size-8" />
                  </span>
                  <CardWords name="Let FIGGO choose" blurb="The movement that suits your product best." chosen={reel.template === null} />
                </button>
              </li>
              {REEL_TEMPLATES.map(t => (
                <li key={t.id}>
                  <ReelCard template={t} photo={photo} chosen={reel.template === t.id} onOpen={() => setOpen(t)} />
                </li>
              ))}
            </ul>
          </Panel>

          <Panel title="Anything else? (optional)">
            <div className="space-y-5">
              <FormField id="note-reel" label="Anything you’d like in the reel?" error={shown('note_reel')}
                hint="A mood, a setting, how it should feel. FIGGO always shows your product as it really is.">
                <textarea id="note-reel" value={reel.note} onChange={e => setReel({ note: e.target.value })}
                  placeholder="For example: calm and slow, ending on the label." className={cn(textareaClass, 'min-h-20')}
                  aria-invalid={!!shown('note_reel')} aria-describedby={describedBy('note-reel', shown('note_reel'), 'hint')} />
              </FormField>
              <CheckRow id="logo-reel" checked={reel.logo} onChange={logo => setReel({ logo })}
                label={`End with my logo and business name (${business.name})`}
                hint="Shown at the end, where it suits the video." />
            </div>
          </Panel>
        </>
      )}

      {shown('nothing') && <Notice>{shown('nothing')}</Notice>}

      <StepNav next="Next: Check" onBack={onBack} />
    </form>

    {/* Outside the form, so none of its buttons can send the form. */}
    {open && (
      <ReelPreviewDialog template={open} photo={photo} chosen={reel.template === open.id}
        onChoose={() => { setReel({ template: open.id }); setOpen(null) }}
        onClose={() => setOpen(null)} />
    )}
    </>
  )
}

// How long the reel is and its shape, with what it uses of the month's credits.
function LengthAndShape({ seconds, shape, pictures, onSeconds, onShape }: {
  seconds: ReelSeconds; shape: ReelShape; pictures: number
  onSeconds: (s: ReelSeconds) => void; onShape: (s: ReelShape) => void
}) {
  const [credits, setCredits] = useState<Credits | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    getCredits(controller.signal).then(setCredits).catch(() => { /* the words below are enough */ })
    return () => controller.abort()
  }, [])
  const left = credits?.reel_seconds.left
  const over = left !== undefined && seconds > left
  return (
    <Panel title="Length and shape" description="Each second of reel uses one of your monthly reel credits.">
      <div className="space-y-6">
        <fieldset>
          <legend className="text-sm font-medium">How long?</legend>
          <div className="mt-2 grid grid-cols-4 gap-2">
            {REEL_SECONDS.map(s => (
              <label key={s} className={cn('flex cursor-pointer flex-col items-center rounded-2xl border bg-card px-2 py-3 text-center transition-colors hover:border-primary/40 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring',
                seconds === s && 'border-primary bg-leaf-soft hover:border-primary')}>
                <input type="radio" name="reel-seconds" value={s} checked={seconds === s} onChange={() => onSeconds(s)} className="sr-only" />
                <span className="font-display text-xl font-semibold">{s}s</span>
                <span className="text-xs text-muted-foreground">{s === 6 ? 'Usual' : s < 6 ? 'Quick' : s === 10 ? 'Longest' : 'Longer'}</span>
              </label>
            ))}
          </div>
          {/* A bar of the month's reel seconds: used, this reel, and what's left after it. */}
          {credits && (
            <div className="mt-3">
              <div className="flex h-2.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
                <span className="bg-muted-foreground/40" style={{ width: `${(credits.reel_seconds.used / credits.reel_seconds.limit) * 100}%` }} />
                <span className={over ? 'bg-destructive' : 'bg-primary'}
                  style={{ width: `${(Math.min(seconds, credits.reel_seconds.left) / credits.reel_seconds.limit) * 100}%` }} />
              </div>
              <p className={cn('mt-1.5 text-sm', over ? 'text-destructive' : 'text-muted-foreground')}>
                {over
                  ? `You have ${left} reel seconds left this month: choose a shorter reel, or make it next month.`
                  : `Uses ${seconds} of your ${left} reel seconds left this month${pictures ? `, plus ${pictures} of your ${credits.pictures.left} pictures` : ''}.`}
              </p>
            </div>
          )}
        </fieldset>

        <fieldset>
          <legend className="text-sm font-medium">What shape?</legend>
          <div className="mt-2 grid grid-cols-3 gap-2">
            {REEL_SHAPES.map(s => {
              const [w, h] = s.id.split(':').map(Number)
              return (
                <label key={s.id} className={cn('flex cursor-pointer flex-col items-center gap-2 rounded-2xl border bg-card px-2 py-3 text-center transition-colors hover:border-primary/40 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring',
                  shape === s.id && 'border-primary bg-leaf-soft hover:border-primary')}>
                  <input type="radio" name="reel-shape" value={s.id} checked={shape === s.id} onChange={() => onShape(s.id)} className="sr-only" />
                  {/* The frame itself, to scale. */}
                  <span className="grid h-16 w-full place-items-center" aria-hidden="true">
                    <span className={cn('rounded-md border-2', shape === s.id ? 'border-primary bg-primary/10' : 'border-muted-foreground/40')}
                      style={{ aspectRatio: `${w} / ${h}`, height: h >= w ? '100%' : undefined, width: w > h ? '80%' : undefined }} />
                  </span>
                  <span className="text-sm font-semibold">{s.name} <span className="font-normal text-muted-foreground">{s.id}</span></span>
                  <span className="text-xs leading-snug text-muted-foreground">{s.use}</span>
                </label>
              )
            })}
          </div>
        </fieldset>
      </div>
    </Panel>
  )
}

// One style: plays while pointed at or focused; a tap opens the large preview.
function ReelCard({ template: t, photo, chosen, onOpen }: {
  template: ReelTemplate; photo: string | null; chosen: boolean; onOpen: () => void
}) {
  const [playing, setPlaying] = useState(false)
  return (
    <button type="button" aria-haspopup="dialog" onClick={onOpen}
      aria-label={`${t.name}${chosen ? ', chosen' : ''}: see it move`}
      onPointerEnter={e => { if (e.pointerType === 'mouse') setPlaying(true) }}
      onPointerLeave={() => setPlaying(false)} onFocus={() => setPlaying(true)} onBlur={() => setPlaying(false)}
      className={cardClass(chosen)}>
      <span className="relative block w-full">
        <MotionPreview template={t} photo={photo} playing={playing} />
        <span aria-hidden="true" className={cn('absolute bottom-2 left-2 grid size-8 place-items-center rounded-full bg-card/90 text-foreground shadow-sm transition-opacity',
          playing && 'opacity-0')}>
          <Play className="size-3.5 translate-x-px" />
        </span>
      </span>
      <CardWords name={t.name} blurb={t.blurb} chosen={chosen} />
    </button>
  )
}

function CardWords({ name, blurb, chosen }: { name: string; blurb: string; chosen: boolean }) {
  return (
    <>
      <span className="mt-2.5 flex w-full items-start justify-between gap-2">
        <span className="text-sm font-semibold">{name}</span>
        {chosen && <Pill tone="good" className="shrink-0"><Check aria-hidden="true" />Chosen</Pill>}
      </span>
      <span className="mt-0.5 text-[13px] leading-snug text-muted-foreground">{blurb}</span>
    </>
  )
}

const cardClass = (chosen: boolean) => cn(
  'flex h-full w-full flex-col items-start rounded-2xl border bg-card p-3 text-left transition-colors hover:border-primary/40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
  chosen && 'border-primary bg-leaf-soft hover:border-primary',
)
