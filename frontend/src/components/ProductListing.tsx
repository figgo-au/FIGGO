import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, LoaderCircle, Plus, Sparkles, X } from 'lucide-react'
import { textareaClass } from '@/components/FormField'
import { Notice, Panel } from '@/components/app/page'
import { buttonVariants } from '@/components/ui/button-variants'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api } from '@/lib/api'
import {
  listingPayload, missingLabel, savedListing, type Draft, type EnhanceResult, type Missing,
} from '@/lib/listing'
import type { Product } from '@/lib/products'

// The listing's write-up (FIGG-11, scenarios 2 to 5; called its "listing" until 8 Dec 2026,
// and still `listing` / ai_* in the code and API). "Enhance with AI" gets a draft written
// from the owner's own details and photos; if details are missing, the owner is asked for
// them first (or can write it anyway). The draft is only ever saved after the owner has
// reviewed it, and they can edit every word.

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
      setError(err instanceof Error ? err.message : 'The write-up couldn’t be saved.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Panel id="write-up" title="Write-up">
      <div className="space-y-4">
      {error && <Notice>{error}</Notice>}

      {mode.kind === 'view' && !saved && (
        <>
          <p className="text-sm text-muted-foreground">
            Let the AI write a polished write-up from your details and photos. It only uses what
            you’ve told us, and you check it before anything is saved.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => void write(false)}><Sparkles aria-hidden />Enhance with AI</Button>
            <Button variant="outline"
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
            <Button variant="outline"
              onClick={() => setMode({ kind: 'editing', draft: saved, missing: [], fromAi: false })}>
              Edit write-up
            </Button>
            <Button variant="outline" onClick={() => void write(false)}>
              <Sparkles aria-hidden />Write it again with AI
            </Button>
          </div>
        </>
      )}

      {mode.kind === 'writing' && (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <LoaderCircle aria-hidden className="size-4 animate-spin" />
          Writing it now. This can take up to a minute.
        </p>
      )}

      {mode.kind === 'missing' && (
        <div className="space-y-3">
          <p className="text-sm">To write a good write-up, a few more details would help:</p>
          <ul className="space-y-2">
            {mode.missing.map((m, i) => (
              <li key={i} className="rounded-2xl bg-muted px-4 py-2.5 text-sm">
                {m.question} <span className="text-muted-foreground">({missingLabel(m.field)})</span>
              </li>
            ))}
          </ul>
          <p className="text-sm text-muted-foreground">Everything you’ve entered is kept.</p>
          <div className="flex flex-wrap gap-2">
            <Link to={`/listings/${product.id}/edit`} className={buttonVariants()}>
              Add these details
            </Link>
            <Button variant="outline" onClick={() => void write(true)}>Write it anyway</Button>
            <Button variant="ghost" onClick={() => setMode({ kind: 'view' })}>Cancel</Button>
          </div>
        </div>
      )}

      {mode.kind === 'editing' && (
        <ListingEditor key={mode.fromAi ? 'ai' : 'own'} initial={mode.draft} missing={mode.missing} fromAi={mode.fromAi}
          saving={saving} onSave={d => void save(d)} onCancel={() => setMode({ kind: 'view' })} />
      )}
      </div>
    </Panel>
  )
}

function ListingText({ listing }: { listing: Draft }) {
  return (
    <div className="space-y-2">
      {listing.tagline && <p className="font-display text-xl leading-snug font-semibold">{listing.tagline}</p>}
      {listing.description && <p className="leading-relaxed whitespace-pre-line">{listing.description}</p>}
      {listing.highlights.length > 0 && (
        <ul className="space-y-1.5">
          {listing.highlights.map((h, i) => (
            <li key={i} className="flex gap-2"><Check aria-hidden className="mt-1 size-4 shrink-0 text-leaf-ink" />{h}</li>
          ))}
        </ul>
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
        <Notice tone="attention" icon={Sparkles}>
          Check it before saving: the AI only used what you told us, but you know your business best.
          Change anything you like.
        </Notice>
      )}
      <div className="space-y-2">
        <label htmlFor="tagline" className="text-sm font-medium">Tagline</label>
        <Input id="tagline" value={draft.tagline} maxLength={120}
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
            <Input aria-label={`Highlight ${i + 1}`} value={h} maxLength={200} onChange={e => setHighlight(i, e.target.value)} />
            <button type="button" aria-label={`Remove highlight ${i + 1}`}
              onClick={() => setDraft(d => ({ ...d, highlights: d.highlights.filter((_, n) => n !== i) }))}
              className={buttonVariants({ variant: 'ghost', size: 'icon', className: 'size-10' })}>
              <X aria-hidden className="size-4" />
            </button>
          </div>
        ))}
        {draft.highlights.length < 8 && (
          <button type="button" onClick={() => setDraft(d => ({ ...d, highlights: [...d.highlights, ''] }))}
            className={buttonVariants({ variant: 'link' })}>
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
        <Button disabled={saving || !(draft.tagline.trim() || draft.description.trim())}
          onClick={() => onSave(draft)}>
          {saving ? 'Saving…' : 'Save write-up'}
        </Button>
        <Button variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
    </div>
  )
}
