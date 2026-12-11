import { useState } from 'react'
import { Check, Pause, Play, Plus, Search } from 'lucide-react'
import { Notice } from '@/components/app/page'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Pill } from '@/components/ui/pill'
import { SKETCHES, type Sketch } from '@/lib/listingChoices'
import { categoriesFor, filterTemplates, templatesFor, useTemplates, type Template, type Use } from '@/lib/templates'
import { cn } from '@/lib/utils'
import { TemplateSketch } from './TemplateSketch'

// The templates as a gallery to browse, like a stock-photo site: search, a category, and a
// card per look with its example (an Unsplash photo or a Pixabay video, credited) and the places it can
// be used. Choosing one adds a picture (or the reel) in that look to the plan.

export type Where = { id: string; label: string }

export function TemplateGallery({ use, where, inPlan, onUse, disabled }: {
  use: Use
  where: Where[]                    // the buttons on each card: "Instagram", "Facebook"…
  inPlan: Set<string>               // template ids already in the plan
  onUse: (templateId: string, where: string) => void
  disabled: boolean
}) {
  const { catalogue, status, retry } = useTemplates()
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState<string | null>(null)
  const all = templatesFor(use, catalogue)
  const shown = filterTemplates(all, { query, category }, catalogue)
  const categories = categoriesFor(use, catalogue)
  const chip = (on: boolean) => cn(
    'min-h-9 shrink-0 rounded-md border px-3 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring pointer-coarse:min-h-11',
    on ? 'border-primary bg-leaf-soft font-medium text-foreground' : 'bg-card text-muted-foreground hover:text-foreground')

  return (
    <div className="space-y-4">
      <div className="space-y-3">
        <div className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
          <Input type="search" value={query} onChange={e => setQuery(e.target.value)} className="pl-9"
            placeholder={use === 'reel' ? 'Search reel looks: splash, petals, orbit…' : 'Search looks: Christmas, marble, beach…'}
            aria-label="Search the templates" />
        </div>
        {categories.length > 0 && (
          <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1" role="group" aria-label="Show templates for">
            <button type="button" className={chip(category === null)} aria-pressed={category === null} onClick={() => setCategory(null)}>All</button>
            {categories.map(([id, name]) => (
              <button key={id} type="button" className={chip(category === id)} aria-pressed={category === id}
                onClick={() => setCategory(category === id ? null : id)}>{name}</button>
            ))}
          </div>
        )}
      </div>

      {status === 'failed' && (
        <Notice tone="attention" onRetry={retry}>Couldn’t load all the templates, so only the basic ones are shown.</Notice>
      )}

      {shown.length === 0 ? (
        <p className="rounded-lg border border-dashed px-4 py-8 text-center text-sm text-muted-foreground">
          No templates match “{query.trim()}”. Try another word, or choose All.
        </p>
      ) : (
        <ul className="columns-2 gap-3 sm:columns-3 xl:columns-4" aria-label="Templates">
          {shown.map(t => (
            <li key={t.id} className="mb-3 break-inside-avoid">
              <TemplateCard template={t} where={where} chosen={inPlan.has(t.id)} onUse={onUse} disabled={disabled} />
            </li>
          ))}
        </ul>
      )}

      {shown.some(t => t.example) && (
        <p className="text-xs text-muted-foreground">
          Examples are free stock {use === 'reel' ? 'videos' : 'photos'} from{' '}
          <a href={SITES[use === 'reel' ? 'Pixabay' : 'Unsplash']} target="_blank" rel="noreferrer" className="text-primary underline-offset-4 hover:underline">
            {use === 'reel' ? 'Pixabay' : 'Unsplash'}</a>, to show each look. FIGGO makes yours from your own photos.
        </p>
      )}
    </div>
  )
}

// Where the examples come from: Unsplash for photos (shown from Unsplash's own address, with
// links back, as it asks), Pixabay for reel videos. See backend/agent/template_examples.py.
const SITES = {
  Unsplash: 'https://unsplash.com/?utm_source=figgo&utm_medium=referral',
  Pixabay: 'https://pixabay.com',
} as const

function TemplateCard({ template: t, where, chosen, onUse, disabled }: {
  template: Template; where: Where[]; chosen: boolean; onUse: (id: string, where: string) => void; disabled: boolean
}) {
  const [playing, setPlaying] = useState(false)
  const ex = t.example
  const ratio = ex?.width && ex.height ? `${ex.width} / ${ex.height}` : t.use === 'profile' ? '1 / 1' : t.use === 'reel' ? '9 / 16' : '4 / 5'
  const sketch: Sketch = SKETCHES.find(s => s === t.sketch) ?? 'setting'
  return (
    <article className={cn('overflow-hidden rounded-lg border bg-card', chosen && 'border-primary')}>
      <div className="relative bg-muted" style={{ aspectRatio: ratio }}>
        {ex?.type === 'video' ? (
          playing
            ? <video src={ex.src} poster={ex.poster ?? undefined} autoPlay muted loop playsInline className="size-full object-cover" aria-label={`Example of ${t.name}`} />
            : <img src={ex.poster ?? undefined} alt={`Example of ${t.name}`} loading="lazy" className="size-full object-cover" />
        ) : ex ? (
          <img src={ex.thumb ?? ex.src} alt={ex.alt || `Example of ${t.name}`} loading="lazy" className="size-full object-cover" />
        ) : (
          <TemplateSketch sketch={sketch} />
        )}
        <span className="absolute top-2 left-2 rounded-md bg-card/90 px-1.5 py-0.5 text-[11px] font-medium text-foreground">Example</span>
        {ex?.type === 'video' && (
          <Button type="button" variant="outline" size="icon-sm" className="absolute right-2 bottom-2 bg-card/90"
            aria-label={playing ? `Pause the ${t.name} example` : `Play the ${t.name} example`} aria-pressed={playing}
            onClick={() => setPlaying(p => !p)}>
            {playing ? <Pause aria-hidden="true" /> : <Play aria-hidden="true" />}
          </Button>
        )}
      </div>
      <div className="space-y-2 p-3">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            {t.name}{chosen && <Check className="size-4 text-leaf-ink" aria-label="In your plan" />}
          </h3>
          <p className="mt-0.5 text-[13px] leading-snug text-muted-foreground">{t.blurb}</p>
          {t.needs_offer && <Pill tone="attention" className="mt-1.5">Needs a real offer</Pill>}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {where.map(w => (
            <Button key={w.id} type="button" variant="outline" size="sm" disabled={disabled}
              aria-label={`Use ${t.name} for ${w.label}`} onClick={() => onUse(t.id, w.id)}>
              <Plus aria-hidden="true" />{w.label}
            </Button>
          ))}
        </div>
        {ex && (
          <p className="text-[11px] leading-snug text-muted-foreground">
            {ex.type === 'video' ? 'Video' : 'Photo'} by{' '}
            <a href={ex.credit_url ?? ex.source_url} target="_blank" rel="noreferrer" className="underline-offset-2 hover:underline">{ex.credit}</a>
            {' '}on <a href={ex.source_url} target="_blank" rel="noreferrer" className="underline-offset-2 hover:underline">{ex.site}</a>
          </p>
        )}
      </div>
    </article>
  )
}
