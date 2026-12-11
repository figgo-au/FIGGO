// Campaigns (11 Dec 2026): the owner plans a campaign in a chat with FIGGO. The rules and
// words for the screen (pages/campaigns/CampaignsPage.tsx) and the calls to the server
// (backend/app.py, /api/campaigns; the planner is backend/agent/campaign).

import { ApiError, api, errorText } from './api'

export type Platform = 'instagram' | 'facebook'
export const PLATFORMS: Platform[] = ['instagram', 'facebook']
export const PLATFORM_NAMES: Record<Platform, string> = { instagram: 'Instagram', facebook: 'Facebook' }

export type QuestionKind = 'choice' | 'choices' | 'text' | 'date' | 'photo' | 'listings'
export type Question = {
  id: string; question: string; kind: QuestionKind
  options: { label: string; detail: string }[]; allow_other: boolean; placeholder: string
}
export type Beat = { start: number; end: number; shows: string; on_screen_text: string }
export type PlanPost = {
  id: string; day: number; date: string; time: string; format: 'picture' | 'reel'
  platforms: Platform[]; listing_ids: string[]; photo_ids: string[]; aspect_ratio: string
  purpose: string; headline: string; caption: string; hashtags: string[]; call_to_action: string
  visual: string; reel: { seconds: number; beats: Beat[]; sound: string } | null
}
export type Plan = {
  title: string; goal: string; occasion: string
  look: { style: string; colours: string[]; mood: string[] }
  start_date: string; days: number; why: string
  offer: { text: string; ends: string | null } | null
  posts: PlanPost[]
}
export type Summary = {
  title: string; days: number; start_date: string; end_date: string; posts: number
  pictures: number; reels: number; reel_seconds: number; platforms: Platform[]
}
export type ChatMessage =
  | { role: 'user' | 'assistant'; text: string }
  | { role: 'questions'; id: string; intro: string; questions: Question[]; answered: boolean }
  | { role: 'plan'; summary: Summary }
export type CampaignPhoto = { id: string; width: number; height: number; note: string }
export type Campaign = {
  id: string; title: string; status: string; platforms: Platform[]; product_ids: string[] | null
  plan: Plan | null; summary: Summary | null; photos: CampaignPhoto[]; busy: boolean
}
export type CampaignView = { campaign: Campaign; messages: ChatMessage[]; configured: boolean }
export type CampaignListed = { id: string; title: string; status: string; start_date: string | null; days: number | null; updated_at: string }
export type StreamEvent =
  | { type: 'status' | 'text'; text: string }
  | ({ type: 'done' } & CampaignView)
  | { type: 'error'; message: string; kind: string }

export const MAX_MESSAGE = 4000

// --- Server calls -----------------------------------------------------------------------

export const listCampaigns = (signal?: AbortSignal) =>
  api<{ campaigns: CampaignListed[]; configured: boolean }>('/api/campaigns', { signal })
export const getCampaign = (id: string, signal?: AbortSignal) => api<CampaignView>(`/api/campaigns/${id}`, { signal })
export const startCampaign = (platforms: Platform[], productIds: string[] | null) =>
  api<CampaignView>('/api/campaigns', { method: 'POST', json: { platforms, product_ids: productIds } })
export const setChoices = (id: string, platforms: Platform[], productIds: string[] | null) =>
  api<CampaignView>(`/api/campaigns/${id}`, { method: 'PATCH', json: { platforms, product_ids: productIds } })
export const deleteCampaign = (id: string) => api<{ ok: boolean }>(`/api/campaigns/${id}`, { method: 'DELETE' })
export const uploadCampaignPhoto = (id: string, file: File, note: string) =>
  api<CampaignPhoto>(`/api/campaigns/${id}/photos?note=${encodeURIComponent(note.slice(0, 200))}`,
    { method: 'POST', body: file, headers: { 'Content-Type': file.type } })
export const campaignPhotoUrl = (id: string, photoId: string) => `/api/campaigns/${id}/photos/${photoId}`

// The answer to a message arrives as lines of JSON, one event per line, while FIGGO works.
// `lines` keeps any unfinished line for the next piece.
export function splitLines(buffer: string): { events: StreamEvent[]; rest: string } {
  const parts = buffer.split('\n')
  const rest = parts.pop() ?? ''
  const events: StreamEvent[] = []
  for (const line of parts) {
    if (!line.trim()) continue
    try { events.push(JSON.parse(line) as StreamEvent) } catch { /* a broken line is skipped */ }
  }
  return { events, rest }
}

export async function sendMessage(id: string, text: string, onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal): Promise<void> {
  const res = await fetch(`/api/campaigns/${id}/messages`, {
    method: 'POST', credentials: 'same-origin', signal,
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
  })
  if (!res.ok || !res.body) {
    const body: unknown = await res.json().catch(() => null)
    throw new ApiError(errorText(body, res.status), res.status, (body as { detail?: unknown } | null)?.detail)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    buffer += decoder.decode(value, { stream: !done })
    const { events, rest } = splitLines(done ? `${buffer}\n` : buffer)
    buffer = rest
    events.forEach(onEvent)
    if (done) return
  }
}

// --- Words ------------------------------------------------------------------------------

export type Answer = string | string[]

// The owner's answers to a card, as the message FIGGO reads (and the owner sees).
export function answersText(questions: Question[], answers: Record<string, Answer>): string {
  const lines = questions.flatMap(q => {
    const a = answers[q.id]
    const said = Array.isArray(a) ? a.filter(Boolean).join(', ') : (a ?? '').trim()
    return said ? [`• ${q.question} ${said}`] : []
  })
  return lines.length ? `My answers:\n${lines.join('\n')}` : 'Skip these for now, please plan with what you have.'
}

// Whether every question has an answer (a card can be sent with some left out, but the
// button says so).
export function unanswered(questions: Question[], answers: Record<string, Answer>): number {
  return questions.filter(q => {
    const a = answers[q.id]
    return Array.isArray(a) ? a.length === 0 : !(a ?? '').trim()
  }).length
}

const WEEKDAY = new Intl.DateTimeFormat('en-AU', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })

// "Mon 15 Dec" for 2026-12-15 (the plan's dates are plain days, not moments).
export function dayLabel(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  if (!y || !m || !d) return iso
  return WEEKDAY.format(new Date(Date.UTC(y, m - 1, d))).replace(',', '')
}

// A day in the owner's own time, as 2026-12-14.
export function isoDay(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function inDays(from: Date, days: number): Date {
  const d = new Date(from)
  d.setDate(d.getDate() + days)
  return d
}

// The quick picks on a date question: today, tomorrow, the coming Saturday and Monday, and a
// week from today. A day already offered isn't offered again (on a Friday, "tomorrow" is
// the Saturday).
export function quickDates(now: Date): { label: string; iso: string }[] {
  const coming = (weekday: number) => inDays(now, ((weekday - now.getDay() + 7) % 7) || 7)
  const picks = [
    { label: 'Today', iso: isoDay(now) },
    { label: 'Tomorrow', iso: isoDay(inDays(now, 1)) },
    { label: 'Saturday', iso: isoDay(coming(6)) },
    { label: 'Monday', iso: isoDay(coming(1)) },
    { label: 'In a week', iso: isoDay(inDays(now, 7)) },
  ]
  return picks.filter((p, n) => picks.findIndex(q => q.iso === p.iso) === n)
}

// "6:30 pm" for 18:30.
export function timeLabel(hhmm: string): string {
  const [h, m] = hhmm.split(':').map(Number)
  if (Number.isNaN(h) || Number.isNaN(m)) return hhmm
  const hour = h % 12 || 12
  return `${hour}${m ? `:${String(m).padStart(2, '0')}` : ''} ${h < 12 ? 'am' : 'pm'}`
}

export function postsByDay(plan: Plan): { day: number; date: string; posts: PlanPost[] }[] {
  const days = new Map<number, { day: number; date: string; posts: PlanPost[] }>()
  for (const post of plan.posts) {
    const found = days.get(post.day) ?? { day: post.day, date: post.date, posts: [] }
    found.posts.push(post)
    days.set(post.day, found)
  }
  return [...days.values()].sort((a, b) => a.day - b.day)
}

// "7 days · 3 reels, 4 pictures" for the plan card.
export function summaryLine(s: Summary): string {
  const parts = [s.reels && `${s.reels} ${s.reels === 1 ? 'reel' : 'reels'}`,
    s.pictures && `${s.pictures} ${s.pictures === 1 ? 'picture' : 'pictures'}`].filter(Boolean)
  return `${s.days} ${s.days === 1 ? 'day' : 'days'} · ${parts.join(', ')}`
}

export function platformsLabel(chosen: Platform[]): string {
  if (!chosen.length) return 'No place chosen'
  return chosen.map(p => PLATFORM_NAMES[p]).join(' and ')
}

// "All listings (6)", "2 of 6 listings", "No listings yet".
export function listingsLabel(chosen: string[] | null, total: number): string {
  if (!total) return 'No listings yet'
  if (chosen === null || chosen.length >= total) return `All listings (${total})`
  if (!chosen.length) return 'No listings'
  return `${chosen.length} of ${total} listings`
}
