import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useBusiness } from '@/components/app/useBusiness'
import { BackLink, Loading, Notice, PageHeader } from '@/components/app/page'
import { BasicsStep } from '@/components/listing/BasicsStep'
import { PicturesStep } from '@/components/listing/PicturesStep'
import { ReelStep } from '@/components/listing/ReelStep'
import { ReviewStep } from '@/components/listing/ReviewStep'
import { Stepper } from '@/components/listing/parts'
import { api } from '@/lib/api'
import type { Business } from '@/lib/businessSetup'
import {
  REEL_NAME, STEPS, choicesFromRequest, clearDraft, defaultChoices, loadDraft, saveDraft, stepFrom,
  type ListingChoices, type ListingRequest, type StepId,
} from '@/lib/listingChoices'
import { photoUrl, type Product } from '@/lib/products'

// Add product, in four steps (Nikhil, 2 Dec 2026):
//   1. Product: name, category, price, photos, an optional description.
//   2. Pictures: the profile image, Instagram, Facebook; templates, a note, logo and name.
//   3. Reel: make one or not; a style, a note, logo and name.
//   4. Check: everything in words; save the choices.
// /products/new is step 1 of a new product. Once it's saved, the steps continue at
// /products/:id/create?step=..., which is also how a saved product gets (new) pictures and
// a reel. The step is in the address, so the phone's back button moves between steps, and
// the choices are kept in the tab (lib/listingChoices.ts, "draft") until they are saved.

const HEADINGS: Record<StepId, { title: string; description: string }> = {
  basics: { title: 'Add a product', description: 'Start with the basics. Next, you’ll choose the pictures and a reel.' },
  pictures: { title: 'Pictures', description: 'Choose where you’ll use them. Pick a template for each, or let FIGGO choose.' },
  reel: { title: REEL_NAME, description: 'A short video of your product, for Reels.' },
  review: { title: 'Check your choices', description: 'Here’s everything you chose. Change anything before you save.' },
}

export function NewListingPage() {
  const { id } = useParams()
  const business = useBusiness()
  return <ListingWizard key={id ?? 'new'} business={business} productId={id} />
}

type Load =
  | { kind: 'loading' }
  | { kind: 'failed'; message: string }
  | { kind: 'ready'; product: Product | null; choices: ListingChoices }

function ListingWizard({ business, productId }: { business: Business; productId?: string }) {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const step = stepFrom(params.get('step'), !!productId)
  // Step 1 hands over the product it just saved, so step 2 doesn't load it again. Read once:
  // it only matters for the first load.
  const handed = useRef((useLocation().state as { product?: Product } | null)?.product)
  const [load, setLoad] = useState<Load>(productId ? { kind: 'loading' } : { kind: 'ready', product: null, choices: defaultChoices() })
  const [attempt, setAttempt] = useState(0)
  const stepper = useRef<HTMLElement>(null)
  const first = useRef(true)

  useEffect(() => {
    if (!productId) return
    const controller = new AbortController()
    const { signal } = controller
    const given = handed.current
    Promise.all([
      given?.id === productId ? given : api<Product>(`/api/products/${productId}`, { signal }),
      api<{ requests: ListingRequest[] }>(`/api/products/${productId}/listing-requests`, { signal }),
    ]).then(([product, { requests }]) => {
      // Where the owner left off in this tab; else what they saved before; else a fresh start.
      const waiting = requests.find(r => r.status === 'waiting')
      const choices = loadDraft(productId) ?? (waiting ? choicesFromRequest(waiting.choices) : defaultChoices())
      setLoad({ kind: 'ready', product, choices })
    }).catch((error: unknown) => {
      if (!signal.aborted) setLoad({ kind: 'failed', message: error instanceof Error ? error.message : 'Something went wrong.' })
    })
    return () => controller.abort()
  }, [productId, attempt])

  // A new step starts at the top, with focus on the steps (so the keyboard and screen
  // readers start there too). Not on the first visit: the page's own focus is fine.
  useEffect(() => {
    if (first.current) { first.current = false; return }
    window.scrollTo({ top: 0 })
    stepper.current?.focus({ preventScroll: true })
  }, [step])

  const back = productId ? { to: `/products/${productId}`, label: 'Back to the product' } : { to: '/products', label: 'Products' }

  if (load.kind === 'loading') return <div className="mx-auto max-w-3xl"><Loading label="Loading the product…" /></div>
  if (load.kind === 'failed') {
    return (
      <div className="mx-auto max-w-3xl space-y-5">
        <BackLink to={back.to}>{back.label}</BackLink>
        <Notice onRetry={() => { setLoad({ kind: 'loading' }); setAttempt(a => a + 1) }}>{load.message}</Notice>
      </div>
    )
  }

  const { product, choices } = load
  const setChoices = (next: ListingChoices) => {
    setLoad({ kind: 'ready', product, choices: next })
    if (productId) saveDraft(productId, next)
  }
  const go = (to: StepId) => setParams({ step: to })
  const at = STEPS.findIndex(s => s.id === step)
  const goBack = () => go(STEPS[Math.max(0, at - 1)].id)
  const cover = product?.photos?.[0]
  const photo = product && cover ? photoUrl(product.id, cover.id) : null

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader back={back} eyebrow={`Step ${at + 1} of ${STEPS.length}`}
        title={step === 'basics' && product ? 'Your product' : HEADINGS[step].title}
        description={HEADINGS[step].description} />
      <Stepper ref={stepper} current={step} canGo={!!product} onGo={go} />

      {step === 'basics' && (
        <BasicsStep business={business} product={product}
          onSaved={saved => {
            if (productId) {
              setLoad({ kind: 'ready', product: saved, choices })
              go('pictures')
            } else {
              // Continue at the product's own address; replace, so "back" never returns to
              // an empty Add product form that would add it twice.
              navigate(`/products/${saved.id}/create?step=pictures`, { replace: true, state: { product: saved } })
            }
          }} />
      )}
      {step === 'pictures' && product && (
        <PicturesStep business={business} choices={choices} onChange={setChoices} onNext={() => go('reel')} onBack={goBack} />
      )}
      {step === 'reel' && product && (
        <ReelStep business={business} choices={choices} photo={photo} onChange={setChoices} onNext={() => go('review')} onBack={goBack} />
      )}
      {step === 'review' && product && (
        <ReviewStep product={product} choices={choices} onGo={go} onBack={goBack}
          onSaved={() => {
            clearDraft(product.id)
            navigate(`/products/${product.id}`)
          }} />
      )}
    </div>
  )
}
