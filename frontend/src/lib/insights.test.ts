import { describe, expect, it } from 'vitest'
import { ApiError } from './api'
import {
  DASH, accountHeading, accountRows, cardStatus, delayedNote, describeLoadError, formatCount,
  formatDay, formatPeriod, formatWhen, freshnessLine, groupLine, hasPosts, isPlatform, noPostsLine, nothingLinked,
  parseDashboard, parsePlatformDetail, periodLabel, postAlt, postView, postsIn, safeImage, safeLink, showsAccount, showsGroups,
  stageRows, totalRows,
  type Group, type PlatformCard, type Post,
} from './insights'

// Shaped like the server's real answer on 1 Nov (private-tools/real_card.py, read-only): the
// FIGGO Facebook Page's 3 posts, made by hand on 28 Oct and settled.
const SYDNEY = 'Australia/Sydney'
const empty: Group = { posts_ready: 0, posts_counting: 0, totals: {} }
const fbTotals = { views: 33, likes: 7, comments: 3, shares: 0, clicks: 1 }

function facebookCard(overrides: Partial<PlatformCard> = {}): PlatformCard {
  return {
    platform: 'facebook',
    state: 'ready',
    message: null,
    groups: {
      all: { posts_ready: 3, posts_counting: 0, totals: fbTotals },
      figgo: empty,
      elsewhere: { posts_ready: 3, posts_counting: 0, totals: fbTotals },
    },
    account: { scope: 'whole_account', figures: { views: 33, engagements: 12 }, up_to: '2026-10-30' },
    highlights: [],
    last_updated: '2026-11-01T06:14:38Z',
    delayed: false,
    truncated: false,
    fetched_at: '2026-11-01T09:23:57Z',
    stale_since: null,
    stale_reason: null,
    notes: [],
    ...overrides,
  }
}

describe('numbers', () => {
  it('shows unknown as a dash, never 0', () => {
    expect(formatCount(null)).toBe(DASH)
    expect(formatCount(undefined)).toBe(DASH)
    expect(formatCount(Number.NaN)).toBe(DASH)
  })

  it('shows a real zero as 0', () => {
    expect(formatCount(0)).toBe('0')
  })

  it('groups thousands the Australian way', () => {
    expect(formatCount(12345)).toBe('12,345')
  })
})

describe('dates', () => {
  it('shows a calendar day as written, in any time zone', () => {
    expect(formatDay('2026-10-30')).toBe('30 Oct')
  })

  it.each([null, '', '30/10/2026', '2026-13-40'])('has no day for %j', day => {
    expect(formatDay(day)).toBeNull()
  })

  it("shows a moment in the viewer's time zone", () => {
    expect(formatWhen('2026-11-01T09:23:57Z', SYDNEY)).toBe('1 Nov, 8:23 pm')
  })

  it('has no moment for a missing or broken time', () => {
    expect(formatWhen(null)).toBeNull()
    expect(formatWhen('soon')).toBeNull()
  })

  it('labels the period', () => {
    expect(formatPeriod({ from: '2026-10-03', to: '2026-11-01' })).toBe('3 Oct – 1 Nov')
  })

  it('says how many days a ready-made period covers, from the period itself', () => {
    expect(periodLabel({ from: '2026-11-03', to: '2026-11-09', preset: '7d' })).toBe('Last 7 days, 3 Nov – 9 Nov')
    expect(periodLabel({ from: '2026-10-03', to: '2026-11-01', preset: '30d' })).toBe('Last 30 days, 3 Oct – 1 Nov')
    expect(periodLabel({ from: 'soon', to: '2026-11-09', preset: '7d' })).toBe('')
  })

  it('labels own dates as dates, with their length (FIGG-29)', () => {
    expect(periodLabel({ from: '2026-10-01', to: '2026-10-31', preset: null })).toBe('1 Oct – 31 Oct (31 days)')
    expect(periodLabel({ from: '2026-11-09', to: '2026-11-09', preset: null })).toBe('9 Nov – 9 Nov (1 day)')
  })

  it('adds the years when the period is not all in this year', () => {
    expect(periodLabel({ from: '2025-11-20', to: '2025-11-30', preset: null, latest: '2026-11-18' }))
      .toBe('20 Nov 2025 – 30 Nov 2025 (11 days)')
    expect(formatPeriod({ from: '2025-12-20', to: '2026-01-10', latest: '2026-11-18' })).toBe('20 Dec 2025 – 10 Jan 2026')
    expect(formatPeriod({ from: '2026-10-01', to: '2026-10-31', latest: '2026-11-18' })).toBe('1 Oct – 31 Oct')
  })
})

describe('a ready card', () => {
  it('shows totals in a fixed order, with no reach', () => {
    expect(totalRows('facebook', facebookCard().groups.all)).toEqual([
      { key: 'views', label: 'Views', value: '33' },
      { key: 'likes', label: 'Reactions', value: '7' },
      { key: 'comments', label: 'Comments', value: '3' },
      { key: 'shares', label: 'Shares', value: '0' },
      { key: 'clicks', label: 'Clicks', value: '1' },
    ])
  })

  it('calls Instagram likes "Likes" and Facebook likes "Reactions"', () => {
    const group = { posts_ready: 1, posts_counting: 0, totals: { likes: 2 } }
    expect(totalRows('instagram', group).find(r => r.key === 'likes')?.label).toBe('Likes')
    expect(totalRows('facebook', group).find(r => r.key === 'likes')?.label).toBe('Reactions')
  })

  it('shows Instagram saves, not clicks', () => {
    const keys = totalRows('instagram', { posts_ready: 1, posts_counting: 0, totals: { views: 1 } }).map(r => r.key)
    expect(keys).toEqual(['views', 'likes', 'comments', 'shares', 'saves'])
  })

  it('shows an unknown total as a dash', () => {
    const group = { posts_ready: 2, posts_counting: 0, totals: { ...fbTotals, comments: null } }
    expect(totalRows('facebook', group).find(r => r.key === 'comments')?.value).toBe(DASH)
  })

  it('shows no totals for a group with nothing settled: nothing to add up is not zero', () => {
    expect(totalRows('facebook', facebookCard().groups.figgo)).toEqual([])
  })

  it('says how many posts each group counted', () => {
    expect(groupLine(facebookCard().groups.all)).toBe('3 posts counted')
    expect(groupLine({ posts_ready: 1, posts_counting: 2, totals: {} })).toBe('1 post counted · 2 posts still being counted')
    expect(groupLine(empty)).toBe('No posts in this period.')
  })

  it('shows the whole-account figures with the day they go up to', () => {
    const card = facebookCard()
    expect(accountHeading(card.account)).toBe('Whole account, up to 30 Oct')
    // With the period: which days exactly (FIGG-29).
    expect(accountHeading(card.account, { from: '2026-10-03' })).toBe('Whole account, 3 Oct – 30 Oct')
    expect(accountHeading({ ...card.account, up_to: null }, { from: '2026-10-03' })).toBe('Whole account')
    expect(accountRows('facebook', card.account)).toEqual([
      { key: 'views', label: 'Views', value: '33' },
      { key: 'engagements', label: 'Engagements', value: '12' },
    ])
  })

  it('names Instagram reach for what it is, and shows who engaged', () => {
    const account = { scope: 'whole_account' as const, figures: { reach: 3, views: 64, people_engaged: 1, engagements: 4 }, up_to: '2026-10-29' }
    expect(accountRows('instagram', account)).toEqual([
      { key: 'reach', label: 'Accounts reached', value: '3' },
      { key: 'views', label: 'Views', value: '64' },
      { key: 'people_engaged', label: 'People who engaged', value: '1' },
      { key: 'engagements', label: 'Engagements', value: '4' },
    ])
  })

  it('shows an Instagram figure the server did not send as a dash', () => {
    const account = { scope: 'whole_account' as const, figures: { reach: 3, views: 64 }, up_to: null }
    expect(accountRows('instagram', account).map(r => r.value)).toEqual(['3', '64', DASH, DASH])
  })

  it('puts the totals under Seen, Engaged and Interested', () => {
    expect(stageRows('facebook', facebookCard().groups.all).map(s => [s.label, s.rows.map(r => r.label)])).toEqual([
      ['Seen', ['Views']],
      ['Engaged', ['Reactions', 'Comments']],
      ['Interested', ['Clicks', 'Shares']],
    ])
    const ig = { posts_ready: 1, posts_counting: 0, totals: { views: 9, likes: 1, comments: 0, shares: 0, saves: 2 } }
    expect(stageRows('instagram', ig).find(s => s.key === 'interested')?.rows.map(r => [r.label, r.value]))
      .toEqual([['Saves', '2'], ['Shares', '0']])
  })

  it('has no stages for a group with nothing settled', () => {
    expect(stageRows('facebook', facebookCard().groups.figgo)).toEqual([])
  })

  it('puts every total under exactly one stage', () => {
    for (const platform of ['instagram', 'facebook'] as const) {
      const group = { posts_ready: 1, posts_counting: 0, totals: { views: 1, likes: 1, comments: 1, shares: 1, saves: 1, clicks: 1 } }
      const staged = stageRows(platform, group).flatMap(s => s.rows.map(r => r.key)).sort()
      expect(staged).toEqual(totalRows(platform, group).map(r => r.key).sort())
    }
  })

  it('says when the numbers were fetched', () => {
    expect(freshnessLine(facebookCard(), SYDNEY)).toBe('Updated 1 Nov, 8:23 pm')
    expect(cardStatus(facebookCard())).toBeNull()
    expect(showsGroups(facebookCard()) && showsAccount(facebookCard())).toBe(true)
  })
})

describe('older numbers after a failed fetch', () => {
  const stale = facebookCard({
    fetched_at: '2026-10-31T21:00:00Z',
    stale_since: '2026-10-31T21:00:00Z',
    stale_reason: "We couldn't reach our insights service just now.",
  })

  it('says why and from when, and still shows the numbers', () => {
    expect(freshnessLine(stale, SYDNEY))
      .toBe("We couldn't reach our insights service just now. Showing numbers from 1 Nov, 8:00 am.")
    expect(showsGroups(stale)).toBe(true)
  })

  it('still says they are older when the reason is missing', () => {
    expect(freshnessLine({ ...stale, stale_reason: null }, SYDNEY))
      .toBe("These numbers couldn't be updated. Showing numbers from 1 Nov, 8:00 am.")
  })
})

describe('cards without numbers', () => {
  it('says the first fetch is on its way', () => {
    const card = facebookCard({ state: 'fetching', message: "We're fetching your numbers for the first time. Check back shortly.", fetched_at: null })
    expect(cardStatus(card)).toBe(card.message)
    expect(freshnessLine(card)).toBeNull()
    expect(showsGroups(card) || showsAccount(card)).toBe(false)
  })

  it("passes on the server's reason when numbers are unavailable", () => {
    const card = facebookCard({ state: 'unavailable', message: 'Too many requests just now. These numbers will update shortly.' })
    expect(cardStatus(card)).toBe(card.message)
    expect(showsGroups(card) || showsAccount(card)).toBe(false)
  })

  it('says when no account is linked', () => {
    expect(cardStatus(facebookCard({ state: 'not_connected' }))).toBe('No Facebook account is linked yet.')
  })

  it('says when nothing was posted, and still shows the whole account', () => {
    const card = facebookCard({ state: 'no_posts' })
    expect(cardStatus(card)).toBe('No Facebook posts in this period.')
    expect(showsGroups(card)).toBe(false)
    expect(showsAccount(card)).toBe(true)
  })

  it("says how long each platform takes when every post is still being counted", () => {
    expect(cardStatus(facebookCard({ state: 'counting' })))
      .toBe('Facebook is still counting your new posts. It takes up to 24 hours to report a new post.')
    expect(cardStatus(facebookCard({ platform: 'instagram', state: 'counting' })))
      .toBe('Instagram is still counting your new posts. It takes up to 48 hours to report a new post.')
  })

  it('shows the whole account but no post totals while every post is still being counted', () => {
    const card = facebookCard({ state: 'counting' })
    expect(showsGroups(card)).toBe(false)
    expect(showsAccount(card)).toBe(true)
  })

  it('warns when some numbers may still change', () => {
    expect(delayedNote(facebookCard({ delayed: true }))).toBe('Some numbers may still change.')
    expect(delayedNote(facebookCard())).toBeNull()
  })
})

describe('the picture of a post', () => {
  it('shows only an https picture', () => {
    expect(safeImage('https://media.zernio.com/a.jpg')).toBe('https://media.zernio.com/a.jpg')
    for (const bad of ['http://x.test/a.jpg', 'javascript:alert(1)', 'data:image/png;base64,AAAA', '/a.jpg', 'not a link', '', null, undefined]) {
      expect(safeImage(bad)).toBeNull()
    }
  })

  const base: Post = { post_id: 'p', published_at: '2026-11-01T20:00:00Z', url: null, media_type: 'carousel', caption: null,
    thumbnail: null, origin: 'figgo', state: 'ready', metrics: {}, last_updated: null }

  it('describes the picture in words, with the day where the viewer is', () => {
    expect(postAlt('instagram', base, 'Australia/Sydney')).toBe('Instagram carousel from 2 Nov')
    expect(postAlt('facebook', { ...base, media_type: null, published_at: null })).toBe('Facebook post')
  })

  it('names the kind of post', () => {
    expect(postView('instagram', { ...base, media_type: 'image' }).kind).toBe('Photo')
    expect(postView('instagram', base).kind).toBe('Carousel')
    expect(postView('instagram', { ...base, media_type: null }).kind).toBe('Post')
  })

  it('gives the post view its picture, or none when the address is not safe', () => {
    expect(postView('instagram', { ...base, thumbnail: 'https://x.test/a.jpg' }).picture).toBe('https://x.test/a.jpg')
    expect(postView('instagram', { ...base, thumbnail: 'javascript:alert(1)' }).picture).toBeNull()
  })
})

describe('one post', () => {
  const post: Post = {
    post_id: 'p1',
    published_at: '2026-10-28T21:18:49Z',
    url: 'https://www.facebook.com/EXAMPLE/posts/1',
    media_type: 'image',
    caption: 'Automating a bad process just makes a bad process happen faster.',
    thumbnail: 'https://media.zernio.com/EXAMPLE.jpg',
    origin: 'elsewhere',
    state: 'ready',
    metrics: { views: 7, reach: 3, likes: 2, comments: 0, shares: 0, clicks: 0 },
    last_updated: '2026-11-01T06:14:38Z',
  }

  it('shows its own reach with its other numbers', () => {
    const view = postView('facebook', post, SYDNEY)
    expect(view.when).toBe('29 Oct, 8:18 am')
    expect(view.origin).toBe('Made elsewhere')
    expect(view.status).toBeNull()
    expect(view.rows.map(r => `${r.label} ${r.value}`))
      .toEqual(['Views 7', 'Reach 3', 'Reactions 2', 'Comments 0', 'Shares 0', 'Clicks 0'])
  })

  it('shows no numbers while it is still being counted', () => {
    const view = postView('facebook', { ...post, state: 'counting', metrics: {} })
    expect(view.status).toBe('Still being counted')
    expect(view.rows).toEqual([])
  })

  it('says so when it has no caption or date', () => {
    const view = postView('facebook', { ...post, caption: null, published_at: null })
    expect(view.caption).toBe('No caption')
    expect(view.when).toBe('Date unknown')
  })

  it('shows a missing number as a dash', () => {
    const view = postView('facebook', { ...post, metrics: { ...post.metrics, shares: null } })
    expect(view.rows.find(r => r.key === 'shares')?.value).toBe(DASH)
  })
})

const PERIOD = {
  from: '2026-10-03', to: '2026-11-01', preset: '30d', default_preset: '30d',
  earliest: '2025-11-03', latest: '2026-11-01', max_days: 90, time_zone: 'Australia/Sydney',
}

describe('loading the dashboard', () => {
  const dashboard = () => ({
    period: { ...PERIOD },
    platforms: [facebookCard({ platform: 'instagram', state: 'not_connected' }), facebookCard()],
    enquiries: { state: 'not_available', message: 'Enquiries will show here once FIGGO can record them.' },
  })

  it('accepts the server\'s answer as it is', () => {
    const body = dashboard()
    expect(parseDashboard(body)).toBe(body)
  })

  it.each([
    ['nothing', null],
    ['a web page', '<!doctype html>'],
    ['no period', { ...dashboard(), period: undefined }],
    ['a period without its limits', { ...dashboard(), period: { from: '2026-10-03', to: '2026-11-01' } }],
    ['a period with an unreadable length limit', { ...dashboard(), period: { ...PERIOD, max_days: '90' } }],
    ['an unknown platform', { ...dashboard(), platforms: [facebookCard({ platform: 'tiktok' as never })] }],
    ['a platform named like a built-in', { ...dashboard(), platforms: [facebookCard({ platform: 'toString' as never })] }],
    ['an unknown card state', { ...dashboard(), platforms: [facebookCard({ state: 'great' as never })] }],
    ['a card missing a group', { ...dashboard(), platforms: [facebookCard({ groups: { all: empty } as never })] }],
    ['no enquiries entry', { ...dashboard(), enquiries: undefined }],
    ['a card with no highlights list', { ...dashboard(), platforms: [facebookCard({ highlights: undefined as never })] }],
  ])('refuses %s rather than showing half a dashboard', (_, body) => {
    expect(() => parseDashboard(body)).toThrow('not with insights we can read')
  })

  it('says when no accounts are set up, in the server\'s words', () => {
    const problem = describeLoadError(new ApiError("Insights aren't connected to any accounts on this server yet.", 503, null))
    expect(problem).toEqual({ kind: 'not_set_up', message: "Insights aren't connected to any accounts on this server yet." })
  })

  it("says when the server can't use the period, in the server's words (FIGG-29)", () => {
    const problem = describeLoadError(new ApiError('The start date must be on or before the end date.', 400, null))
    expect(problem).toEqual({ kind: 'bad_period', message: 'The start date must be on or before the end date.' })
  })

  it('treats any other server error as the server being down', () => {
    expect(describeLoadError(new ApiError('Something went wrong on our side. Please try again.', 500, null)).kind).toBe('down')
  })

  it('says when the server is unreachable or too slow', () => {
    expect(describeLoadError(new TypeError('Failed to fetch')).message).toBe('Could not reach the server. Is the backend running?')
    expect(describeLoadError(new DOMException('timed out', 'TimeoutError')).message).toBe('The server did not answer within 45 seconds.')
  })
})

describe('the posts page', () => {
  const post = (id: string, published_at: string | null, origin: Post['origin'] = 'elsewhere'): Post => ({
    post_id: id, published_at, url: null, media_type: 'image', caption: null, thumbnail: null, origin,
    state: 'ready', metrics: { views: 1 }, last_updated: null,
  })
  const posts = [
    post('old', '2026-10-20T01:00:00Z', 'figgo'),
    post('undated', null),
    post('new', '2026-10-28T21:18:49Z'),
    post('mid', '2026-10-25T09:00:00Z', 'figgo'),
  ]

  it('lists posts newest first, undated last', () => {
    expect(postsIn(posts, 'all').map(p => p.post_id)).toEqual(['new', 'mid', 'old', 'undated'])
  })

  it('lists only the chosen group', () => {
    expect(postsIn(posts, 'figgo').map(p => p.post_id)).toEqual(['mid', 'old'])
    expect(postsIn(posts, 'elsewhere').map(p => p.post_id)).toEqual(['new', 'undated'])
  })

  it('does not reorder the list it was given', () => {
    // Its own list, out of order: the shared one may already be sorted by the tests above.
    const given = [post('a', '2026-10-01T00:00:00Z'), post('b', '2026-10-09T00:00:00Z'), post('c', '2026-10-05T00:00:00Z')]
    postsIn(given, 'all')
    expect(given.map(p => p.post_id)).toEqual(['a', 'b', 'c'])
  })

  it('says which group has no posts', () => {
    expect(noPostsLine('facebook', 'figgo')).toBe('No Facebook posts made through FIGGO in this period.')
    expect(noPostsLine('instagram', 'elsewhere')).toBe('No Instagram posts made elsewhere in this period.')
    expect(noPostsLine('facebook', 'all')).toBe('No Facebook posts in this period.')
  })

  it('offers the posts once some were found, counted or not', () => {
    expect(hasPosts(facebookCard())).toBe(true)
    expect(hasPosts(facebookCard({ state: 'counting' }))).toBe(true)
    for (const state of ['fetching', 'not_connected', 'unavailable', 'no_posts'] as const) {
      expect(hasPosts(facebookCard({ state }))).toBe(false)
    }
  })

  it('knows its platforms and nothing else', () => {
    expect(isPlatform('facebook') && isPlatform('instagram')).toBe(true)
    expect(isPlatform('tiktok') || isPlatform('toString') || isPlatform(undefined)).toBe(false)
  })

  it('links only to web addresses', () => {
    expect(safeLink('https://www.facebook.com/EXAMPLE/posts/1')).toBe('https://www.facebook.com/EXAMPLE/posts/1')
    expect(safeLink('http://instagram.com/p/x')).toBe('http://instagram.com/p/x')
    expect(safeLink('javascript:alert(1)')).toBeNull()
    expect(safeLink(' JavaScript:alert(1)')).toBeNull()
    expect(safeLink('data:text/html,<script>alert(1)</script>')).toBeNull()
    expect(safeLink('/relative/path')).toBeNull()
    expect(safeLink(null)).toBeNull()
  })

  it("gives a post's view no link when its address isn't a web address", () => {
    expect(postView('facebook', { ...post('x', null), url: 'javascript:alert(1)' }).url).toBeNull()
  })

  const detail = () => ({ ...facebookCard(), period: { ...PERIOD }, posts: [post('p1', '2026-10-28T21:18:49Z')] })

  it("accepts one platform's answer as it is", () => {
    const body = detail()
    expect(parsePlatformDetail(body, 'facebook')).toBe(body)
  })

  it.each([
    ['another platform than the one asked for', 'instagram' as const, detail()],
    ['no posts list', 'facebook' as const, { ...facebookCard(), period: { ...PERIOD } }],
    ['no period', 'facebook' as const, { ...detail(), period: undefined }],
    ['a post with an unknown origin', 'facebook' as const, { ...detail(), posts: [{ ...post('p', null), origin: 'mars' }] }],
    ['a post with no numbers object', 'facebook' as const, { ...detail(), posts: [{ ...post('p', null), metrics: null }] }],
  ])('refuses %s', (_, platform, body) => {
    expect(() => parsePlatformDetail(body, platform)).toThrow('not with insights we can read')
  })
})

describe('nothingLinked', () => {
  const dash = (...states: PlatformCard['state'][]) => ({
    period: { ...PERIOD }, enquiries: { state: 'not_available' as const, message: '' },
    platforms: states.map((state, i) => facebookCard({ state, platform: i ? 'facebook' : 'instagram' })),
  })

  it('is true only when no platform is linked at all', () => {
    expect(nothingLinked(parseDashboard(dash('not_connected', 'not_connected')))).toBe(true)
    expect(nothingLinked(parseDashboard(dash('not_connected', 'ready')))).toBe(false)
    expect(nothingLinked(parseDashboard(dash('not_connected', 'unavailable')))).toBe(false)   // linked, just not reachable
  })
})
