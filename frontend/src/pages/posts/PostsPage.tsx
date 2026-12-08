import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Megaphone, Search, Tag } from 'lucide-react'
import { EmptyState, Loading, Notice, PageHeader } from '@/components/app/page'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { PostPicture } from '@/components/posts/PostRow'
import { Input } from '@/components/ui/input'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { api } from '@/lib/api'
import { PLATFORM_NAME } from '@/lib/connections'
import {
  POST_FILTERS, filterCounts, filterFrom, inFilter, listPosts, matchesSearch, nextStep, nothingShown,
  postStatus, publicationStatus, shortDate, type Post, type PostFilter,
} from '@/lib/posts'
import type { Product } from '@/lib/products'
import { cn } from '@/lib/utils'

// The Posts tab: every post the business has made from its listings, newest first, with
// where each one stands and the next thing to do with it. Filters with counts (Needs you,
// Published, Problems) and a search above one list: a table on wide screens, rows on phones.
// FIGGO Pro layout, 9 Dec 2026. A post is made from its listing's page.

type Load =
  | { kind: 'loading' }
  | { kind: 'failed'; message: string }
  | { kind: 'ready'; posts: Post[]; names: Record<string, string> }

export function PostsPage() {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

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
  }, [attempt])

  const toListings = (
    <Link to="/listings" className={buttonVariants()}><Tag aria-hidden="true" />Choose a listing</Link>
  )
  const hasPosts = load.kind === 'ready' && load.posts.length > 0

  return (
    <>
      <PageHeader eyebrow="Content" title="Posts"
        description="Every post made from your listings. Nothing goes out until you approve it and choose where."
        actions={hasPosts && toListings} />

      {load.kind === 'loading' && <Loading label="Loading your posts…" />}
      {load.kind === 'failed' && <Notice onRetry={() => { setLoad({ kind: 'loading' }); setAttempt(a => a + 1) }}>{load.message}</Notice>}

      {load.kind === 'ready' && load.posts.length === 0 && (
        <EmptyState icon={Megaphone} title="No posts yet" action={toListings}>
          Open a listing and choose Make a post. Its write-up becomes the caption, and you pick the picture.
        </EmptyState>
      )}

      {hasPosts && <PostList posts={load.posts} names={load.names} />}
    </>
  )
}

function PostList({ posts, names }: { posts: Post[]; names: Record<string, string> }) {
  // The filter lives in the address (/posts?show=problems), so Home can link to it and Back
  // returns to the same view.
  const [params, setParams] = useSearchParams()
  const filter = filterFrom(params.get('show'))
  const setFilter = (f: PostFilter) => setParams(f === 'all' ? {} : { show: f }, { replace: true })
  const [query, setQuery] = useState('')
  const counts = filterCounts(posts)
  const shown = posts.filter(p => inFilter(p, filter) && matchesSearch(p, names[p.product_id], query))

  return (
    <>
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div role="group" aria-label="Show" className="grid grid-cols-4 gap-1 rounded-lg bg-muted p-1 sm:inline-grid sm:w-auto">
          {POST_FILTERS.map(f => (
            <button key={f.name} type="button" aria-pressed={filter === f.name} onClick={() => setFilter(f.name)}
              className={cn('inline-flex min-h-8 flex-wrap items-center justify-center gap-x-1.5 rounded-md px-2 py-1.5 text-[13px] leading-tight font-medium transition-colors pointer-coarse:min-h-10 sm:px-3 sm:whitespace-nowrap',
                'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
                filter === f.name ? 'bg-card text-foreground shadow-soft' : 'text-muted-foreground hover:text-foreground')}>
              {f.label}
              <span className="text-xs tabular-nums text-muted-foreground">{counts[f.name]}</span>
            </button>
          ))}
        </div>
        <label className="relative block sm:w-64">
          <span className="sr-only">Search posts</span>
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
          <Input type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Search posts" className="pl-9" />
        </label>
      </div>

      <div className="rounded-lg border bg-card">
        {shown.length === 0 ? (
          <p role="status" className="px-4 py-12 text-center text-sm text-muted-foreground">{nothingShown(filter, query)}</p>
        ) : (
          <>
            {/* Wide screens: a table. */}
            <table className="hidden w-full text-sm md:table">
              <caption className="sr-only">Your posts</caption>
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th scope="col" className="w-[46%] py-2.5 pr-3 pl-5 font-medium">Post</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Status</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Where</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Made</th>
                  <th scope="col" className="py-2.5 pr-5 pl-3"><span className="sr-only">Next step</span></th>
                </tr>
              </thead>
              <tbody>
                {shown.map(post => {
                  const status = postStatus(post), step = nextStep(post)
                  const name = names[post.product_id] ?? 'A deleted listing'
                  const problem = post.publications.find(p => p.status === 'failed' && p.error)?.error
                  return (
                    <tr key={post.id} className="border-b transition-colors last:border-0 hover:bg-muted/40">
                      <td className="py-3 pr-3 pl-5">
                        <div className="flex items-center gap-3">
                          <PostPicture post={post} className="size-11 shrink-0 rounded-md" />
                          <div className="min-w-0">
                            <p className="truncate font-medium">{name}</p>
                            <p className="line-clamp-1 text-muted-foreground">{post.caption}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-3 py-3">
                        <Pill tone={status.tone}>{status.label}</Pill>
                        {problem && <p className="mt-1 line-clamp-2 max-w-56 text-xs text-destructive">{problem}</p>}
                      </td>
                      <td className="px-3 py-3"><Where post={post} /></td>
                      <td className="px-3 py-3 whitespace-nowrap text-muted-foreground">{shortDate(post.created_at)}</td>
                      <td className="py-3 pr-5 pl-3 text-right">
                        <Link to={`/posts/${post.id}`}
                          className={buttonVariants({ variant: step.main ? 'default' : 'outline', size: 'sm' })}>
                          {step.label}<span className="sr-only">: {name}, made {shortDate(post.created_at)}</span>
                        </Link>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>

            {/* Phones: one row per post; the whole row opens it. */}
            <ul className="divide-y md:hidden">
              {shown.map(post => {
                const status = postStatus(post), step = nextStep(post)
                return (
                  <li key={post.id}>
                    <Link to={`/posts/${post.id}`}
                      className="flex gap-3 rounded-lg px-4 py-3.5 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring active:bg-muted/50">
                      <PostPicture post={post} className="size-14 shrink-0 rounded-md" />
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <p className="truncate text-sm font-medium">{names[post.product_id] ?? 'A deleted listing'}</p>
                        <p className="line-clamp-2 text-sm text-muted-foreground">{post.caption}</p>
                        <div className="flex flex-wrap items-center gap-2">
                          <Pill tone={status.tone}>{status.label}</Pill><Where post={post} />
                          {step.main && <span className="text-xs font-semibold text-primary">{step.label} next</span>}
                        </div>
                      </div>
                    </Link>
                  </li>
                )
              })}
            </ul>
          </>
        )}
      </div>
    </>
  )
}

// Where the post went: each platform's icon, faded when it didn't publish, its status in
// words for screen readers and on hover.
function Where({ post }: { post: Post }) {
  if (!post.publications.length) return <span className="text-xs whitespace-nowrap text-muted-foreground">Not posted yet</span>
  return (
    <span className="inline-flex items-center gap-1.5">
      {post.publications.map(p => {
        const words = `${PLATFORM_NAME[p.platform]}: ${publicationStatus(p).label}`
        return (
          <span key={p.platform} title={words} className={cn('inline-flex', p.status === 'failed' && 'opacity-40 grayscale')}>
            <PlatformIcon platform={p.platform} className="size-5" />
            <span className="sr-only">{words}</span>
          </span>
        )
      })}
    </span>
  )
}
