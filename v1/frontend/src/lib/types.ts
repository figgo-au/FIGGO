// Mirrors v1/contracts.py and the shapes app.py returns. Kept by hand: if a field is
// added there, add it here.

export type PostStatus =
  | 'awaiting_approval' | 'scheduled' | 'publishing' | 'published' | 'failed' | 'expired'
export type Platform = 'instagram' | 'facebook' | 'google_business'
export type Source = 'customer' | 'baseline' | 'flash' | 'own'

export interface PlatformResult {
  status: 'processing' | 'published' | 'failed' | 'skipped'
  external_id: string | null
  url: string | null
  error: string | null
}

export interface Post {
  id: string
  campaign_id: string
  day: number
  scheduled_at: string
  timezone: string
  angle: string
  platforms: Platform[]
  instagram_caption: string
  facebook_post: string
  google_business_post: string
  hashtags: string[]
  image_headline: string
  image_brief: string
  rationale: string
  media_path: string | null
  status: PostStatus
  attempts: number
  results: Partial<Record<Platform, PlatformResult>>
  error: string | null
  approved_at: string | null
  source?: Source
  creative?: Creative | null
}

/** The post's creative spec (campaigns/creative.py). Absent on posts saved before it existed. */
export interface Creative {
  family?: 'offer' | 'local' | 'insight' | 'advice' | 'people' | 'proof'
  source?: 'customer_photo' | 'business_photo' | 'ai_generated' | 'graphic' | 'customer_video'
  micro_label?: string
  labels?: string[]
  why_no_picture?: string
  provenance?: { qa?: { ran?: boolean } }
  /** Instagram carousel: the cover is the post's own image, then these slides. */
  format?: 'single' | 'carousel'
  slides?: { title: string; body: string; picture: 'photo' | 'none' }[]
  slide_media?: { path: string; source: string; asset_id: string | null }[]
  /** A real photo the AI asked the owner for while writing, and what it said to do if
   *  they skip it: keep the post as it is, or hand the day back to the AI to rework. */
  photo_request?: string
  if_no_photo?: 'keep' | 'rewrite'
  photo_request_status?: 'open' | 'fulfilled' | 'skipped' | null
  /** A picture post sent to Instagram and Facebook as a Story instead of a feed post. */
  publish_as?: 'story'
  /** The owner's own photo, used as it is (New post): no words on it. */
  plain_photo?: boolean
  /** A reel or the owner's own video (media/reels.py); its own Reel/Story choice. */
  video?: { status: 'rendering' | 'ready' | 'failed'; publish_as: 'reel' | 'story' } | null
}

export interface Campaign {
  id: string
  campaign_type: string
  title: string
  goal: string
  summary: string
  prompt: string
  created_at: string
  post_ids: string[]
  source?: Source
  posts: Post[]
}

export interface Session {
  signed_in: boolean
  email?: string
  needs_onboarding?: boolean
  open?: boolean   // server has no accounts configured (local dev)
}

export interface Profile {
  id: string
  name: string
  industry: string
  suburb: string
  state: string
  timezone: string
  [key: string]: unknown
}

export interface BusinessInfo {
  profile: Profile
  connected: Record<Platform, boolean>
  publisher_detail: string
  live: boolean
}

export interface Stats {
  campaigns: number
  posts_total: number
  published: number
  published_30d: number
  scheduled: number
  awaiting: number
  failed: number
  expired: number
  next_7_days: number
  approval_rate: number | null
  median_approve_minutes: number | null
  campaigns_by_source?: Partial<Record<Source, number>>
  approval_rate_by_source?: Partial<Record<Source, number | null>>
  approved_campaign_types?: Record<string, number>
  failure_reasons?: Record<string, number>
  published_by_week?: { week_start: string; by_platform: Partial<Record<Platform, number>> }[]
  usage_today?: { spend_usd: number | null; cap_usd: number | null; requests: number | null }
}

export const PLATFORM_LABEL: Record<Platform, string> = {
  instagram: 'Instagram',
  facebook: 'Facebook',
  google_business: 'Google',
}
