import { useEffect, useId, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Check, Clapperboard, ImagePlus, LoaderCircle, Sparkles } from 'lucide-react'
import { BackLink, Loading, Notice, PageHeader, Panel } from '@/components/app/page'
import { Button } from '@/components/ui/button'
import { buttonVariants } from '@/components/ui/button-variants'
import { api } from '@/lib/api'
import { REEL_NAME } from '@/lib/listingChoices'
import { getProgress, pieceName, type Output } from '@/lib/making'
import { makePost, type PostMediaChoice } from '@/lib/posts'
import { photoUrl, type Product } from '@/lib/products'

// Make a post (/listings/:id/posts/new): choose the picture or reel; the product's saved
// listing becomes the caption, which the owner can edit on the next screen. Nothing is
// published from here: the post starts as a draft.
//
// The choices: the pictures and reel FIGGO made for the product (its "Pictures and reel"
// panel), then the product's own photos. "Post it" under a made file opens this page with it
// chosen (?made=<id>).

type Load =
  | { kind: 'loading' } | { kind: 'failed'; message: string }
  | { kind: 'ready'; product: Product; made: Output[] }

export function NewPostPage() {
  const { id = '' } = useParams()
  return <NewPost key={id} productId={id} />
}

const same = (a: PostMediaChoice | null, b: PostMediaChoice) => !!a && a.kind === b.kind && a.id === b.id

function NewPost({ productId }: { productId: string }) {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const legendId = useId()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [chosen, setChosen] = useState<PostMediaChoice | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const preselect = params.get('made')

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      api<Product>(`/api/products/${productId}`, { signal: controller.signal }),
      // The made files are a bonus: if they can't be read, the photos still can be posted.
      getProgress(productId, controller.signal).then(p => p.outputs).catch(() => [] as Output[]),
    ])
      .then(([product, outputs]) => {
        const made = outputs.filter(o => o.status === 'done' && o.url)
        setLoad({ kind: 'ready', product, made })
        if (preselect && made.some(o => o.id === preselect)) setChosen({ kind: 'generation', id: preselect })
        else if (!made.length && product.photos?.length === 1) setChosen({ kind: 'photo', id: product.photos[0].id })
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: 'failed', message: err instanceof Error ? err.message : 'Something went wrong.' })
      })
    return () => controller.abort()
  }, [productId, preselect])

  const back = { to: `/listings/${productId}`, label: load.kind === 'ready' ? load.product.name : 'Listing' }
  if (load.kind === 'loading') return <Loading label="Loading the listing…" />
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
  const hasMedia = photos.length > 0 || load.made.length > 0
  const toProduct = <Link to={back.to} className={buttonVariants({ variant: 'outline', size: 'sm' })}>Open {p.name}</Link>

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!chosen) { setError('Choose a picture or reel for the post.'); return }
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

  const option = (choice: PostMediaChoice, label: string, media: ReactNode) => (
    <label key={`${choice.kind}-${choice.id}`}
      className="relative block cursor-pointer overflow-hidden rounded-2xl border-2 border-transparent bg-muted has-checked:border-primary has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring">
      <input type="radio" name="media" value={`${choice.kind}:${choice.id}`} checked={same(chosen, choice)}
        onChange={() => { setChosen(choice); setError(null) }} className="sr-only" aria-label={label} />
      {media}
      {/* Not colour alone: the chosen one also gets a tick. */}
      {same(chosen, choice) && (
        <span aria-hidden="true" className="absolute top-2 right-2 grid size-7 place-items-center rounded-full bg-primary text-primary-foreground shadow-soft">
          <Check className="size-4" />
        </span>
      )}
    </label>
  )

  return (
    <form onSubmit={submit} className="mx-auto max-w-3xl space-y-6" noValidate>
      <PageHeader back={back} eyebrow={p.name} title="Make a post"
        description="Choose the picture or reel. The caption starts from this listing’s write-up, and you can change it next. Nothing is posted until you approve it." />

      {!hasListing && (
        <Notice tone="attention" icon={Sparkles} title="Save this listing’s write-up first" action={toProduct}>
          The write-up becomes the post’s caption. On the listing’s page, choose Enhance with AI or Write it myself, then save it.
        </Notice>
      )}
      {hasListing && !hasMedia && (
        <Notice tone="attention" icon={ImagePlus} title="Add a photo first" action={toProduct}>
          A post needs a picture. Add one or two photos on the listing’s page.
        </Notice>
      )}

      {hasListing && hasMedia && (
        <>
          <fieldset aria-labelledby={legendId} disabled={busy} className="space-y-6">
            <legend id={legendId} className="sr-only">Picture or reel for the post</legend>
            {load.made.length > 0 && (
              <Panel title="Made by FIGGO" description="The pictures and reel made for this listing.">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                  {load.made.map(o => {
                    const name = pieceName(o.piece_id, REEL_NAME)
                    return option({ kind: 'generation', id: o.id }, name, (
                      <>
                        {o.kind === 'video'
                          ? <video src={o.url ?? undefined} muted playsInline preload="metadata" className="aspect-square w-full object-cover" />
                          : <img src={o.url ?? undefined} alt="" className="aspect-square w-full object-cover" />}
                        <span className="flex items-center gap-1.5 bg-card px-3 py-2 text-sm font-medium">
                          {o.kind === 'video' && <Clapperboard className="size-4" aria-hidden="true" />}{name}
                        </span>
                      </>
                    ))
                  })}
                </div>
              </Panel>
            )}
            {photos.length > 0 && (
              <Panel title={load.made.length ? 'Or one of your photos' : 'Choose the picture'}
                description="The post gets its own copy, so changing the listing’s photos later won’t change it.">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                  {photos.map((photo, i) => option({ kind: 'photo', id: photo.id }, `Photo ${i + 1} of ${p.name}`,
                    <img src={photoUrl(productId, photo.id)} alt="" className="aspect-square w-full object-cover" />))}
                </div>
              </Panel>
            )}
          </fieldset>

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
