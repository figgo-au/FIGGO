import { useState } from 'react'
import { Link } from 'react-router-dom'
import { LoaderCircle, Plus, Sparkles, X } from 'lucide-react'
import { textareaClass } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api } from '@/lib/api'
import {
  listingPayload, missingLabel, savedListing, type Draft, type EnhanceResult, type Missing,
} from '@/lib/listing'
import type { Product } from '@/lib/products'

// The product's listing copy (FIGG-11, scenarios 2 to 5). "Enhance with AI" gets a draft
// written from the owner's own details and photos; if details are missing, the owner is
// asked for them first (or can write it anyway). The draft is only ever saved after the
// owner has reviewed it, and they can edit every word.

type Mode =
  | { kind: 'view' }
  | { kind: 'writing' }
  | { kind: 'missing'; missing: Missing[] }
  | { kind: 'editing'; draft: Draft; missing: Missing[]; fromAi: boolean }

const EMPTY: Draft = { tagline: '', description: '', highlights: [] }

export function ProductListing({ product, onSaved }: { product: Product; onSaved: (p: Product) => void }) {
  const [mode, setMode] = useState<Mode>({ kind: 'view' })
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const saved = savedListing(product)

  async function write(goAhead: boolean) {
    setError(null)
    setMode({ kind: 'writing' })
    try {
      const result = await api<EnhanceResult>(`/api/products/${product.id}/enhance`, {
        method: 'POST', json: { go_ahead: goAhead },
      })
      setMode(result.draft
        ? { kind: 'editing', draft: result.draft, missing: result.missing, fromAi: true }
        : { kind: 'missing', missing: result.missing })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The AI couldn’t write this just now.')
      setMode({ kind: 'view' })
    }
  }

  async function save(draft: Draft) {
    setSaving(true)
    setError(null)
    try {
      onSaved(await api<Product>(`/api/products/${product.id}/listing`, { method: 'PUT', json: listingPayload(draft) }))
      setMode({ kind: 'view' })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The listing couldn’t be saved.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section aria-labelledby="listing" className="space-y-4 rounded-xl border bg-card p-5 shadow-sm">
      <h2 id="listing" className="font-medium">Listing</h2>
      {error && <p role="alert" className="rounded-md bg-error-soft px-3 py-2.5 text-sm text-destructive">{error}</p>}

      {mode.kind === 'view' && !saved && (
        <>
          <p className="text-sm text-muted-foreground">
            Let the AI write a polished listing from your details and photos. It only uses what
            you’ve told us, and you check it before anything is saved.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button className="h-10 px-4" onClick={() => void write(false)}><Sparkles aria-hidden />Enhance with AI</Button>
            <Button variant="outline" className="h-10 px-4"
              onClick={() => setMode({ kind: 'editing', draft: EMPTY, missing: [], fromAi: false })}>
              Write it myself
            </Button>
          </div>
        </>
      )}

      {mode.kind === 'view' && saved && (
        <>
          <ListingText listing={saved} />
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" className="h-10 px-4"
              onClick={() => setMode({ kind: 'editing', draft: saved, missing: [], fromAi: false })}>
              Edit listing
            </Button>
            <Button variant="outline" className="h-10 px-4" onClick={() => void write(false)}>
              <Sparkles aria-hidden />Write it again with AI
            </Button>
          </div>
        </>
      )}

      {mode.kind === 'writing' && (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <LoaderCircle aria-hidden className="size-4 animate-spin" />
          Writing your listing. This can take up to a minute.
        </p>
      )}

      {mode.kind === 'missing' && (
        <div className="space-y-3">
          <p className="text-sm">To write a good listing, a few more details would help:</p>
          <ul className="space-y-2">
            {mode.missing.map((m, i) => (
              <li key={i} className="rounded-md bg-muted px-3 py-2 text-sm">
                {m.question} <span className="text-muted-foreground">({missingLabel(m.field)})</span>
              </li>
            ))}
          </ul>
          <p className="text-sm text-muted-foreground">Everything you’ve entered is kept.</p>
          <div className="flex flex-wrap gap-2">
            <Link to={`/products/${product.id}/edit`} className="inline-flex h-10 items-center rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground hover:bg-primary/80">
              Add these details
            </Link>
            <Button variant="outline" className="h-10 px-4" onClick={() => void write(true)}>Write it anyway</Button>
            <Button variant="ghost" className="h-10 px-3" onClick={() => setMode({ kind: 'view' })}>Cancel</Button>
          </div>
        </div>
      )}

      {mode.kind === 'editing' && (
        <ListingEditor key={mode.fromAi ? 'ai' : 'own'} initial={mode.draft} missing={mode.missing} fromAi={mode.fromAi}
          saving={saving} onSave={d => void save(d)} onCancel={() => setMode({ kind: 'view' })} />
      )}
    </section>
  )
}

function ListingText({ listing }: { listing: Draft }) {
  return (
    <div className="space-y-2">
      {listing.tagline && <p className="text-lg font-medium">{listing.tagline}</p>}
      {listing.description && <p className="whitespace-pre-line">{listing.description}</p>}
      {listing.highlights.length > 0 && (
        <ul className="list-disc space-y-1 pl-5">{listing.highlights.map((h, i) => <li key={i}>{h}</li>)}</ul>
      )}
    </div>
  )
}

function ListingEditor({ initial, missing, fromAi, saving, onSave, onCancel }: {
  initial: Draft; missing: Missing[]; fromAi: boolean; saving: boolean
  onSave: (d: Draft) => void; onCancel: () => void
}) {
  const [draft, setDraft] = useState<Draft>({ ...initial, highlights: initial.highlights.length ? [...initial.highlights] : [''] })
  const setHighlight = (i: number, value: string) =>
    setDraft(d => ({ ...d, highlights: d.highlights.map((h, n) => (n === i ? value : h)) }))

  return (
    <div className="space-y-4">
      {fromAi && (
        <p className="rounded-md bg-muted px-3 py-2 text-sm">
          Check it before saving: the AI only used what you told us, but you know your product best.
          Change anything you like.
        </p>
      )}
      <div className="space-y-2">
        <label htmlFor="tagline" className="text-sm font-medium">Tagline</label>
        <Input id="tagline" value={draft.tagline} maxLength={120} className="h-10"
          onChange={e => setDraft(d => ({ ...d, tagline: e.target.value }))} />
      </div>
      <div className="space-y-2">
        <label htmlFor="listing-description" className="text-sm font-medium">Description</label>
        <textarea id="listing-description" value={draft.description} maxLength={3000} className={textareaClass + ' min-h-32'}
          onChange={e => setDraft(d => ({ ...d, description: e.target.value }))} />
      </div>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">Highlights</legend>
        {draft.highlights.map((h, i) => (
          <div key={i} className="flex gap-2">
            <Input aria-label={`Highlight ${i + 1}`} value={h} maxLength={200} className="h-10" onChange={e => setHighlight(i, e.target.value)} />
            <button type="button" aria-label={`Remove highlight ${i + 1}`}
              onClick={() => setDraft(d => ({ ...d, highlights: d.highlights.filter((_, n) => n !== i) }))}
              className="grid size-10 shrink-0 place-items-center rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground">
              <X aria-hidden className="size-4" />
            </button>
          </div>
        ))}
        {draft.highlights.length < 8 && (
          <button type="button" onClick={() => setDraft(d => ({ ...d, highlights: [...d.highlights, ''] }))}
            className="inline-flex items-center gap-1.5 rounded-md text-sm font-medium text-brand hover:underline">
            <Plus aria-hidden className="size-4" />Add a highlight
          </button>
        )}
      </fieldset>
      {missing.length > 0 && (
        <p className="text-sm text-muted-foreground">
          It would be even better with: {missing.map(m => m.question).join(' ')}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button className="h-10 px-5" disabled={saving || !(draft.tagline.trim() || draft.description.trim())}
          onClick={() => onSave(draft)}>
          {saving ? 'Saving…' : 'Save listing'}
        </Button>
        <Button variant="ghost" className="h-10 px-3" onClick={onCancel}>Cancel</Button>
      </div>
    </div>
  )
}
