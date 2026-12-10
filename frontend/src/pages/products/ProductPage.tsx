import { useEffect, useState, type ReactNode } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { Check, Pencil } from 'lucide-react'
import { BackLink, Loading, Notice, PageHeader, Panel } from '@/components/app/page'
import { AgentChatPanel } from '@/components/agent/AgentChatPanel'
import { DeleteProduct } from '@/components/DeleteProduct'
import { ListingRequestPanel } from '@/components/listing/ListingRequestPanel'
import { ProductListing } from '@/components/ProductListing'
import { ProductPhotos } from '@/components/ProductPhotos'
import { ProductPosts } from '@/components/posts/ProductPosts'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { api } from '@/lib/api'
import { AVAILABILITY_TONE, availabilityLabel, type Product } from '@/lib/products'

// One listing (/listings/:id): everything the owner entered, and what to do next with it.

type Load = { kind: 'loading' } | { kind: 'failed'; message: string } | { kind: 'ready'; product: Product }

export function ProductPage() {
  const { id = '' } = useParams()
  return <ProductDetails key={id} id={id} />
}

function ProductDetails({ id }: { id: string }) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  // Bumped when the assistant saves a new plan, so the Pictures and reel panel shows it.
  const [planVersion, setPlanVersion] = useState(0)
  // Photos chosen on the Add product form that couldn't be added (see ProductFormPage).
  const photoProblems = (useLocation().state as { photoProblems?: string[] } | null)?.photoProblems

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
          <Link to={`/listings/${p.id}/edit`} className={buttonVariants({ variant: 'outline' })}>
            <Pencil aria-hidden="true" />Edit
          </Link>
        } />

      {/* Wide screens: the work on the listing on the left; what the owner entered about it,
          and deleting it, on the right. Phones: one column, in that order. */}
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0 space-y-6">
          <ProductPhotos productId={p.id} photos={p.photos ?? []} problems={photoProblems} />

          <ListingRequestPanel key={planVersion} productId={p.id} />

          <AgentChatPanel productId={p.id} onPlanChanged={() => setPlanVersion(v => v + 1)} />

          <ProductListing product={p} onSaved={product => setLoad({ kind: 'ready', product })} />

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
    </article>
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
