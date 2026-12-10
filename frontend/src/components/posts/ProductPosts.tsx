import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Megaphone } from 'lucide-react'
import { Loading, Notice, Panel } from '@/components/app/page'
import { PostRow } from '@/components/posts/PostRow'
import { buttonVariants } from '@/components/ui/button-variants'
import { listPosts, type Post } from '@/lib/posts'

// The Posts panel on a listing's page: Make a post, and the posts already made from it.
// "Make a post" is always offered: its screen says what's missing first (the listing, a
// photo), which is clearer than a button that does nothing.
type Load = { kind: 'loading' } | { kind: 'failed'; message: string } | { kind: 'ready'; posts: Post[] }

export function ProductPosts({ productId }: { productId: string }) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    listPosts(productId, controller.signal)
      .then(posts => setLoad({ kind: 'ready', posts }))
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: 'failed', message: err instanceof Error ? err.message : 'Something went wrong.' })
      })
    return () => controller.abort()
  }, [productId, attempt])

  const make = (
    <Link to={`/listings/${productId}/posts/new`} className={buttonVariants()}>
      <Megaphone aria-hidden="true" />Make a post
    </Link>
  )
  return (
    <Panel id="posts" title="Posts" actions={make}
      description="Turn this listing into a post for Instagram and Facebook. You check and approve it before anything goes out.">
      {load.kind === 'loading' && <Loading label="Loading its posts…" />}
      {load.kind === 'failed' && <Notice onRetry={() => { setLoad({ kind: 'loading' }); setAttempt(a => a + 1) }}>{load.message}</Notice>}
      {load.kind === 'ready' && load.posts.length === 0 && (
        <p className="text-sm text-muted-foreground">No posts made from it yet.</p>
      )}
      {load.kind === 'ready' && load.posts.length > 0 && (
        <ul className="space-y-3">
          {load.posts.map(post => <li key={post.id}><PostRow post={post} /></li>)}
        </ul>
      )}
    </Panel>
  )
}
