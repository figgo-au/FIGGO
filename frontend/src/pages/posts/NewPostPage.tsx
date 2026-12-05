import { useEffect, useId, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Check, ImagePlus, LoaderCircle, Sparkles } from 'lucide-react'
import { BackLink, Loading, Notice, PageHeader, Panel } from '@/components/app/page'
import { Button } from '@/components/ui/button'
import { buttonVariants } from '@/components/ui/button-variants'
import { api } from '@/lib/api'
import { makePost } from '@/lib/posts'
import { photoUrl, type Product } from '@/lib/products'

// Make a post (/products/:id/posts/new): choose the picture; the product's saved listing
// becomes the caption, which the owner can edit on the next screen. Nothing is published
// from here: the post starts as a draft.
//
// The agent (M5/M7): "Generate with AI" goes here, as a second way to choose the picture: a
// generated picture or clip, chosen the same way, sent as {media: {kind: "generation", id}}.
// Until then the only choice is one of the product's own photos.

type Load = { kind: 'loading' } | { kind: 'failed'; message: string } | { kind: 'ready'; product: Product }

export function NewPostPage() {
  const { id = '' } = useParams()
  return <NewPost key={id} productId={id} />
}

function NewPost({ productId }: { productId: string }) {
  const navigate = useNavigate()
  const legendId = useId()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [chosen, setChosen] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    api<Product>(`/api/products/${productId}`, { signal: controller.signal })
      .then(product => {
        setLoad({ kind: 'ready', product })
        if (product.photos?.length === 1) setChosen(product.photos[0].id)     // one photo: nothing to choose
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: 'failed', message: err instanceof Error ? err.message : 'Something went wrong.' })
      })
    return () => controller.abort()
  }, [productId])

  const back = { to: `/products/${productId}`, label: load.kind === 'ready' ? load.product.name : 'Product' }
  if (load.kind === 'loading') return <Loading label="Loading the product…" />
  if (load.kind === 'failed') {
    return (
      <div className="mx-auto max-w-3xl space-y-5">
        <BackLink to={back.to}>{back.label}</BackLink>
        <Notice onRetry={() => window.location.reload()}>{load.message}</Notice>
      </div>
    )
  }

  const p = load.product
  const photos = p.photos ?? []
  const hasListing = !!p.ai_enhanced_at
  const toProduct = <Link to={back.to} className={buttonVariants({ variant: 'outline', size: 'sm' })}>Open {p.name}</Link>

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!chosen) { setError('Choose a picture for the post.'); return }
    setBusy(true)
    setError(null)
    try {
      const post = await makePost(productId, chosen)
      navigate(`/posts/${post.id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong.')
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="mx-auto max-w-3xl space-y-6" noValidate>
      <PageHeader back={back} eyebrow={p.name} title="Make a post"
        description="Choose the picture. The caption starts from this product’s listing, and you can change it next. Nothing is posted until you approve it." />

      {!hasListing && (
        <Notice tone="attention" icon={Sparkles} title="Save this product’s listing first" action={toProduct}>
          The listing becomes the post’s caption. On the product’s page, choose Enhance with AI or Write it myself, then save it.
        </Notice>
      )}
      {hasListing && photos.length === 0 && (
        <Notice tone="attention" icon={ImagePlus} title="Add a photo first" action={toProduct}>
          A post needs a picture. Add one or two photos on the product’s page.
        </Notice>
      )}

      {hasListing && photos.length > 0 && (
        <>
          <Panel title="Choose the picture" description="The post gets its own copy, so changing the product’s photos later won’t change it.">
            <fieldset aria-labelledby={legendId} disabled={busy}>
              <legend id={legendId} className="sr-only">Picture for the post</legend>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {photos.map((photo, i) => (
                  <label key={photo.id}
                    className="relative block cursor-pointer overflow-hidden rounded-2xl border-2 border-transparent bg-muted has-checked:border-primary has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring">
                    <input type="radio" name="photo" value={photo.id} checked={chosen === photo.id}
                      onChange={() => { setChosen(photo.id); setError(null) }} className="sr-only" />
                    <img src={photoUrl(productId, photo.id)} alt={`Photo ${i + 1} of ${p.name}`} className="aspect-square w-full object-cover" />
                    {/* Not colour alone: the chosen one also gets a tick. */}
                    {chosen === photo.id && (
                      <span aria-hidden="true" className="absolute top-2 right-2 grid size-7 place-items-center rounded-full bg-primary text-primary-foreground shadow-soft">
                        <Check className="size-4" />
                      </span>
                    )}
                  </label>
                ))}
              </div>
            </fieldset>
          </Panel>

          {error && <Notice>{error}</Notice>}

          <div className="flex flex-col gap-3 sm:flex-row">
            <Button type="submit" size="lg" disabled={busy}>
              {busy && <LoaderCircle aria-hidden="true" className="animate-spin" />}{busy ? 'Making the draft…' : 'Make the draft'}
            </Button>
            <Link to={back.to} className={buttonVariants({ variant: 'ghost', size: 'lg' })}>Cancel</Link>
          </div>
        </>
      )}
    </form>
  )
}
