// What the insights screens show (FIGG-25), kept apart from the screens so every rule can be
// tested on its own (insights.test.ts). The data comes from GET /api/insights and
// /api/insights/{platform}; its format is written down in backend/insights/schema.py, and the
// types below must match it. The rules that matter most:
// - Unknown is "—", never 0.
// - Each platform is its own card; nothing is added up across platforms.
// - A post still inside the platform's reporting delay shows "still being counted", no numbers.
// - Older numbers always say when they were fetched and why they couldn't be updated.

import { ApiError, api } from '@/lib/api'
import type { Period } from '@/lib/period'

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
  thumbnail: string | null   // the post's picture; links from the platforms expire after 2-3 days
  origin: 'figgo' | 'elsewhere'
  state: 'counting' | 'ready'
  metrics: Counts
  last_updated: string | null
}

// "What's working" (backend: insights/highlights.py). Facts only; lib/highlights.ts words them.
export type HighlightKind = 'best_post' | 'post_types' | 'origins'
export type Side = { name: string; posts: number; usual: number | null }
export type Highlight = {
  kind: HighlightKind
  enough: boolean
  needed: number
  post: Post | null
  best: number | null
  usual: number | null
  times: number | null
  sides: Side[]
  winner: string | null
}

export type PlatformCard = {
  platform: Platform
  state: CardState
  message: string | null
  groups: Record<GroupName, Group>
  account: Account
  highlights: Highlight[]
  last_updated: string | null
  delayed: boolean
  truncated: boolean
  fetched_at: string | null
  stale_since: string | null
  stale_reason: string | null
  notes: string[]
}

export type PlatformDetail = PlatformCard & { period: Period; posts: Post[] }

export type Dashboard = {
  period: Period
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
  instagram: ['reach', 'views', 'people_engaged', 'engagements'],
  facebook: ['views', 'engagements'],
}

// How close each number is to a customer getting in touch (Kalam, 9 Nov). Enquired is the
// last stage; enquiries are one entry for the whole page, not on each card (Kalam, 29 Oct).
export type StageKey = 'seen' | 'engaged' | 'interested'
const STAGES: { key: StageKey; label: string; metrics: string[] }[] = [
  { key: 'seen', label: 'Seen', metrics: ['views'] },
  { key: 'engaged', label: 'Engaged', metrics: ['likes', 'comments'] },
  { key: 'interested', label: 'Interested', metrics: ['saves', 'clicks', 'shares'] },
]

const LABEL: Record<string, string> = {
  views: 'Views',
  reach: 'Reach',
  likes: 'Likes',
  comments: 'Comments',
  shares: 'Shares',
  saves: 'Saves',
  clicks: 'Clicks',
  engagements: 'Engagements',
  people_engaged: 'People who engaged',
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
// as written, whatever the viewer's time zone. With the year when asked ("30 Oct 2025").
export function formatDay(day: string | null | undefined, withYear = false): string | null {
  if (!day || !/^\d{4}-\d{2}-\d{2}$/.test(day)) return null
  const parsed = new Date(`${day}T00:00:00Z`)
  if (Number.isNaN(parsed.getTime())) return null
  return parsed.toLocaleDateString('en-AU', { day: 'numeric', month: 'short', timeZone: 'UTC', ...(withYear && { year: 'numeric' }) })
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

type PeriodDays = Pick<Period, 'from' | 'to'> & Partial<Pick<Period, 'preset' | 'latest'>>

// "3 Oct – 1 Nov". With years when the period isn't all in this year (`latest` is today), so
// own dates from last November can't be read as this November's.
export function formatPeriod(period: PeriodDays): string {
  const thisYear = (period.latest ?? period.to).slice(0, 4)
  const withYear = period.from.slice(0, 4) !== thisYear || period.to.slice(0, 4) !== thisYear
  const from = formatDay(period.from, withYear)
  const to = formatDay(period.to, withYear)
  return from && to ? `${from} – ${to}` : ''
}

// "Last 30 days, 20 Oct – 18 Nov" for a ready-made period; "1 Oct – 31 Oct (31 days)" for
// own dates. The length comes from the period itself, so the page can never say a different
// number of days from the one the numbers cover.
export function periodLabel(period: PeriodDays): string {
  const dates = formatPeriod(period)
  if (!dates) return ''
  const days = Math.round((Date.parse(`${period.to}T00:00:00Z`) - Date.parse(`${period.from}T00:00:00Z`)) / 86_400_000) + 1
  return period.preset ? `Last ${plural(days, 'day', 'days')}, ${dates}` : `${dates} (${plural(days, 'day', 'days')})`
}

// A moment's calendar day ("2 Nov"), in the viewer's time zone unless one is given.
export function formatDate(iso: string | null | undefined, timeZone?: string): string | null {
  if (!iso) return null
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) return null
  return parsed.toLocaleDateString('en-AU', { day: 'numeric', month: 'short', timeZone })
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

// The same totals, under the stage each belongs to. A stage with none of this platform's
// numbers is left out (Facebook has no saves, Instagram no clicks).
export type Stage = { key: StageKey; label: string; rows: Row[] }

export function stageRows(platform: Platform, group: Group): Stage[] {
  const all = totalRows(platform, group)
  // Within a stage, in the stage's own order: the stronger sign of interest first.
  return STAGES
    .map(stage => ({
      key: stage.key, label: stage.label,
      rows: stage.metrics.flatMap(key => all.filter(row => row.key === key)),
    }))
    .filter(stage => stage.rows.length > 0)
}

export function accountRows(platform: Platform, account: Account): Row[] {
  return rows(ACCOUNT_METRICS[platform], account.figures, { ...PLATFORM_LABELS[platform], ...ACCOUNT_LABELS[platform] })
}

// Whole-account figures cover only days the platform has finished counting, so they say
// which days: from the period's first day up to the last counted one.
export function accountHeading(account: Account, period?: Pick<Period, 'from'>): string {
  const upTo = formatDay(account.up_to)
  if (!upTo) return 'Whole account'
  const from = period && formatDay(period.from)
  return from ? `Whole account, ${from} – ${upTo}` : `Whole account, up to ${upTo}`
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

// The business has linked no account at all: the dashboard says how, instead of empty cards.
export const nothingLinked = (dashboard: Dashboard) =>
  dashboard.platforms.every(card => card.state === 'not_connected')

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

// What each platform calls its kinds of post, singular and plural.
const KIND_NAMES: Record<string, [string, string]> = {
  image: ['photo', 'photos'],
  carousel: ['carousel', 'carousels'],
  video: ['video', 'videos'],
  reel: ['reel', 'reels'],
  text: ['text post', 'text posts'],
}

export function kindName(kind: string | null | undefined, many = false): string {
  if (!kind) return many ? 'posts' : 'post'
  const known = KIND_NAMES[kind]
  if (known) return known[many ? 1 : 0]
  return many ? `${kind} posts` : `${kind} post`
}

const capitalise = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

export type PostView = {
  id: string
  when: string
  kind: string
  picture: string | null
  alt: string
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
    kind: capitalise(kindName(post.media_type)),
    picture: safeImage(post.thumbnail),
    alt: postAlt(platform, post, timeZone),
    caption: post.caption ?? 'No caption',
    origin: GROUP_LABEL[post.origin],
    status: counting ? 'Still being counted' : null,
    rows: counting ? [] : rows(POST_METRICS[platform], post.metrics, PLATFORM_LABELS[platform]),
    url: safeLink(post.url),
  }
}

// A post's address comes from the platform through Zernio, so it is not trusted: only a web
// address becomes a link. Anything else ("javascript:...", which would run when clicked)
// gets no link at all.
export function safeLink(url: string | null): string | null {
  if (!url) return null
  try {
    const parsed = new URL(url)
    return parsed.protocol === 'https:' || parsed.protocol === 'http:' ? parsed.href : null
  } catch {
    return null
  }
}

// The post's picture comes from the platform through Zernio, so it is not trusted either:
// only an https address is shown.
export function safeImage(url: string | null | undefined): string | null {
  if (!url) return null
  try {
    const parsed = new URL(url)
    return parsed.protocol === 'https:' ? parsed.href : null
  } catch {
    return null
  }
}

// Words for the picture, for screen readers: "Instagram photo from 2 Nov".
export function postAlt(platform: Platform, post: Post, timeZone?: string): string {
  const day = formatDate(post.published_at, timeZone)
  return `${PLATFORM_LABEL[platform]} ${kindName(post.media_type)}${day ? ` from ${day}` : ''}`
}

export const isPlatform = (value: string | undefined): value is Platform =>
  value !== undefined && Object.hasOwn(PLATFORM_LABEL, value)

// The posts in one group, newest first; a post with no date goes last.
export function postsIn(posts: Post[], group: GroupName): Post[] {
  const time = (p: Post) => (p.published_at ? new Date(p.published_at).getTime() : Number.NaN)
  return posts
    .filter(p => group === 'all' || p.origin === group)
    .sort((a, b) => {
      const ta = time(a), tb = time(b)
      if (Number.isNaN(ta)) return Number.isNaN(tb) ? 0 : 1
      return Number.isNaN(tb) ? -1 : tb - ta
    })
}

export function noPostsLine(platform: Platform, group: GroupName): string {
  const name = PLATFORM_LABEL[platform]
  if (group === 'figgo') return `No ${name} posts made through FIGGO in this period.`
  if (group === 'elsewhere') return `No ${name} posts made elsewhere in this period.`
  return `No ${name} posts in this period.`
}

// A card has posts to list once some were found, counted or not.
export const hasPosts = (card: PlatformCard) => card.state === 'ready' || card.state === 'counting'

// --- Loading ------------------------------------------------------------------------------

// The first load asks Zernio for both platforms and can take several seconds; the server
// gives up on Zernio itself, so this only catches a server that never answers.
const TIMEOUT_MS = 45_000

const CARD_STATES: CardState[] = ['fetching', 'not_connected', 'unavailable', 'no_posts', 'counting', 'ready']

// Check the shape rather than trusting it: a wrong server or a proxy can answer 200 too, and
// a card the screen can't read must fail loudly, not show half its numbers.
const UNREADABLE = 'The server answered, but not with insights we can read.'

// The period and its limits: the picker relies on every one of them.
function isPeriod(p: Partial<Period> | null | undefined): p is Period {
  return !!p && typeof p === 'object'
    && [p.from, p.to, p.earliest, p.latest, p.time_zone].every(v => typeof v === 'string')
    && typeof p.max_days === 'number' && (p.preset === null || typeof p.preset === 'string')
    && typeof p.default_preset === 'string'
}

function isCard(c: Partial<PlatformCard> | null | undefined): c is PlatformCard {
  return !!c && typeof c === 'object' && isPlatform(c.platform) && CARD_STATES.includes(c.state as CardState)
    && GROUPS.every(g => !!c.groups?.[g]) && !!c.account && Array.isArray(c.notes)
    && Array.isArray(c.highlights)
}

export function parseDashboard(body: unknown): Dashboard {
  const d = body as Partial<Dashboard> | null
  const ok = !!d && typeof d === 'object'
    && isPeriod(d.period)
    && Array.isArray(d.platforms) && d.platforms.every(isCard)
    && typeof d.enquiries?.message === 'string'
  if (!ok) throw new Error(UNREADABLE)
  return d as Dashboard
}

// One platform's card and posts; it must be the platform asked for.
export function parsePlatformDetail(body: unknown, platform: Platform): PlatformDetail {
  const d = body as Partial<PlatformDetail> | null
  const posts = d?.posts
  const ok = isPeriod(d?.period) && isCard(d) && d.platform === platform && Array.isArray(posts)
    && posts.every(p => !!p && typeof p.post_id === 'string' && (p.origin === 'figgo' || p.origin === 'elsewhere')
      && (p.state === 'counting' || p.state === 'ready') && !!p.metrics && typeof p.metrics === 'object')
  if (!ok) throw new Error(UNREADABLE)
  return d as PlatformDetail
}

function withTimeout(signal?: AbortSignal): AbortSignal {
  const timeout = AbortSignal.timeout(TIMEOUT_MS)
  return signal ? AbortSignal.any([signal, timeout]) : timeout
}

// `query` is the period part of the address (lib/period.ts, periodQuery): "" or "?range=7d"...
export async function fetchDashboard(query: string, signal?: AbortSignal): Promise<Dashboard> {
  return parseDashboard(await api<unknown>(`/api/insights${query}`, { signal: withTimeout(signal) }))
}

export async function fetchPlatform(platform: Platform, query: string, signal?: AbortSignal): Promise<PlatformDetail> {
  return parsePlatformDetail(await api<unknown>(`/api/insights/${platform}${query}`, { signal: withTimeout(signal) }), platform)
}

// Why the page has no numbers, in words for the person looking at it. "not_set_up" is the
// server saying no accounts are named (503); "bad_period" is a period it can't use (400,
// e.g. dates typed into the address), and its message says why; anything else is the server
// or the network.
export type LoadProblem = { kind: 'not_set_up' | 'bad_period' | 'down'; message: string }

export function describeLoadError(error: unknown): LoadProblem {
  if (error instanceof ApiError) {
    const kind = error.status === 503 ? 'not_set_up' : error.status === 400 ? 'bad_period' : 'down'
    return { kind, message: error.message }
  }
  if (error instanceof DOMException && error.name === 'TimeoutError') {
    return { kind: 'down', message: `The server did not answer within ${TIMEOUT_MS / 1000} seconds.` }
  }
  if (error instanceof TypeError) {
    return { kind: 'down', message: 'Could not reach the server. Is the backend running?' }
  }
  return { kind: 'down', message: error instanceof Error ? error.message : 'Something went wrong.' }
}
