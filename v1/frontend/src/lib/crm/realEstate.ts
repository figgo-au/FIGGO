import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Booking, Member, Option, Stage } from './types'

// Real estate: the listing book, alerts to people looking for a place like a listing, and
// rental-to-sales referrals (routers/listings.py). Its own file so the shared CRM types
// stay about every business.

export type ListingType = 'for_sale' | 'for_rent'
export type ListingStatus = 'draft' | 'available' | 'under_offer' | 'sold' | 'leased' | 'withdrawn'
export type AlertStatus = 'sent' | 'task' | 'done' | 'skipped' | 'failed'
export type ReferralStatus = 'new' | 'contacted' | 'appraisal' | 'listed' | 'won' | 'lost'

export interface Listing {
  id: string
  ref: string | null
  type: ListingType
  status: ListingStatus
  address: string
  suburb: string
  postcode: string | null
  property_kind: string | null
  beds: number
  baths: number
  parking: number
  headline: string | null
  description: string | null
  features: string[]
  price_text: string | null
  price_min: number | null
  price_max: number | null
  rent_pw: number | null
  available_from: string | null
  open_home: string | null
  agent_member_id: string | null
  agent_name: string | null
  listed_at: string | null
  status_changed_at: string | null
  is_sample: boolean
  created_at: string
  matches: { total: number; can_alert: number }
  alerts: Record<AlertStatus, number>
  inspections: number
}

export interface PersonBrief { id: string; name: string | null; phone_display: string; email: string | null; stage: Stage; is_sample: boolean }

export interface ListingAlert {
  id: string; listing_id: string; contact_id: string; trigger: string; status: AlertStatus
  channel: string | null; reason: string | null; message: string | null; sent_at: string | null; created_at: string
}

export interface ListingDetail {
  listing: Listing
  people: { contact: PersonBrief | null; problem: string | null; alert: ListingAlert | null }[]
  bookings: (Booking & { label: string; contact: PersonBrief | null })[]
}

export interface AlertCounts { matched: number; sent: number; tasks: number; already: number; no_consent: number; disabled: boolean }

export interface Referral {
  id: string
  contact_id: string
  kind: 'rental_to_sales' | 'sales_to_rental' | 'other'
  status: ReferralStatus
  from_member_id: string | null
  to_member_id: string | null
  listing_id: string | null
  property_address: string | null
  notes: string | null
  share_pct: number | null
  sale_price: number | null
  commission_rate_pct: number | null
  commission_amount: number | null
  closed_at: string | null
  is_sample: boolean
  created_at: string
  commission: number | null
  commission_method: 'entered' | 'rate' | null
  referral_amount: number | null
  contact: PersonBrief | null
  from_member: Member | null
  to_member: Member | null
  listing: { id: string; address: string } | null
}

export interface ReferralSummary {
  open: number; won: number; lost: number
  commission_total: number | null; referral_total: number | null; won_without_amounts: number
}

export interface ListingsMeta {
  types: Option[]; statuses: Option[]; property_kinds: Option[]; alert_statuses: Option[]
  referral_kinds: Option[]; referral_statuses: Option[]
}

export const LISTING_STATUS_LABEL: Record<ListingStatus, string> = {
  draft: 'Draft', available: 'Available', under_offer: 'Under offer', sold: 'Sold', leased: 'Leased', withdrawn: 'Withdrawn',
}

export const REFERRAL_STATUS_LABEL: Record<ReferralStatus, string> = {
  new: 'New', contacted: 'Contacted', appraisal: 'Appraisal booked', listed: 'Listed', won: 'Sold', lost: 'Didn’t go ahead',
}

export const useListingsMeta = () =>
  useQuery({ queryKey: ['crm-listings-meta'], queryFn: () => api<ListingsMeta>('/api/listings/meta'), staleTime: Infinity })

export function useListings(f: { type?: string; status?: string; q?: string }) {
  const params = new URLSearchParams()
  Object.entries(f).forEach(([k, v]) => { if (v) params.set(k, v) })
  return useQuery({
    queryKey: ['crm-listings', f], placeholderData: keepPreviousData,
    queryFn: () => api<{ listings: Listing[]; counts: Record<ListingStatus, number>; total: number }>(`/api/listings?${params}`),
  })
}

export const useListing = (id: string | undefined) =>
  useQuery({ queryKey: ['crm-listing', id], enabled: !!id, queryFn: () => api<ListingDetail>(`/api/listings/${id}`) })

export const useReferrals = (status?: string) =>
  useQuery({ queryKey: ['crm-referrals', status ?? ''], placeholderData: keepPreviousData,
    queryFn: () => api<{ referrals: Referral[]; summary: ReferralSummary }>(`/api/referrals${status ? `?status=${status}` : ''}`) })

/** "Told 2 people by message; 1 to call", or null when nothing went out. */
export function alertSummary(a: AlertCounts | null | undefined): string | null {
  if (!a) return null
  if (a.disabled) return 'Listing alerts are switched off in Settings.'
  const bits = []
  if (a.sent) bits.push(`told ${a.sent} ${a.sent === 1 ? 'person' : 'people'} by message`)
  if (a.tasks) bits.push(`${a.tasks} to call`)
  if (!bits.length) return null
  const text = bits.join('; ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** The money on a referral, worked out exactly as the server does (crm/referrals.py). */
export function referralMoney(r: Pick<Referral, 'share_pct' | 'sale_price' | 'commission_rate_pct' | 'commission_amount'>) {
  let commission: number | null = r.commission_amount ?? null
  let method: 'entered' | 'rate' | null = commission != null ? 'entered' : null
  if (commission == null && r.sale_price != null && r.commission_rate_pct != null) {
    commission = r.sale_price * r.commission_rate_pct / 100
    method = 'rate'
  }
  const share = commission != null && r.share_pct != null ? commission * r.share_pct / 100 : null
  const cents = (n: number | null) => (n == null ? null : Math.round(n * 100 + Number.EPSILON) / 100)
  return { commission: cents(commission), method, referral: cents(share) }
}

/** Dollars to the cent, for commission (money() rounds to $k, which hides what's owed). */
export const dollars = (n: number | null | undefined) =>
  n == null ? '—' : n.toLocaleString('en-AU', { style: 'currency', currency: 'AUD', minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 })
