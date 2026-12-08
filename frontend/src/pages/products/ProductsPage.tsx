import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ImageOff, Plus, Tag } from 'lucide-react'
import { EmptyState, Loading, Notice, PageHeader } from '@/components/app/page'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { brand } from '@/config/brand'
import { api } from '@/lib/api'
import { AVAILABILITY_TONE, availabilityLabel, type Product } from '@/lib/products'

// The Listings tab (FIGG-11; called Products until 8 Dec 2026): what the business sells,
// products or services, newest first.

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
      <PageHeader title="Listings"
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
        <ul className="grid gap-3 sm:grid-cols-2 sm:gap-5 md:grid-cols-3">
          {load.products.map(p => <li key={p.id}><ProductCard product={p} /></li>)}
        </ul>
      )}
    </>
  )
}

function ProductCard({ product }: { product: Product }) {
  const photo = product.photos?.[0]
  const availability = availabilityLabel(product.availability)
  return (
    <Link to={`/listings/${product.id}`}
      className="group flex h-full items-center gap-4 overflow-hidden rounded-3xl border bg-card p-3 shadow-soft transition-transform duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring sm:block sm:p-0 sm:hover:-translate-y-1">
      {/* Phones: a small square photo beside the words. Wider: the photo across the top. */}
      {/* The whole photo, centred, whatever its shape: a soft blurred copy fills the space
          around it, so a tall bottle or a wide watch is never cut off. */}
      <div className="relative grid size-22 shrink-0 place-items-center overflow-hidden rounded-2xl bg-muted sm:aspect-[4/3] sm:size-auto sm:rounded-none">
        {photo ? (
          <>
            <img src={`/api/products/${product.id}/photos/${photo.id}`} alt="" aria-hidden="true"
              className="absolute inset-0 size-full scale-125 object-cover opacity-60 blur-2xl" />
            <img src={`/api/products/${product.id}/photos/${photo.id}`} alt=""
              className="relative size-full object-contain object-center transition-transform duration-500 group-hover:scale-[1.03]" />
          </>
        ) : <ImageOff aria-hidden="true" className="size-7 text-muted-foreground" />}
      </div>
      <div className="min-w-0 flex-1 sm:p-5">
        <p className="font-display text-base leading-snug font-semibold sm:text-lg">{product.name}</p>
        <p className="mt-0.5 text-sm text-muted-foreground">{product.category}</p>
        {(product.price_text || availability) && (
          <p className="mt-2 flex flex-wrap items-center gap-2 sm:mt-3">
            {product.price_text && <span className="font-medium">{product.price_text}</span>}
            {availability && product.availability && <Pill tone={AVAILABILITY_TONE[product.availability]}>{availability}</Pill>}
          </p>
        )}
      </div>
    </Link>
  )
}
