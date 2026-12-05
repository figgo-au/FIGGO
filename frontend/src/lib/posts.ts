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
