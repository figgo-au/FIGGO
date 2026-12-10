import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CircleCheck, ImageOff, PenLine, Plus, Tag } from 'lucide-react'
import { EmptyState, Loading, Notice, PageHeader } from '@/components/app/page'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { brand } from '@/config/brand'
import { api } from '@/lib/api'
import { AVAILABILITY_TONE, availabilityLabel, hasWriteUp, type Product } from '@/lib/products'

// The Listings tab (FIGG-11; called Products until 8 Dec 2026): what the business sells,
// products or services, newest first. Cards with pictures (Kalam, 9 Dec), each saying
// whether its write-up is ready (a post's caption comes from it).

type Load = { kind: 'loading' } | { kind: 'failed'; message: string } | { kind: 'ready'; products: Product[] }

export function ProductsPage() {
  return <ProductList />
}

function ProductList() {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    api<{ products: Product[] }>('/api/products', { signal: controller.signal })
      .then(({ products }) => setLoad({ kind: 'ready', products }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: 'failed', message: error instanceof Error ? error.message : 'Something went wrong.' })
      })
    return () => controller.abort()
  }, [])

  const addButton = (
    <Link to="/listings/new" className={buttonVariants()}>
      <Plus aria-hidden="true" />Add listing
    </Link>
  )
  const hasProducts = load.kind === 'ready' && load.products.length > 0

  return (
    <>
      <PageHeader eyebrow="Content" title="Listings"
        description={`What you sell, products or services. ${brand.name} writes each one's write-up from the details you give it.`}
        actions={hasProducts && addButton} />

      {load.kind === 'loading' && <Loading label="Loading your listings…" cards={3} />}
      {load.kind === 'failed' && <Notice onRetry={() => window.location.reload()}>{load.message}</Notice>}

      {load.kind === 'ready' && load.products.length === 0 && (
        <EmptyState icon={Tag} title="No listings yet" action={addButton}>
          Add what you sell. {brand.name} can then polish the write-up and post it for you.
        </EmptyState>
      )}

      {hasProducts && (
        <ul className="grid gap-3 sm:grid-cols-2 sm:gap-4 lg:grid-cols-3 2xl:grid-cols-4">
          {load.products.map(p => <li key={p.id}><ProductCard product={p} /></li>)}
        </ul>
      )}
    </>
  )
}

function ProductCard({ product }: { product: Product }) {
  const photo = product.photos?.[0]
  const photos = product.photos?.length ?? 0
  const availability = availabilityLabel(product.availability)
  const written = hasWriteUp(product)
  return (
    <Link to={`/listings/${product.id}`}
      className="group flex h-full items-center gap-3 overflow-hidden rounded-lg border bg-card p-3 transition-colors hover:border-input focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring sm:flex-col sm:items-stretch sm:gap-0 sm:p-0">
      {/* Phones: a small square photo beside the words. Wider: the photo across the top. */}
      {/* The whole photo, centred, whatever its shape: a soft blurred copy fills the space
          around it, so a tall bottle or a wide watch is never cut off. */}
      <div className="relative grid size-20 shrink-0 place-items-center overflow-hidden rounded-md bg-muted sm:aspect-[4/3] sm:size-auto sm:rounded-none sm:border-b">
        {photo ? (
          <>
            <img src={`/api/products/${product.id}/photos/${photo.id}`} alt="" aria-hidden="true"
              className="absolute inset-0 size-full scale-125 object-cover opacity-60 blur-2xl" />
            <img src={`/api/products/${product.id}/photos/${photo.id}`} alt=""
              className="relative size-full object-contain object-center transition-transform duration-500 group-hover:scale-[1.03]" />
          </>
        ) : <ImageOff aria-hidden="true" className="size-7 text-muted-foreground" />}
      </div>
      <div className="flex min-w-0 flex-1 flex-col sm:p-4">
        <p className="truncate font-semibold">{product.name}</p>
        <p className="truncate text-sm text-muted-foreground">{product.category}</p>
        {(product.price_text || availability) && (
          <p className="mt-2 flex flex-wrap items-center gap-2">
            {product.price_text && <span className="text-sm font-medium">{product.price_text}</span>}
            {availability && product.availability && <Pill tone={AVAILABILITY_TONE[product.availability]}>{availability}</Pill>}
          </p>
        )}
        <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground sm:mt-auto sm:pt-3">
          {written
            ? <span className="inline-flex items-center gap-1 font-medium text-leaf-ink"><CircleCheck className="size-3.5" aria-hidden="true" />Write-up ready</span>
            : <span className="inline-flex items-center gap-1"><PenLine className="size-3.5" aria-hidden="true" />No write-up yet</span>}
          <span>{photos === 1 ? '1 photo' : `${photos} photos`}</span>
        </p>
      </div>
    </Link>
  )
}
