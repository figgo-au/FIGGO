import { useEffect, useState, type ReactNode } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { Pencil } from 'lucide-react'
import { AppLayout } from '@/components/AppLayout'
import { ProductListing } from '@/components/ProductListing'
import { ProductPhotos } from '@/components/ProductPhotos'
import { buttonVariants } from '@/components/ui/button-variants'
import { api } from '@/lib/api'
import { availabilityLabel, type Product } from '@/lib/products'

// One product (/products/:id): everything the owner entered, and what to do next with it.

type Load = { kind: 'loading' } | { kind: 'failed'; message: string } | { kind: 'ready'; product: Product }

export function ProductPage() {
  const { id = '' } = useParams()
  return <AppLayout>{() => <ProductDetails key={id} id={id} />}</AppLayout>
}

function ProductDetails({ id }: { id: string }) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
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

  if (load.kind === 'loading') return <p className="text-muted-foreground">Loading…</p>
  if (load.kind === 'failed') {
    return (
      <div className="space-y-3">
        <p role="alert" className="text-destructive">{load.message}</p>
        <Link to="/products" className="text-sm font-medium text-brand hover:underline">Back to Products</Link>
      </div>
    )
  }

  const p = load.product
  const availability = availabilityLabel(p.availability)
  return (
    <article className="mx-auto max-w-2xl space-y-6">
      <div>
        <Link to="/products" className="text-sm text-muted-foreground hover:text-foreground">← Products</Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-[-0.02em]">{p.name}</h1>
            <p className="text-muted-foreground">{p.category}</p>
          </div>
          <Link to={`/products/${p.id}/edit`} className={buttonVariants({ variant: 'outline', className: 'h-10 px-4' })}>
            <Pencil aria-hidden />Edit
          </Link>
        </div>
        <p className="mt-3 flex flex-wrap items-center gap-2">
          {p.price_text && <span className="font-medium">{p.price_text}</span>}
          {availability && <span className="rounded-full bg-muted px-2 py-0.5 text-xs">{availability}</span>}
        </p>
      </div>

      <ProductPhotos productId={p.id} photos={p.photos ?? []} problems={photoProblems} />

      <ProductListing product={p} onSaved={product => setLoad({ kind: 'ready', product })} />

      <section className="space-y-4 rounded-xl border bg-card p-5 shadow-sm">
        <h2 className="font-medium">About it</h2>
        <Detail label="Description">{p.description}</Detail>
        <Detail label="Who it’s for">{p.target_audience}</Detail>
        <Detail label="What makes it special">
          {p.features.length > 0 && <ul className="list-disc space-y-1 pl-5">{p.features.map((f, i) => <li key={i}>{f}</li>)}</ul>}
        </Detail>
        {p.custom_fields.length > 0 && (
          <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-[auto_1fr]">
            {p.custom_fields.map((f, i) => (
              <div key={i} className="contents">
                <dt className="text-sm text-muted-foreground">{f.label}</dt>
                <dd>{f.value}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>
    </article>
  )
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <p className="text-sm text-muted-foreground">{label}</p>
      <div className="mt-0.5">{children || <span className="text-muted-foreground">Not given</span>}</div>
    </div>
  )
}
