import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Megaphone, Package } from 'lucide-react'
import { EmptyState, Loading, Notice, PageHeader } from '@/components/app/page'
import { PostRow } from '@/components/posts/PostRow'
import { buttonVariants } from '@/components/ui/button-variants'
import { api } from '@/lib/api'
import { listPosts, type Post } from '@/lib/posts'
import type { Product } from '@/lib/products'

// The Posts tab: every post the business has made from its products, newest first, with
// where each one stands. A post is made from its product's page.

type Load =
  | { kind: 'loading' }
  | { kind: 'failed'; message: string }
  | { kind: 'ready'; posts: Post[]; names: Record<string, string> }

export function PostsPage() {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      listPosts(undefined, controller.signal),
      api<{ products: Product[] }>('/api/products', { signal: controller.signal }),
    ])
      .then(([posts, { products }]) =>
        setLoad({ kind: 'ready', posts, names: Object.fromEntries(products.map(p => [p.id, p.name])) }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: 'failed', message: error instanceof Error ? error.message : 'Something went wrong.' })
      })
    return () => controller.abort()
  }, [])

  const toProducts = (
    <Link to="/products" className={buttonVariants()}><Package aria-hidden="true" />Choose a product</Link>
  )

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Posts"
        description="Posts made from your products. Nothing goes out until you approve it and choose where." />

      {load.kind === 'loading' && <Loading label="Loading your posts…" />}
      {load.kind === 'failed' && <Notice onRetry={() => window.location.reload()}>{load.message}</Notice>}

      {load.kind === 'ready' && load.posts.length === 0 && (
        <EmptyState icon={Megaphone} title="No posts yet" action={toProducts}>
          Open a product and choose Make a post. Its listing becomes the caption, and you pick the picture.
        </EmptyState>
      )}

      {load.kind === 'ready' && load.posts.length > 0 && (
        <ul className="space-y-3">
          {load.posts.map(post => (
            <li key={post.id}><PostRow post={post} productName={load.names[post.product_id]} /></li>
          ))}
        </ul>
      )}
    </div>
  )
}
