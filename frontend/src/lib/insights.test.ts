import { describe, expect, it } from 'vitest'
import { ApiError } from './api'
import {
  DASH, accountHeading, accountRows, cardStatus, delayedNote, describeLoadError, formatCount,
  formatDay, formatPeriod, formatWhen, freshnessLine, groupLine, parseDashboard, postView,
  showsAccount, showsGroups, totalRows,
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
    expect(accountRows('facebook', card.account)).toEqual([
      { key: 'views', label: 'Views', value: '33' },
      { key: 'engagements', label: 'Engagements', value: '12' },
    ])
  })

  it('names Instagram reach for what it is', () => {
    const account = { scope: 'whole_account' as const, figures: { reach: 3, views: 64 }, up_to: '2026-10-29' }
    expect(accountRows('instagram', account).map(r => r.label)).toEqual(['Accounts reached', 'Views'])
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

describe('one post', () => {
  const post: Post = {
    post_id: 'p1',
    published_at: '2026-10-28T21:18:49Z',
    url: 'https://www.facebook.com/EXAMPLE/posts/1',
    media_type: 'image',
    caption: 'Automating a bad process just makes a bad process happen faster.',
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

describe('loading the dashboard', () => {
  const dashboard = () => ({
    period: { from: '2026-10-03', to: '2026-11-01' },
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
    ['an unknown platform', { ...dashboard(), platforms: [facebookCard({ platform: 'tiktok' as never })] }],
    ['a platform named like a built-in', { ...dashboard(), platforms: [facebookCard({ platform: 'toString' as never })] }],
    ['an unknown card state', { ...dashboard(), platforms: [facebookCard({ state: 'great' as never })] }],
    ['a card missing a group', { ...dashboard(), platforms: [facebookCard({ groups: { all: empty } as never })] }],
    ['no enquiries entry', { ...dashboard(), enquiries: undefined }],
  ])('refuses %s rather than showing half a dashboard', (_, body) => {
    expect(() => parseDashboard(body)).toThrow('not with insights we can read')
  })

  it('says when no accounts are set up, in the server\'s words', () => {
    const problem = describeLoadError(new ApiError("Insights aren't connected to any accounts on this server yet.", 503, null))
    expect(problem).toEqual({ kind: 'not_set_up', message: "Insights aren't connected to any accounts on this server yet." })
  })

  it('treats any other server error as the server being down', () => {
    expect(describeLoadError(new ApiError('Something went wrong on our side. Please try again.', 500, null)).kind).toBe('down')
  })

  it('says when the server is unreachable or too slow', () => {
    expect(describeLoadError(new TypeError('Failed to fetch')).message).toBe('Could not reach the server. Is the backend running?')
    expect(describeLoadError(new DOMException('timed out', 'TimeoutError')).message).toBe('The server did not answer within 45 seconds.')
  })
})
