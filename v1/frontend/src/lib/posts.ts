import type { Campaign, Post, PostStatus } from './types'

export const mediaUrl = (p: Post) =>
  `/media/${p.id}.jpg?v=${encodeURIComponent(String(p.media_path ?? '').split(/[\\/]/).pop() ?? '')}`

/** Slide `n` (1 = the first after the cover) of a carousel. Each slide file is renamed when
 *  it's redrawn, so its name doubles as the cache-buster, like mediaUrl's. */
export const slideUrl = (p: Post, n: number) =>
  `/media/${p.id}/slides/${n}.jpg?v=${encodeURIComponent(String(p.creative?.slide_media?.[n - 1]?.path ?? '').split(/[\\/]/).pop() ?? '')}`

export const isCarousel = (p: Post) => p.creative?.format === 'carousel' && !!p.creative.slide_media?.length

/** Posts still waiting on a photo the AI asked for, soonest first. */
export const openPhotoRequests = (posts: Post[]) =>
  posts.filter(p => p.creative?.photo_request && p.creative.photo_request_status === 'open' && isEditable(p))

export const STATUS: Record<PostStatus, { label: string; cls: string }> = {
  awaiting_approval: { label: 'Needs approval', cls: 'bg-st-awaiting-soft text-st-awaiting' },
  scheduled: { label: 'Scheduled', cls: 'bg-st-scheduled-soft text-st-scheduled' },
  publishing: { label: 'Publishing', cls: 'bg-st-scheduled-soft text-st-scheduled' },
  published: { label: 'Published', cls: 'bg-st-published-soft text-st-published' },
  failed: { label: 'Failed', cls: 'bg-st-failed-soft text-st-failed' },
  expired: { label: 'Missed', cls: 'bg-st-expired-soft text-st-expired' },
}

/** The caption to show for a post, preferring the platform the owner sees most. */
export const captionOf = (p: Post) => p.instagram_caption || p.facebook_post || p.google_business_post || ''

export function allPosts(campaigns: Campaign[] | undefined): Post[] {
  return (campaigns ?? []).flatMap(c => c.posts).sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at))
}

// Every date is shown in the business's own timezone, never the viewer's: an owner in
// Perth checking a Sydney shop's calendar should see Sydney times.
export function fmt(iso: string, tz: string, opts: Intl.DateTimeFormatOptions) {
  return new Intl.DateTimeFormat('en-AU', { timeZone: tz, ...opts }).format(new Date(iso))
}
export const dayKey = (iso: string | Date, tz: string) =>
  new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' })
    .format(typeof iso === 'string' ? new Date(iso) : iso)
export const timeOf = (iso: string, tz: string) => fmt(iso, tz, { hour: 'numeric', minute: '2-digit' })

export function relativeDay(iso: string, tz: string, now = new Date()): string {
  const target = dayKey(iso, tz)
  const today = dayKey(now, tz)
  const tomorrow = dayKey(new Date(now.getTime() + 86_400_000), tz)
  if (target === today) return 'Today'
  if (target === tomorrow) return 'Tomorrow'
  return fmt(iso, tz, { weekday: 'short', day: 'numeric', month: 'short' })
}

// Character limits: must match campaigns/rules.py exactly, so the counter never disagrees
// with what saving accepts. Instagram's covers the caption and hashtags together.
export const PLATFORM_META = {
  instagram: { label: 'Instagram', field: 'instagram_caption', limit: 2200 },
  facebook: { label: 'Facebook', field: 'facebook_post', limit: 5000 },
  google_business: { label: 'Google', field: 'google_business_post', limit: 1500 },
} as const
export const HASHTAGS_MIN = 3
export const HASHTAGS_MAX = 5

/** Statuses an owner can still change: edit, move, re-picture. */
export const isEditable = (p: Post) => ['awaiting_approval', 'scheduled', 'expired'].includes(p.status)

/** YYYY-MM-DD and HH:MM in the business's timezone, for date/time inputs and PATCH. */
export const localDate = (iso: string, tz: string) => dayKey(iso, tz)
export const localTime = (iso: string, tz: string) =>
  new Intl.DateTimeFormat('en-GB', { timeZone: tz, hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(iso))

export const PICTURE_SOURCE: Record<string, string> = {
  customer_photo: 'Your property photo',
  business_photo: 'Your photo',
  ai_generated: 'AI illustration',
  graphic: 'Brand graphic',
  customer_video: 'A still from your video',
}

/** The UTC instant for a wall-clock date and time in `tz` (DST-safe to the minute). */
export function zonedToUtcIso(date: string, time: string, tz: string): string {
  const [y, m, d] = date.split('-').map(Number)
  const [hh, mm] = time.split(':').map(Number)
  const wall = Date.UTC(y, m - 1, d, hh, mm)
  // Offset of tz at roughly that moment, measured by formatting a UTC guess back into tz.
  const offsetAt = (t: number) => {
    const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', {
      timeZone: tz, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
    }).formatToParts(new Date(t)).map(x => [x.type, x.value]))
    return Date.UTC(+parts.year, +parts.month - 1, +parts.day, +parts.hour, +parts.minute) - t
  }
  let t = wall - offsetAt(wall)
  t = wall - offsetAt(t)
  return new Date(t).toISOString()
}
