import { useState, type FormEvent } from 'react'
import { Clock, Pencil } from 'lucide-react'
import { Notice, Panel } from '@/components/app/page'
import { Button } from '@/components/ui/button'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import { creditWords } from '@/lib/credits'
import {
  MAKING_IS_ON, REEL_NAME, creditsFor, makesWords, requestPayload, validateChoices, type ChoiceErrors,
  type ListingChoices, type ListingRequest, type StepId,
} from '@/lib/listingChoices'
import { photoUrl, type Product } from '@/lib/products'
import { PicturesSummary, ReelSummary } from './ChoicesSummary'
import { StepNav } from './parts'

// Step 4: everything chosen, in words, each part with "Change"; then the choices are saved as
// the product's waiting request.

export function ReviewStep({ product, choices, onGo, onSaved, onBack }: {
  product: Product; choices: ListingChoices; onGo: (step: StepId) => void
  onSaved: (request: ListingRequest) => void; onBack: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const problems = Object.entries(validateChoices(choices)) as [keyof ChoiceErrors, string][]

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy || problems.length) return
    setBusy(true)
    setError(null)
    try {
      onSaved(await api<ListingRequest>(`/api/products/${product.id}/listing-requests/waiting`, {
        method: 'PUT', json: requestPayload(choices),
      }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message
        : `Couldn't reach ${brand.name}. Check your internet connection and try again.`)
      setBusy(false)
    }
  }

  const cover = product.photos?.[0]
  const change = (step: StepId, what: string) => (
    <Button type="button" variant="outline" size="sm" onClick={() => onGo(step)} aria-label={`Change ${what}`}>
      <Pencil aria-hidden="true" />Change
    </Button>
  )

  return (
    <form onSubmit={submit} noValidate className="space-y-6">
      <Panel title="Your listing" actions={change('basics', 'the listing’s details')}>
        <div className="flex items-center gap-4">
          {cover && <img src={photoUrl(product.id, cover.id)} alt="" className="size-20 shrink-0 rounded-2xl border object-cover" />}
          <div className="min-w-0">
            <p className="truncate font-display font-semibold">{product.name}</p>
            <p className="text-sm text-muted-foreground">{product.category}</p>
            {product.price_text && <p className="mt-1 font-medium">{product.price_text}</p>}
          </div>
        </div>
      </Panel>

      <Panel title="Pictures" actions={change('pictures', 'the pictures')}>
        <PicturesSummary choices={choices} />
      </Panel>

      <Panel title={REEL_NAME} actions={change('reel', 'the reel')}>
        <ReelSummary choices={choices} />
      </Panel>

      <div className="rounded-3xl bg-leaf-soft px-5 py-4">
        <p className="font-display text-lg font-semibold">You’ve chosen {makesWords(choices)}.</p>
        <p className="mt-1 text-sm">Nothing is posted until you approve it.</p>
      </div>

      {!MAKING_IS_ON && (
        <Notice tone="attention" icon={Clock} title="Making them is coming next">
          {brand.name} can’t make the pictures and reels yet. Save your choices now and they’re kept with the
          listing, ready for when it can: you won’t need to choose again.
        </Notice>
      )}

      {problems.length > 0 && (
        <Notice title="A few things to fix first">
          <ul className="mt-1 space-y-2">
            {problems.map(([key, message]) => (
              <li key={key} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                {message}
                <Button type="button" variant="link" onClick={() => onGo(key === 'nothing' || key === 'note_reel' ? 'reel' : 'pictures')}>
                  Fix it
                </Button>
              </li>
            ))}
          </ul>
        </Notice>
      )}

      {error && <Notice>{error}</Notice>}

      {MAKING_IS_ON && (
        <p className="text-sm text-muted-foreground">
          Next, on your listing’s page, you’ll read the prompt for each one and choose which to make.
          Making all of them uses {creditWords(creditsFor(choices))} from your monthly credits.
        </p>
      )}

      <StepNav next="Save my choices" busy={busy && 'Saving…'} onBack={onBack} />
    </form>
  )
}
