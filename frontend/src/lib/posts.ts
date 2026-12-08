// Posts (prototype M6/M7): the shapes the server sends, the calls, and the words the post
// screens use for each status. The server decides everything that matters (who may publish,
// where, how often); this file only says it plainly.

import { api } from './api'
import { PLATFORMS, PLATFORM_NAME, type Connection, type Platform } from './connections'
import type { PillTone } from '@/components/ui/pill'

// Instagram's caption limit; the server checks it too (posts.CAPTION_MAX).
export const CAPTION_MAX = 2200

export type PostStatus = 'draft' | 'approved' | 'publishing' | 'published' | 'partial' | 'failed'
export type PublicationStatus = 'pending' | 'processing' | 'published' | 'failed'

// One platform's result. `practice`: this one was never really posted (the server was in
// practice mode when it was published). `error` is a sentence the server wrote for the owner.
export type Publication = {
  platform: Platform
  status: PublicationStatus
  url: string | null
  error: string | null
  practice: boolean
}

// GET /api/posts/{id}. `practice`: this server posts nothing for real right now.
export type Post = {
  id: string
  product_id: string
  caption: string
  // kind "photo": one of the product's photos. Generated pictures and clips (the agent, M5) arrive
  // as another kind with the same shape.
  media: { kind: string; id: string; type: 'image' | 'video'; url: string }
  status: PostStatus
  approved_at: string | null
  created_at: string
  practice: boolean
  publications: Publication[]
}

export const getPost = (id: string, signal?: AbortSignal) => api<Post>(`/api/posts/${id}`, { signal })

export const listPosts = (productId?: string, signal?: AbortSignal) =>
  api<{ posts: Post[] }>(productId ? `/api/posts?product_id=${productId}` : '/api/posts', { signal })
    .then(({ posts }) => posts)

// What a post shows: one of the product's photos, or a picture or reel FIGGO made for it.
export type PostMediaChoice = { kind: 'photo' | 'generation'; id: string }

export const makePost = (productId: string, media: PostMediaChoice) =>
  api<Post>(`/api/products/${productId}/posts`, { method: 'POST', json: { media } })

export const saveCaption = (id: string, caption: string) =>
  api<Post>(`/api/posts/${id}`, { method: 'PATCH', json: { caption } })

export const approvePost = (id: string) => api<Post>(`/api/posts/${id}/approve`, { method: 'POST' })

// No platforms: a retry of the ones that didn't publish (the server works out which).
export const publishPost = (id: string, platforms: Platform[] = []) =>
  api<Post>(`/api/posts/${id}/publish`, { method: 'POST', json: { platforms } })

// The business's linked accounts, for the Publish panel: {instagram: "@wren.realty"}.
export async function linkedAccounts(signal?: AbortSignal): Promise<Partial<Record<Platform, string>>> {
  const found = await Promise.all(PLATFORMS.map(p => api<Connection>(`/api/connections/${p}`, { signal })))
  const linked: Partial<Record<Platform, string>> = {}
  PLATFORMS.forEach((p, i) => {
    const c = found[i]
    if (c.status === 'connected') linked[p] = c.handle ? (p === 'instagram' ? `@${c.handle}` : c.handle) : PLATFORM_NAME[p]
  })
  return linked
}

// Every platform this post reached was only practice (and it reached at least one).
function onlyPractice(post: Post): boolean {
  const done = post.publications.filter(p => p.status === 'published')
  return done.length > 0 && done.every(p => p.practice)
}

// The post's status as a pill: words that stand on their own, and a tone for the meaning.
export function postStatus(post: Post): { label: string; tone: PillTone } {
  switch (post.status) {
    case 'draft': return { label: 'Draft', tone: 'neutral' }
    case 'approved': return { label: 'Approved, not published', tone: 'attention' }
    case 'publishing': return { label: 'Publishing…', tone: 'neutral' }
    case 'published': return onlyPractice(post)
      ? { label: 'Published (practice)', tone: 'neutral' }
      : { label: 'Published', tone: 'good' }
    case 'partial': return { label: 'Partly published', tone: 'attention' }
    case 'failed': return { label: "Didn't publish", tone: 'problem' }
  }
}

// One platform's line under the post.
export function publicationStatus(p: Publication): { label: string; tone: PillTone } {
  switch (p.status) {
    case 'published': return p.practice ? { label: 'Published (practice)', tone: 'neutral' } : { label: 'Published', tone: 'good' }
    case 'failed': return { label: "Didn't publish", tone: 'problem' }
    default: return { label: 'Publishing…', tone: 'neutral' }
  }
}

// What the owner can do with the post now.
export const canEdit = (post: Post) => post.status === 'draft'
export const canPublish = (post: Post) => post.status === 'approved'
export const canRetry = (post: Post) => post.status === 'partial' || post.status === 'failed'
export const isPublishing = (post: Post) => post.status === 'publishing'

// The platforms a retry would send to: the ones not yet published.
export function retryPlatforms(post: Post): Platform[] {
  return post.publications.filter(p => p.status !== 'published').map(p => p.platform)
}

// Why the caption can't be saved, or null.
export function captionProblem(text: string): string | null {
  if (!text.trim()) return 'Write a caption.'
  if (text.trim().length > CAPTION_MAX) return `Keep it to ${CAPTION_MAX.toLocaleString('en-AU')} characters: Instagram allows no more.`
  return null
}

// The confirmation before publishing: exactly where it goes, and whether it's for real.
export function publishQuestion(where: string[], practice: boolean): string {
  const list = where.length > 1 ? `${where.slice(0, -1).join(', ')} and ${where[where.length - 1]}` : where[0]
  return practice
    ? `Publish to ${list}? This server is in practice mode: nothing will really be posted.`
    : `Publish this post now to ${list}? It goes live straight away.`
}

// "28 Nov, 3:02 pm" in the owner's own time.
export function shortDate(iso: string | null): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('en-AU', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
}

// --- The Posts list's filters and search (FIGGO Pro rebuild, 9 Dec 2026) ----------------

// What the owner wants to see: everything, what's waiting on them (a draft to check, an
// approved post to publish), what went out, or what didn't.
export type PostFilter = 'all' | 'waiting' | 'published' | 'problems'
export const POST_FILTERS: { name: PostFilter; label: string }[] = [
  { name: 'all', label: 'All' },
  { name: 'waiting', label: 'Needs you' },
  { name: 'published', label: 'Published' },
  { name: 'problems', label: 'Problems' },
]
const IN_FILTER: Record<PostFilter, PostStatus[]> = {
  all: ['draft', 'approved', 'publishing', 'published', 'partial', 'failed'],
  waiting: ['draft', 'approved'],
  published: ['publishing', 'published'],
  problems: ['partial', 'failed'],
}

export const inFilter = (post: Post, filter: PostFilter) => IN_FILTER[filter].includes(post.status)

export function filterCounts(posts: Post[]): Record<PostFilter, number> {
  const counts = { all: 0, waiting: 0, published: 0, problems: 0 }
  for (const post of posts) for (const f of POST_FILTERS) if (inFilter(post, f.name)) counts[f.name] += 1
  return counts
}

// Search by the listing's name or the caption, ignoring case and extra spaces.
export function matchesSearch(post: Post, listingName: string | undefined, query: string): boolean {
  const q = query.trim().toLowerCase().replace(/\s+/g, ' ')
  if (!q) return true
  return `${listingName ?? ''} ${post.caption}`.toLowerCase().replace(/\s+/g, ' ').includes(q)
}

// The words on the row's button: the next thing to do with the post. Every one opens the post.
export function nextStep(post: Post): { label: string; main: boolean } {
  if (canEdit(post)) return { label: 'Check it', main: false }
  if (canPublish(post)) return { label: 'Publish', main: true }
  if (canRetry(post)) return { label: 'Try again', main: false }
  return { label: 'Open', main: false }
}

// What the list says when a filter or search leaves nothing.
export function nothingShown(filter: PostFilter, query: string): string {
  if (query.trim()) return `No posts match "${query.trim()}".`
  switch (filter) {
    case 'waiting': return 'Nothing needs you: every post is published or on its way.'
    case 'published': return 'No posts published yet.'
    case 'problems': return 'No problems: every post that was sent went out.'
    case 'all': return 'No posts yet.'
  }
}

// The filter named in the Posts page's address (/posts?show=waiting), so Home can link
// straight to what needs the owner. Anything else is All.
export function filterFrom(value: string | null): PostFilter {
  return POST_FILTERS.find(f => f.name === value)?.name ?? 'all'
}
