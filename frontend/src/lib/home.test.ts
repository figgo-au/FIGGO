import { describe, expect, it } from 'vitest'
import {
  attentionLine, dayLabel, greeting, listingsNote, platformLine, postCounts, problemLine,
  publishedNote, recentPosts, waitingPosts,
} from './home'
import type { Group, PlatformCard } from './insights'
import type { Post, Publication } from './posts'

const pub = (over: Partial<Publication> = {}): Publication =>
  ({ platform: 'instagram', status: 'published', url: null, error: null, practice: false, ...over })

const post = (id: string, status: Post['status'], created_at = '2026-12-01T00:00:00Z', publications: Publication[] = []): Post => ({
  id, product_id: 'x', caption: id, status, approved_at: null, created_at, practice: false, publications,
  media: { kind: 'photo', id: 'ph', type: 'image', url: '/m' },
})

const empty: Group = { posts_ready: 0, posts_counting: 0, totals: {} }
const card = (over: Partial<PlatformCard> = {}): PlatformCard => ({
  platform: 'instagram', state: 'ready', message: null,
  groups: { all: { posts_ready: 5, posts_counting: 0, totals: { views: 1234 } }, figgo: empty, elsewhere: empty },
  account: { scope: 'whole_account', figures: {}, up_to: null },
  highlights: [], last_updated: null, delayed: false, truncated: false, fetched_at: null,
  stale_since: null, stale_reason: null, notes: [], ...over,
})

describe('greeting and day', () => {
  it('greets by the time in Sydney, not the viewer’s clock', () => {
    // Sydney is UTC+11 in December.
    expect(greeting(new Date('2026-12-08T20:30:00Z'))).toBe('Good morning')     // 7:30 am
    expect(greeting(new Date('2026-12-09T00:59:00Z'))).toBe('Good morning')     // 11:59 am
    expect(greeting(new Date('2026-12-09T01:00:00Z'))).toBe('Good afternoon')   // noon
    expect(greeting(new Date('2026-12-09T06:00:00Z'))).toBe('Good evening')     // 5 pm
    expect(greeting(new Date('2026-12-09T12:30:00Z'))).toBe('Good evening')     // 11:30 pm
    expect(greeting(new Date('2026-12-09T13:30:00Z'))).toBe('Good morning')     // 12:30 am
  })
  it('names the Sydney day', () => {
    expect(dayLabel(new Date('2026-12-08T20:30:00Z'))).toBe('Wednesday 9 December')
  })
})

describe('postCounts', () => {
  it('counts what needs the owner and what went wrong', () => {
    const c = postCounts([post('a', 'draft'), post('b', 'draft'), post('c', 'approved'),
      post('d', 'failed'), post('e', 'partial', undefined, [pub()]), post('f', 'publishing')])
    expect(c).toMatchObject({ toCheck: 2, toPublish: 1, problems: 2 })
  })
  it('counts a post as published only when a platform really posted it; practice apart', () => {
    const c = postCounts([
      post('real', 'published', undefined, [pub({ practice: false })]),
      post('practice', 'published', undefined, [pub({ practice: true })]),
      post('partial-real', 'partial', undefined, [pub(), pub({ platform: 'facebook', status: 'failed' })]),
      post('nothing-yet', 'publishing'),
    ])
    expect(c).toMatchObject({ published: 2, practice: 1 })
  })
  it('is all zero with no posts', () => {
    expect(postCounts([])).toEqual({ toCheck: 0, toPublish: 0, problems: 0, published: 0, practice: 0 })
  })
})

describe('the lists', () => {
  const posts = [
    post('old-draft', 'draft', '2026-11-01T00:00:00Z'),
    post('new-draft', 'draft', '2026-12-05T00:00:00Z'),
    post('approved', 'approved', '2026-12-03T00:00:00Z'),
    post('sent', 'published', '2026-12-04T00:00:00Z', [pub()]),
    post('failed', 'failed', '2026-12-06T00:00:00Z'),
  ]
  it('lists waiting posts newest first, up to the limit', () => {
    expect(waitingPosts(posts).map(p => p.id)).toEqual(['new-draft', 'approved', 'old-draft'])
    expect(waitingPosts(posts, 1).map(p => p.id)).toEqual(['new-draft'])
  })
  it('lists sent posts newest first, failures included', () => {
    expect(recentPosts(posts).map(p => p.id)).toEqual(['failed', 'sent'])
  })
})

describe('words', () => {
  it('says what needs the owner, or nothing', () => {
    expect(attentionLine({ toCheck: 0, toPublish: 0 })).toBeNull()
    expect(attentionLine({ toCheck: 1, toPublish: 0 })).toBe('1 post to check and approve.')
    expect(attentionLine({ toCheck: 2, toPublish: 1 })).toBe('2 posts to check and approve, and 1 approved post to publish.')
    expect(attentionLine({ toCheck: 0, toPublish: 3 })).toBe('3 approved posts to publish.')
  })
  it('says how many posts had a problem', () => {
    expect(problemLine(0)).toBeNull()
    expect(problemLine(1)).toBe("1 post didn't publish everywhere.")
    expect(problemLine(2)).toBe("2 posts didn't publish everywhere.")
  })
  it('notes listings without a write-up', () => {
    expect(listingsNote([])).toBe('Add what you sell to start')
    expect(listingsNote([{ ai_description: 'x' }])).toBe('All have a write-up')
    expect(listingsNote([{ ai_description: 'x' }, { ai_description: null }, {}])).toBe('2 without a write-up')
  })
  it('keeps practice posts apart from real ones', () => {
    expect(publishedNote({ practice: 0 })).toBe('Posts that reached Instagram or Facebook')
    expect(publishedNote({ practice: 1 })).toBe('Plus 1 practice post: nothing was really posted')
  })
})

describe('platformLine', () => {
  it('shows the counted posts’ views when ready', () => {
    expect(platformLine(card())).toEqual({ platform: 'instagram', name: 'Instagram', views: '1,234', detail: '5 posts counted' })
    const counting = card({ groups: { all: { posts_ready: 1, posts_counting: 2, totals: { views: 9 } }, figgo: empty, elsewhere: empty } })
    expect(platformLine(counting).detail).toBe('1 post counted, 2 still being counted')
  })
  it('shows — when a counted post had no views number', () => {
    expect(platformLine(card({ groups: { all: { posts_ready: 2, posts_counting: 0, totals: { views: null } }, figgo: empty, elsewhere: empty } })).views).toBe('—')
  })
  it('shows — and the reason, never 0, when there is no number', () => {
    expect(platformLine(card({ state: 'not_connected', platform: 'facebook' }))).toMatchObject({ name: 'Facebook', views: '—', detail: 'Not linked' })
    expect(platformLine(card({ state: 'no_posts' }))).toMatchObject({ views: '—', detail: 'No posts in the last 30 days' })
    expect(platformLine(card({ state: 'counting' }))).toMatchObject({ views: '—', detail: 'Still counting your new posts' })
    expect(platformLine(card({ state: 'unavailable', message: 'Instagram is busy.' }))).toMatchObject({ views: '—', detail: 'Instagram is busy.' })
  })
})
