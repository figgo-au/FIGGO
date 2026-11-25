import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ImageOff, Plus } from 'lucide-react'
import { AppLayout } from '@/components/AppLayout'
import { buttonVariants } from '@/components/ui/button-variants'
import { api } from '@/lib/api'
import { availabilityLabel, type Product } from '@/lib/products'

// The Products tab (FIGG-11): the business's catalogue, newest first.

type Load = { kind: 'loading' } | { kind: 'failed'; message: string } | { kind: 'ready'; products: Product[] }

export function ProductsPage() {
  return <AppLayout>{() => <ProductList />}</AppLayout>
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
    <Link to="/products/new" className={buttonVariants({ className: 'h-10 px-4' })}>
      <Plus aria-hidden />Add product
    </Link>
  )

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-[-0.02em]">Products</h1>
        {load.kind === 'ready' && load.products.length > 0 && addButton}
      </div>

      {load.kind === 'loading' && <p className="mt-6 text-muted-foreground">Loading your products…</p>}
      {load.kind === 'failed' && <p role="alert" className="mt-6 text-destructive">{load.message}</p>}

      {load.kind === 'ready' && load.products.length === 0 && (
        <div className="mt-6 rounded-xl border bg-card p-8 text-center">
          <h2 className="font-medium">No products yet</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Add what you sell. FIGGO can then polish the listing and post it for you.
          </p>
          <div className="mt-4 flex justify-center">{addButton}</div>
        </div>
      )}

      {load.kind === 'ready' && load.products.length > 0 && (
        <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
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
    <Link to={`/products/${product.id}`}
      className="block overflow-hidden rounded-xl border bg-card shadow-sm transition-shadow hover:shadow-md focus-visible:outline-2 focus-visible:outline-ring">
      <div className="grid aspect-[4/3] place-items-center bg-muted">
        {photo
          ? <img src={`/api/products/${product.id}/photos/${photo.id}`} alt="" className="size-full object-cover" />
          : <ImageOff aria-hidden className="size-6 text-muted-foreground" />}
      </div>
      <div className="space-y-1 p-4">
        <p className="font-medium">{product.name}</p>
        <p className="text-sm text-muted-foreground">{product.category}</p>
        <p className="flex flex-wrap items-center gap-2 text-sm">
          {product.price_text && <span>{product.price_text}</span>}
          {availability && <span className="rounded-full bg-muted px-2 py-0.5 text-xs">{availability}</span>}
        </p>
      </div>
    </Link>
  )
}
