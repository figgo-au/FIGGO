import { describe, expect, it } from 'vitest'
import type { Post } from '@/lib/insights'
import {
  bucketLabel, bucketSummary, dayIn, hasViews, topPosts, trendTitle, viewsOf, viewsOverTime, type Bucket,
} from '@/lib/postTrends'

const SYDNEY = 'Australia/Sydney'

function post(id: string, published_at: string | null, views: number | null | undefined, state: Post['state'] = 'ready'): Post {
  return {
    post_id: id, published_at, url: null, media_type: 'image', caption: id, thumbnail: null,
    origin: 'elsewhere', state, last_updated: null,
    metrics: views === undefined ? {} : { views, likes: 1 },
  }
}

describe('dayIn', () => {
  it('gives the Sydney day, not the UTC one', () => {
    // 2 Nov 14:30 UTC is 3 Nov 01:30 in Sydney (daylight saving, UTC+11).
    expect(dayIn('2026-11-02T14:30:00Z', SYDNEY)).toBe('2026-11-03')
    expect(dayIn('2026-11-02T12:00:00Z', SYDNEY)).toBe('2026-11-02')
  })
  it('has no day for a missing or unreadable date', () => {
    expect(dayIn(null, SYDNEY)).toBeNull()
    expect(dayIn('not a date', SYDNEY)).toBeNull()
  })
})

describe('viewsOf', () => {
  it('is the views of a counted post', () => {
    expect(viewsOf(post('a', null, 120))).toBe(120)
    expect(viewsOf(post('a', null, 0))).toBe(0)
  })
  it('is unknown while counting, or when the platform sent none', () => {
    expect(viewsOf(post('a', null, 120, 'counting'))).toBeNull()
    expect(viewsOf(post('a', null, null))).toBeNull()
    expect(viewsOf(post('a', null, undefined))).toBeNull()
  })
})

describe('viewsOverTime', () => {
  const week = { from: '2026-11-02', to: '2026-11-08', time_zone: SYDNEY }

  it('goes day by day for up to 31 days, every day of the period included', () => {
    const t = viewsOverTime([], week)
    expect(t.unit).toBe('day')
    expect(t.buckets.map(b => b.start)).toEqual(
      ['2026-11-02', '2026-11-03', '2026-11-04', '2026-11-05', '2026-11-06', '2026-11-07', '2026-11-08'])
    expect(t.buckets.every(b => b.start === b.end && b.posts === 0 && b.views === null)).toBe(true)
    expect(viewsOverTime([], { ...week, from: '2026-10-09' }).unit).toBe('day')    // 31 days
  })

  it('goes week by week (Monday to Sunday) for longer periods, clipped to the period', () => {
    // Thursday 1 Oct to Monday 2 Nov: 33 days.
    const t = viewsOverTime([], { from: '2026-10-01', to: '2026-11-02', time_zone: SYDNEY })
    expect(t.unit).toBe('week')
    expect(t.buckets[0]).toMatchObject({ start: '2026-10-01', end: '2026-10-04' })     // Thu - Sun
    expect(t.buckets[1]).toMatchObject({ start: '2026-10-05', end: '2026-10-11' })     // Mon - Sun
    expect(t.buckets.at(-1)).toMatchObject({ start: '2026-11-02', end: '2026-11-02' })
    // Every day is in exactly one week.
    const days = t.buckets.reduce((n, b) => n + (Date.parse(b.end) - Date.parse(b.start)) / 86_400_000 + 1, 0)
    expect(days).toBe(33)
  })

  it('adds up the views of the counted posts of each day', () => {
    const t = viewsOverTime([
      post('a', '2026-11-03T01:00:00Z', 100),
      post('b', '2026-11-03T05:00:00Z', 50),
      post('c', '2026-11-05T01:00:00Z', 0),
    ], week)
    expect(t.buckets[1]).toMatchObject({ start: '2026-11-03', posts: 2, counting: 0, views: 150 })
    expect(t.buckets[3]).toMatchObject({ posts: 1, views: 0 })      // a real 0 stays 0
    expect(t.buckets[0]).toMatchObject({ posts: 0, views: null })   // no posts: no number, not 0
  })

  it('puts a post on its Sydney day', () => {
    const t = viewsOverTime([post('a', '2026-11-02T14:30:00Z', 10)], week)
    expect(t.buckets[1]).toMatchObject({ start: '2026-11-03', posts: 1, views: 10 })
  })

  it('leaves posts still being counted out of the views, and says how many there are', () => {
    const t = viewsOverTime([
      post('a', '2026-11-03T01:00:00Z', 100),
      post('b', '2026-11-03T02:00:00Z', 999, 'counting'),
    ], week)
    expect(t.buckets[1]).toMatchObject({ posts: 2, counting: 1, views: 100 })
    const onlyCounting = viewsOverTime([post('b', '2026-11-03T02:00:00Z', 999, 'counting')], week)
    expect(onlyCounting.buckets[1]).toMatchObject({ posts: 1, counting: 1, views: null })
  })

  it('makes the total unknown when any counted post has no views number, like the server', () => {
    const t = viewsOverTime([
      post('a', '2026-11-03T01:00:00Z', 100),
      post('b', '2026-11-03T02:00:00Z', null),
      post('c', '2026-11-03T03:00:00Z', 40),
    ], week)
    expect(t.buckets[1].views).toBeNull()
  })

  it('counts posts with no date, or outside the period, apart rather than guessing a day', () => {
    const t = viewsOverTime([post('a', null, 5), post('b', '2026-12-25T01:00:00Z', 5)], week)
    expect(t.undated).toBe(2)
    expect(t.buckets.every(b => b.posts === 0)).toBe(true)
  })

  it('has views to draw only when some bucket has a number', () => {
    expect(hasViews(viewsOverTime([], week))).toBe(false)
    expect(hasViews(viewsOverTime([post('a', '2026-11-03T01:00:00Z', 1, 'counting')], week))).toBe(false)
    expect(hasViews(viewsOverTime([post('a', '2026-11-03T01:00:00Z', 0)], week))).toBe(true)
  })
})

describe('topPosts', () => {
  it('ranks counted posts by views, most first, a tie to the newer post', () => {
    const ranked = topPosts([
      post('low', '2026-11-01T00:00:00Z', 5),
      post('old-tie', '2026-11-01T00:00:00Z', 50),
      post('new-tie', '2026-11-04T00:00:00Z', 50),
      post('high', '2026-11-02T00:00:00Z', 500),
    ])
    expect(ranked.map(p => p.post_id)).toEqual(['high', 'new-tie', 'old-tie', 'low'])
  })
  it('leaves out posts being counted or with no views number, and keeps to the limit', () => {
    const ranked = topPosts([
      post('counting', null, 9999, 'counting'), post('none', null, null),
      ...Array.from({ length: 8 }, (_, i) => post(`p${i}`, null, i)),
    ], 5)
    expect(ranked.map(p => p.post_id)).toEqual(['p7', 'p6', 'p5', 'p4', 'p3'])
  })
})

describe('words', () => {
  it('labels a day, a week, and a week across months', () => {
    expect(bucketLabel({ start: '2026-11-03', end: '2026-11-03' })).toBe('3 Nov')
    expect(bucketLabel({ start: '2026-11-02', end: '2026-11-08' })).toBe('2 – 8 Nov')
    expect(bucketLabel({ start: '2026-12-28', end: '2027-01-03' })).toBe('28 Dec – 3 Jan')
  })

  const bucket = (b: Partial<Bucket>): Bucket => ({ start: '2026-11-03', end: '2026-11-03', posts: 0, counting: 0, views: null, ...b })
  it('says what a bucket holds, or why it has no number', () => {
    expect(bucketSummary(bucket({}))).toBe('No posts')
    expect(bucketSummary(bucket({ posts: 2, views: 1500 }))).toBe('1,500 views from 2 posts')
    expect(bucketSummary(bucket({ posts: 1, views: 1 }))).toBe('1 view from 1 post')
    expect(bucketSummary(bucket({ posts: 3, counting: 1, views: 20 }))).toBe('20 views from 2 posts · 1 post still being counted')
    expect(bucketSummary(bucket({ posts: 2, counting: 2 }))).toBe('2 posts still being counted')
    expect(bucketSummary(bucket({ posts: 1 }))).toBe('Views not reported for this post')
    expect(bucketSummary(bucket({ posts: 2 }))).toBe('Views unknown: not reported for every post')
  })

  it('names the chart after the platform and the unit', () => {
    expect(trendTitle('instagram', 'week')).toBe('Instagram: views by week posted')
    expect(trendTitle('facebook', 'day')).toBe('Facebook: views by day posted')
  })
})
