// The views chart and top posts on the insights dashboard (FIGGO Pro rebuild, 9 Dec 2026),
// worked out from the posts the server sends for one platform (GET /api/insights/{platform}).
// Kept apart from the screens so every rule can be tested on its own (postTrends.test.ts).
// The same rules as the rest of insights (lib/insights.ts):
// - One platform at a time: nothing is added up across platforms.
// - Only posts the platform has finished counting ("ready") have numbers; a post still being
//   counted is said to be, never shown as 0.
// - A total is unknown ("—") when any counted post in it has no number, exactly like the
//   server's totals (backend/insights/summary.py, _totals).

import { PLATFORM_LABEL, type Platform, type Post } from '@/lib/insights'
import type { Period } from '@/lib/period'

export type Unit = 'day' | 'week'

export type Bucket = {
  start: string            // first day, "2026-11-03" (Sydney day; clipped to the period)
  end: string              // last day, both included
  posts: number            // posts published in it, counted or not
  counting: number         // of which still being counted
  views: number | null     // views of its counted posts; null: unknown or nothing counted yet
}

export type Trend = { unit: Unit; buckets: Bucket[]; undated: number }

// Up to a month is shown day by day; longer periods week by week (Monday to Sunday), so a
// 90-day period is 13 or 14 bars rather than 90.
export const DAILY_UP_TO_DAYS = 31

const DAY_MS = 86_400_000
const toTime = (day: string) => Date.parse(`${day}T00:00:00Z`)
const toDay = (time: number) => new Date(time).toISOString().slice(0, 10)

// The calendar day a moment falls on in the period's time zone ("2026-11-03").
export function dayIn(iso: string | null, timeZone: string): string | null {
  if (!iso) return null
  const moment = new Date(iso)
  if (Number.isNaN(moment.getTime())) return null
  // en-CA writes dates as YYYY-MM-DD.
  return new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' }).format(moment)
}

// A post's views, or null when it has none to show (still counting, or not reported).
export function viewsOf(post: Post): number | null {
  if (post.state !== 'ready') return null
  const v = post.metrics.views
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}

function emptyBuckets(period: Pick<Period, 'from' | 'to'>): { unit: Unit; buckets: Bucket[] } {
  const from = toTime(period.from), to = toTime(period.to)
  const days = Math.round((to - from) / DAY_MS) + 1
  const unit: Unit = days <= DAILY_UP_TO_DAYS ? 'day' : 'week'
  const buckets: Bucket[] = []
  let start = from
  while (start <= to) {
    let end = start
    if (unit === 'week') {
      const weekday = (new Date(start).getUTCDay() + 6) % 7          // Monday 0 ... Sunday 6
      end = Math.min(start + (6 - weekday) * DAY_MS, to)
    }
    buckets.push({ start: toDay(start), end: toDay(end), posts: 0, counting: 0, views: null })
    start = end + DAY_MS
  }
  return { unit, buckets }
}

// Views of the posts published each day or week of the period, for one platform. A post's
// views are all the views it has had so far, credited to the day it went up: the chart shows
// how the posts of each day or week did, not when people watched.
export function viewsOverTime(posts: Post[], period: Pick<Period, 'from' | 'to' | 'time_zone'>): Trend {
  const { unit, buckets } = emptyBuckets(period)
  const known: (number[] | null)[] = buckets.map(() => [])
  let undated = 0
  for (const post of posts) {
    const day = dayIn(post.published_at, period.time_zone)
    const i = day ? buckets.findIndex(b => b.start <= day && day <= b.end) : -1
    if (i < 0) { undated += 1; continue }
    const bucket = buckets[i]
    bucket.posts += 1
    if (post.state === 'counting') { bucket.counting += 1; continue }
    const v = viewsOf(post), sofar = known[i]
    // One counted post with no number makes the total unknown, never a smaller total.
    known[i] = v === null || sofar === null ? null : [...sofar, v]
  }
  buckets.forEach((bucket, i) => {
    const values = known[i]
    bucket.views = values && values.length ? values.reduce((a, b) => a + b, 0) : null
  })
  return { unit, buckets, undated }
}

// Whether there is anything to draw: at least one bucket with a known number of views.
export const hasViews = (trend: Trend) => trend.buckets.some(b => b.views !== null)

// The posts with the most views, most first; a tie goes to the newer post. Only counted
// posts with a views number are ranked.
export function topPosts(posts: Post[], limit = 5): Post[] {
  const time = (p: Post) => (p.published_at ? Date.parse(p.published_at) || 0 : 0)
  return posts
    .filter(p => viewsOf(p) !== null)
    .sort((a, b) => (viewsOf(b)! - viewsOf(a)!) || time(b) - time(a))
    .slice(0, limit)
}

// Words for one bucket: "3 Nov" for a day, "3 – 9 Nov" for a week (or "29 Dec – 4 Jan").
export function bucketLabel(bucket: Pick<Bucket, 'start' | 'end'>): string {
  const fmt = (day: string, month: boolean) => new Date(`${day}T00:00:00Z`).toLocaleDateString('en-AU',
    { day: 'numeric', timeZone: 'UTC', ...(month && { month: 'short' }) })
  if (bucket.start === bucket.end) return fmt(bucket.start, true)
  const sameMonth = bucket.start.slice(0, 7) === bucket.end.slice(0, 7)
  return `${fmt(bucket.start, !sameMonth)} – ${fmt(bucket.end, true)}`
}

// What a bucket says when hovered, focused or read out: the figure, or why there isn't one.
export function bucketSummary(bucket: Bucket): string {
  const n = (count: number, one: string, many: string) => `${count.toLocaleString('en-AU')} ${count === 1 ? one : many}`
  if (!bucket.posts) return 'No posts'
  const counted = bucket.posts - bucket.counting
  const parts: string[] = []
  if (bucket.views !== null) parts.push(`${n(bucket.views, 'view', 'views')} from ${n(counted, 'post', 'posts')}`)
  else if (counted) parts.push(counted === 1 ? 'Views not reported for this post' : 'Views unknown: not reported for every post')
  if (bucket.counting) parts.push(`${n(bucket.counting, 'post', 'posts')} still being counted`)
  return parts.join(' · ')
}

// The chart's title words, per platform and unit.
export function trendTitle(platform: Platform, unit: Unit): string {
  return `${PLATFORM_LABEL[platform]}: views by ${unit} posted`
}
