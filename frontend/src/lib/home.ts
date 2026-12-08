// Home (/home, FIGGO Pro rebuild, 9 Dec 2026): the first screen after log-in. What needs the
// owner, how their posts are doing, what's left this month. Kept apart from the screen so
// every rule can be tested on its own (home.test.ts). Every figure comes from what the app
// already has (posts, listings, credits, insights, connections); nothing is estimated, and
// what can't be known shows "—" with the reason.

import { DASH, PLATFORM_LABEL, cardStatus, formatCount, type PlatformCard } from '@/lib/insights'
import type { Post } from '@/lib/posts'
import { hasWriteUp, type Product } from '@/lib/products'

export const HOME_TIME_ZONE = 'Australia/Sydney'

// "Good morning" until noon, "Good afternoon" until 5 pm, then "Good evening", on Sydney time
// (the same clock as the credits and insights).
export function greeting(now: Date, timeZone = HOME_TIME_ZONE): string {
  const hour = Number(new Intl.DateTimeFormat('en-AU', { hour: 'numeric', hourCycle: 'h23', timeZone }).format(now))
  return hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
}

// "Wednesday 9 December".
export const dayLabel = (now: Date, timeZone = HOME_TIME_ZONE) =>
  now.toLocaleDateString('en-AU', { weekday: 'long', day: 'numeric', month: 'long', timeZone })

const newestFirst = (a: Post, b: Post) => Date.parse(b.created_at) - Date.parse(a.created_at)

export type PostCounts = {
  toCheck: number          // drafts: the owner reads and approves them
  toPublish: number        // approved, not yet sent
  problems: number         // didn't publish everywhere
  published: number        // reached a platform for real
  practice: number         // "published" only in practice mode: nothing was really posted
}

export function postCounts(posts: Post[]): PostCounts {
  const counts: PostCounts = { toCheck: 0, toPublish: 0, problems: 0, published: 0, practice: 0 }
  for (const post of posts) {
    if (post.status === 'draft') counts.toCheck += 1
    else if (post.status === 'approved') counts.toPublish += 1
    if (post.status === 'partial' || post.status === 'failed') counts.problems += 1
    if (post.status === 'published' || post.status === 'partial') {
      const reached = post.publications.filter(p => p.status === 'published')
      if (reached.some(p => !p.practice)) counts.published += 1
      else if (reached.length) counts.practice += 1
    }
  }
  return counts
}

// Posts waiting for the owner: drafts to check and approved posts to publish, newest first.
export const waitingPosts = (posts: Post[], limit = 5) =>
  posts.filter(p => p.status === 'draft' || p.status === 'approved').sort(newestFirst).slice(0, limit)

// Posts that were sent (or are being sent), newest first.
export const recentPosts = (posts: Post[], limit = 4) =>
  posts.filter(p => ['publishing', 'published', 'partial', 'failed'].includes(p.status)).sort(newestFirst).slice(0, limit)

const plural = (n: number, one: string, many: string) => `${n.toLocaleString('en-AU')} ${n === 1 ? one : many}`

// The line at the top of Home when posts need the owner, or null when nothing does.
export function attentionLine(counts: Pick<PostCounts, 'toCheck' | 'toPublish'>): string | null {
  const parts = [
    counts.toCheck && `${plural(counts.toCheck, 'post', 'posts')} to check and approve`,
    counts.toPublish && `${plural(counts.toPublish, 'approved post', 'approved posts')} to publish`,
  ].filter(Boolean)
  return parts.length ? `${parts.join(', and ')}.` : null
}

export function problemLine(problems: number): string | null {
  if (!problems) return null
  return problems === 1 ? "1 post didn't publish everywhere." : `${plural(problems, 'post', 'posts')} didn't publish everywhere.`
}

// The Listings tile's note.
export function listingsNote(products: Pick<Product, 'ai_description'>[]): string {
  if (!products.length) return 'Add what you sell to start'
  const missing = products.filter(p => !hasWriteUp(p)).length
  if (!missing) return 'All have a write-up'
  return `${missing.toLocaleString('en-AU')} without a write-up`
}

// The Published tile's note: practice posts are counted apart, never as real ones.
export function publishedNote(counts: Pick<PostCounts, 'practice'>): string {
  return counts.practice
    ? `Plus ${plural(counts.practice, 'practice post', 'practice posts')}: nothing was really posted`
    : 'Posts that reached Instagram or Facebook'
}

// One platform's line on Home: views of the period's counted posts, or why there's no number.
export type PlatformLine = { platform: PlatformCard['platform']; name: string; views: string; detail: string }

export function platformLine(card: PlatformCard): PlatformLine {
  const name = PLATFORM_LABEL[card.platform]
  const all = card.groups.all
  if (card.state === 'ready') {
    const counting = all.posts_counting ? `, ${all.posts_counting.toLocaleString('en-AU')} still being counted` : ''
    return { platform: card.platform, name, views: formatCount(all.totals.views), detail: `${plural(all.posts_ready, 'post', 'posts')} counted${counting}` }
  }
  // Not linked, no posts, still counting, or not available: no number, and the reason.
  return { platform: card.platform, name, views: DASH, detail: shortStatus(card) }
}

function shortStatus(card: PlatformCard): string {
  switch (card.state) {
    case 'not_connected': return 'Not linked'
    case 'no_posts': return 'No posts in the last 30 days'
    case 'counting': return 'Still counting your new posts'
    default: return cardStatus(card) ?? 'Not available just now'
  }
}
