import {
  Bot, CalendarCheck, CircleDot, MessageCircle, NotebookPen, PhoneIncoming, Send, ShieldCheck, Sparkles, UserPlus, UserRound,
  type LucideIcon,
} from 'lucide-react'
import type { Classification, Notification, Stage } from './types'

// Labels and formatting shared by every CRM screen (components/crm/common.tsx draws them).

export const STAGE_LABEL: Record<Stage, string> = {
  new: 'New', contacted: 'Contacted', qualified: 'Qualified', booked: 'Booked', won: 'Won', lost: 'Lost',
}
export const STAGES: Stage[] = ['new', 'contacted', 'qualified', 'booked', 'won', 'lost']

export const CLASS_LABEL: Record<Classification, string> = {
  highly_probable: 'Highly probable', needs_follow_up: 'Needs follow-up', rejected: 'Not a fit', unclassified: 'Unclassified',
}

const SOURCE_LABEL: Record<string, string> = {
  instagram_dm: 'Instagram', facebook_dm: 'Facebook', whatsapp: 'WhatsApp', web_chat: 'Web chat', voice_call: 'Phone call',
  reel_popup: 'Reel enquiry', link_hub: 'Link in bio', manual: 'Added by you', import: 'Import', referral: 'Referral', flash_offer: 'Flash offer', website_widget: 'Website',
}
export function sourceLabel(source: string) { return SOURCE_LABEL[source] ?? source.replace(/_/g, ' ') }

const ACTIVITY_ICON: Record<string, LucideIcon> = {
  created: UserPlus, note: NotebookPen, stage_changed: CircleDot, classified: Sparkles, message_in: MessageCircle,
  message_out: Bot, call: PhoneIncoming, booking_created: CalendarCheck, booking_changed: CalendarCheck,
  escalated: UserRound, lead_captured: Sparkles, consent: ShieldCheck, alert: Send, referral: Send,
  follow_up: Send, details_updated: UserRound,
}
export const activityIcon = (kind: string) => ACTIVITY_ICON[kind] ?? CircleDot

export function initials(name: string | null | undefined) {
  const parts = (name ?? '').trim().split(/\s+/).filter(Boolean)
  if (!parts.length) return '?'
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase()
}

/** "3 min ago", "yesterday", "12 Oct": short and humane. Full time in the title attribute. */
export function ago(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return '—'
  const t = new Date(iso).getTime()
  const s = Math.round((now - t) / 1000)
  if (s < 0) return inFuture(-s)
  if (s < 45) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  if (s < 2 * 86400) return 'yesterday'
  if (s < 7 * 86400) return `${Math.round(s / 86400)} days ago`
  return new Date(iso).toLocaleDateString('en-AU', { day: 'numeric', month: 'short' })
}
function inFuture(s: number) {
  if (s < 3600) return `in ${Math.max(1, Math.round(s / 60))} min`
  if (s < 86400) return `in ${Math.round(s / 3600)} h`
  return `in ${Math.round(s / 86400)} days`
}

export function fullTime(iso: string | null | undefined, tz?: string) {
  if (!iso) return ''
  return new Date(iso).toLocaleString('en-AU', { dateStyle: 'medium', timeStyle: 'short', timeZone: tz })
}

export function linkFor(n: Pick<Notification, 'ref_type' | 'ref_id' | 'contact_id'>): string | null {
  if (n.ref_type === 'conversation' && n.ref_id) return `/app/inbox/${n.ref_id}`
  if (n.ref_type === 'call') return '/app/calls'
  if (n.ref_type === 'booking') return '/app/bookings'
  if (n.ref_type === 'listing' && n.ref_id) return `/app/listings/${n.ref_id}`
  if (n.ref_type === 'referral') return '/app/referrals'
  if (n.contact_id) return `/app/contacts/${n.contact_id}`
  return null
}

/** Money the way an Australian reads it: $950, $18.5k, $2.3m. */
export function money(n: number | null | undefined): string {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  if (n >= 1_000_000) return `$${+(n / 1_000_000).toFixed(2)}m`
  if (n >= 10_000) return `$${+(n / 1000).toFixed(1)}k`
  return `$${Math.round(n).toLocaleString('en-AU')}`
}

/** What a lead is after, as readable lines ("Buying · Balmain, Rozelle · 3+ bedrooms · up to $2.3m"). */
export function interestLines(i: Record<string, unknown>): string[] {
  const out: string[] = []
  const t = i.listing_type
  if (t === 'for_sale') out.push('Buying')
  else if (t === 'for_rent') out.push('Renting')
  else if (t === 'selling') out.push('Selling a property')
  if (Array.isArray(i.suburbs) && i.suburbs.length) out.push(i.suburbs.join(', '))
  if (typeof i.beds_min === 'number') out.push(`${i.beds_min}+ bedrooms`)
  if (typeof i.budget_max === 'number') out.push(`up to ${money(i.budget_max)}`)
  if (typeof i.budget_min === 'number') out.push(`from ${money(i.budget_min)}`)
  if (typeof i.rent_max_pw === 'number') out.push(`up to ${money(i.rent_max_pw)}/wk`)
  if (typeof i.service === 'string' && i.service) out.push(i.service.charAt(0).toUpperCase() + i.service.slice(1))
  if (typeof i.notes === 'string' && i.notes) out.push(i.notes)
  return out
}
