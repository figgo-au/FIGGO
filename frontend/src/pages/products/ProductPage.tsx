import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { Link, Outlet, useLocation, useParams } from 'react-router-dom'
import { Check, Clapperboard, FileText, Image as ImageIcon, MessageCircle, Pencil } from 'lucide-react'
import { BackLink, Loading, Notice, PageHeader, Panel, SectionTabs } from '@/components/app/page'
import { AgentChatPanel } from '@/components/agent/AgentChatPanel'
import { DeleteProduct } from '@/components/DeleteProduct'
import { MakingView } from '@/components/listing/MakingView'
import { ProductListing } from '@/components/ProductListing'
import { ProductPhotos } from '@/components/ProductPhotos'
import { ProductPosts } from '@/components/posts/ProductPosts'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { api } from '@/lib/api'
import { AVAILABILITY_TONE, availabilityLabel, type Product } from '@/lib/products'

// One listing (/listings/:id), in four views so each has room: Details (what the owner
// entered, the write-up, posts), Pictures, Reels, and Chat with FIGGO. This page loads the
// listing once and keeps the header and tabs; the views below swap as the tabs change.

type Load = { kind: 'loading' } | { kind: 'failed'; message: string } | { kind: 'ready'; product: Product }

type Listing = { product: Product; setProduct: (product: Product) => void }
const ListingContext = createContext<Listing | null>(null)

function useListing(): Listing {
  const listing = useContext(ListingContext)
  if (!listing) throw new Error('useListing is only for the views inside ProductPage')
  return listing
}

export function ProductPage() {
  const { id = '' } = useParams()
  return <ProductLayout key={id} id={id} />
}

function ProductLayout({ id }: { id: string }) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    api<Product>(`/api/products/${id}`, { signal: controller.signal })
      .then(product => setLoad({ kind: 'ready', product }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: 'failed', message: error instanceof Error ? error.message : 'Something went wrong.' })
      })
    return () => controller.abort()
  }, [id])

  if (load.kind === 'loading') return <Loading label="Loading the listing…" />
  if (load.kind === 'failed') {
    return (
      <div className="space-y-5">
        <BackLink to="/listings">Listings</BackLink>
        <Notice onRetry={() => window.location.reload()}>{load.message}</Notice>
      </div>
    )
  }

  const p = load.product
  const availability = availabilityLabel(p.availability)
  const base = `/listings/${p.id}`
  return (
    <article className="mx-auto max-w-6xl">
      <PageHeader back={{ to: '/listings', label: 'Listings' }} eyebrow={p.category} title={p.name}
        description={(p.price_text || availability) && (
          <span className="flex flex-wrap items-center gap-2">
            {p.price_text && <span className="font-medium text-foreground">{p.price_text}</span>}
            {availability && p.availability && <Pill tone={AVAILABILITY_TONE[p.availability]}>{availability}</Pill>}
          </span>
        )}
        actions={
          <Link to={`${base}/edit`} className={buttonVariants({ variant: 'outline' })}>
            <Pencil aria-hidden="true" />Edit
          </Link>
        } />

      <SectionTabs label="Parts of this listing" tabs={[
        { to: base, label: 'Details', icon: FileText, end: true },
        { to: `${base}/pictures`, label: 'Pictures', icon: ImageIcon },
        { to: `${base}/reels`, label: 'Reels', icon: Clapperboard },
        { to: `${base}/chat`, label: 'Chat with FIGGO', icon: MessageCircle },
      ]} />

      <ListingContext.Provider value={{ product: p, setProduct: product => setLoad({ kind: 'ready', product }) }}>
        <Outlet />
      </ListingContext.Provider>
    </article>
  )
}

// Details: the photos and what the owner entered, the write-up, posts, and deleting it.
export function ListingDetailsView() {
  const { product: p, setProduct } = useListing()
  // Photos chosen on the Add product form that couldn't be added (see ProductFormPage).
  const photoProblems = (useLocation().state as { photoProblems?: string[] } | null)?.photoProblems
  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="min-w-0 space-y-6">
        <ProductPhotos productId={p.id} photos={p.photos ?? []} problems={photoProblems} />
        <ProductListing product={p} onSaved={setProduct} />
        <ProductPosts productId={p.id} />
      </div>

      <div className="min-w-0 space-y-6">
        <Panel title="About it" id="about">
          <dl className="space-y-5">
            <Detail label="Description">{p.description && <p className="whitespace-pre-line">{p.description}</p>}</Detail>
            <Detail label="Who it’s for">{p.target_audience}</Detail>
            <Detail label="What makes it special">
              {p.features.length > 0 && (
                <ul className="space-y-1.5">
                  {p.features.map((f, i) => (
                    <li key={i} className="flex gap-2"><Check aria-hidden="true" className="mt-1 size-4 shrink-0 text-leaf-ink" />{f}</li>
                  ))}
                </ul>
              )}
            </Detail>
          </dl>
          {p.custom_fields.length > 0 && (
            <dl className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
              {p.custom_fields.map((f, i) => (
                <div key={i} className="rounded-md bg-background px-4 py-3">
                  <dt className="text-sm text-muted-foreground">{f.label}</dt>
                  <dd className="mt-0.5 font-medium">{f.value}</dd>
                </div>
              ))}
            </dl>
          )}
        </Panel>

        <DeleteProduct productId={p.id} name={p.name} />
      </div>
    </div>
  )
}

export function ListingPicturesView() {
  return <MakingView productId={useListing().product.id} kind="picture" />
}

export function ListingReelsView() {
  return <MakingView productId={useListing().product.id} kind="reel" />
}

// Chat with FIGGO: it can plan pictures and reels; when it does, point to where they are.
export function ListingChatView() {
  const { product } = useListing()
  const [planChanged, setPlanChanged] = useState(false)
  const base = `/listings/${product.id}`
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      {planChanged && (
        <Notice tone="info" title="Plan updated">
          See the prompts in <Link className="font-medium underline underline-offset-2" to={`${base}/pictures`}>Pictures</Link> or{' '}
          <Link className="font-medium underline underline-offset-2" to={`${base}/reels`}>Reels</Link> before anything is made.
        </Notice>
      )}
      <AgentChatPanel productId={product.id} onPlanChanged={() => setPlanChanged(true)} />
    </div>
  )
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-sm font-medium text-muted-foreground">{label}</dt>
      <dd className="mt-1 leading-relaxed">{children || <span className="text-muted-foreground">Not given</span>}</dd>
    </div>
  )
}
