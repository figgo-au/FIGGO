// What the insights screens show (FIGG-25), kept apart from the screens so every rule can be
// tested on its own (insights.test.ts). The data comes from GET /api/insights and
// /api/insights/{platform}; its format is written down in backend/insights/schema.py, and the
// types below must match it. The rules that matter most:
// - Unknown is "—", never 0.
// - Each platform is its own card; nothing is added up across platforms.
// - A post still inside the platform's reporting delay shows "still being counted", no numbers.
// - Older numbers always say when they were fetched and why they couldn't be updated.

export type Platform = 'instagram' | 'facebook'
export type CardState = 'fetching' | 'not_connected' | 'unavailable' | 'no_posts' | 'counting' | 'ready'
export type GroupName = 'all' | 'figgo' | 'elsewhere'
export type Counts = Record<string, number | null>

export type Group = { posts_ready: number; posts_counting: number; totals: Counts }

export type Account = { scope: 'whole_account'; figures: Counts; up_to: string | null }

export type Post = {
  post_id: string
  published_at: string | null
  url: string | null
  media_type: string | null
  caption: string | null
  origin: 'figgo' | 'elsewhere'
  state: 'counting' | 'ready'
  metrics: Counts
  last_updated: string | null
}

export type PlatformCard = {
  platform: Platform
  state: CardState
  message: string | null
  groups: Record<GroupName, Group>
  account: Account
  last_updated: string | null
  delayed: boolean
  truncated: boolean
  fetched_at: string | null
  stale_since: string | null
  stale_reason: string | null
  notes: string[]
}

export type PlatformDetail = PlatformCard & { posts: Post[] }

export type Dashboard = {
  period: { from: string; to: string }
  platforms: PlatformCard[]
  enquiries: { state: 'not_available'; message: string }
}

export const PLATFORM_LABEL: Record<Platform, string> = { instagram: 'Instagram', facebook: 'Facebook' }

// How long each platform takes to report a new post (backend: performance.REPORTING_DELAY).
export const REPORTING_HOURS: Record<Platform, number> = { instagram: 48, facebook: 24 }

export const GROUPS: GroupName[] = ['all', 'figgo', 'elsewhere']
export const GROUP_LABEL: Record<GroupName, string> = {
  all: 'All posts',
  figgo: 'Made through FIGGO',
  elsewhere: 'Made elsewhere',
}

// Per-post numbers in the order they are shown (backend: performance.METRICS). Totals leave
// out reach: the same person reached by three posts would be counted three times.
const POST_METRICS: Record<Platform, string[]> = {
  instagram: ['views', 'reach', 'likes', 'comments', 'shares', 'saves'],
  facebook: ['views', 'reach', 'likes', 'comments', 'shares', 'clicks'],
}
const ACCOUNT_METRICS: Record<Platform, string[]> = {
  instagram: ['reach', 'views'],
  facebook: ['views', 'engagements'],
}

const LABEL: Record<string, string> = {
  views: 'Views',
  reach: 'Reach',
  likes: 'Likes',
  comments: 'Comments',
  shares: 'Shares',
  saves: 'Saves',
  clicks: 'Clicks',
  engagements: 'Engagements',
}
// Facebook's "likes" from Zernio count every reaction (checked 1 Nov: 1 like and 1 "haha"
// came back as 2), so they are called what Facebook calls them.
const PLATFORM_LABELS: Record<Platform, Record<string, string>> = {
  instagram: {},
  facebook: { likes: 'Reactions' },
}
const ACCOUNT_LABELS: Record<Platform, Record<string, string>> = {
  instagram: { reach: 'Accounts reached' },
  facebook: {},
}

export type Row = { key: string; label: string; value: string }

export const DASH = '—'

export function formatCount(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return DASH
  return value.toLocaleString('en-AU')
}

// A calendar day from the server ("2026-10-30"). It is a date, not a moment, so it is shown
// as written, whatever the viewer's time zone.
export function formatDay(day: string | null | undefined): string | null {
  if (!day || !/^\d{4}-\d{2}-\d{2}$/.test(day)) return null
  const parsed = new Date(`${day}T00:00:00Z`)
  if (Number.isNaN(parsed.getTime())) return null
  return parsed.toLocaleDateString('en-AU', { day: 'numeric', month: 'short', timeZone: 'UTC' })
}

// A moment from the server ("2026-11-01T08:48:25Z"), in the viewer's time zone unless one is
// given (the tests give one, so they pass anywhere).
export function formatWhen(iso: string | null | undefined, timeZone?: string): string | null {
  if (!iso) return null
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) return null
  return parsed.toLocaleString('en-AU', {
    day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone,
  })
}

export function formatPeriod(period: Dashboard['period']): string {
  const from = formatDay(period.from)
  const to = formatDay(period.to)
  return from && to ? `${from} – ${to}` : ''
}

function rows(keys: string[], counts: Counts, labels: Record<string, string>): Row[] {
  return keys.map(key => ({ key, label: labels[key] ?? LABEL[key] ?? key, value: formatCount(counts[key]) }))
}

// A group's totals. None while no post in the group has settled: there is nothing to add up
// yet, which is not the same as zero.
export function totalRows(platform: Platform, group: Group): Row[] {
  if (!Object.keys(group.totals).length) return []
  const keys = POST_METRICS[platform].filter(key => key !== 'reach')
  return rows(keys, group.totals, PLATFORM_LABELS[platform])
}

export function accountRows(platform: Platform, account: Account): Row[] {
  return rows(ACCOUNT_METRICS[platform], account.figures, { ...PLATFORM_LABELS[platform], ...ACCOUNT_LABELS[platform] })
}

// Whole-account figures cover only days the platform has finished counting, so they say up to when.
export function accountHeading(account: Account): string {
  const upTo = formatDay(account.up_to)
  return upTo ? `Whole account, up to ${upTo}` : 'Whole account'
}

const plural = (n: number, one: string, many: string) => `${n.toLocaleString('en-AU')} ${n === 1 ? one : many}`

export function groupLine(group: Group): string {
  if (!group.posts_ready && !group.posts_counting) return 'No posts in this period.'
  const parts = []
  if (group.posts_ready) parts.push(plural(group.posts_ready, 'post counted', 'posts counted'))
  if (group.posts_counting) parts.push(`${plural(group.posts_counting, 'post', 'posts')} still being counted`)
  return parts.join(' · ')
}

// What the card says instead of numbers, or null when it has numbers to show.
export function cardStatus(card: PlatformCard): string | null {
  const name = PLATFORM_LABEL[card.platform]
  switch (card.state) {
    case 'fetching':
    case 'unavailable':
      return card.message ?? 'These numbers are not available just now.'
    case 'not_connected':
      return `No ${name} account is linked yet.`
    case 'no_posts':
      return `No ${name} posts in this period.`
    case 'counting':
      return `${name} is still counting your new posts. It takes up to ${REPORTING_HOURS[card.platform]} hours to report a new post.`
    case 'ready':
      return null
  }
}

export const showsGroups = (card: PlatformCard) => card.state === 'ready'

// Whole-account figures stand apart from the period's posts, so they show even when every
// post is still being counted or none was published.
export const showsAccount = (card: PlatformCard) =>
  card.state === 'ready' || card.state === 'counting' || card.state === 'no_posts'

// When these numbers were fetched, and, when they are older because the latest fetch failed, why.
export function freshnessLine(card: PlatformCard, timeZone?: string): string | null {
  if (card.stale_since) {
    const when = formatWhen(card.stale_since, timeZone)
    const reason = card.stale_reason ?? "These numbers couldn't be updated."
    return when ? `${reason} Showing numbers from ${when}.` : reason
  }
  const when = formatWhen(card.fetched_at, timeZone)
  return when ? `Updated ${when}` : null
}

export const delayedNote = (card: PlatformCard) => (card.delayed ? 'Some numbers may still change.' : null)

export type PostView = {
  id: string
  when: string
  caption: string
  origin: string
  status: string | null
  rows: Row[]
  url: string | null
}

export function postView(platform: Platform, post: Post, timeZone?: string): PostView {
  const counting = post.state === 'counting'
  return {
    id: post.post_id,
    when: formatWhen(post.published_at, timeZone) ?? 'Date unknown',
    caption: post.caption ?? 'No caption',
    origin: GROUP_LABEL[post.origin],
    status: counting ? 'Still being counted' : null,
    rows: counting ? [] : rows(POST_METRICS[platform], post.metrics, PLATFORM_LABELS[platform]),
    url: post.url,
  }
}
