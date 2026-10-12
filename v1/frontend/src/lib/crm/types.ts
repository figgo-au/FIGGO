// Shapes returned by the CRM API (routers/*.py). Kept apart from lib/types.ts, which is the
// campaign side's, so the two can change independently.

export type Stage = 'new' | 'contacted' | 'qualified' | 'booked' | 'won' | 'lost'
export type Classification = 'highly_probable' | 'needs_follow_up' | 'rejected' | 'unclassified'

export interface Contact {
  id: string
  name: string | null
  phone_e164: string | null
  phone_display: string
  email: string | null
  source: string
  source_ref: Record<string, unknown>
  vertical: string | null
  stage: Stage
  classification: Classification
  interest: Record<string, unknown>
  language: string | null
  owner_member_id: string | null
  marketing_consent: boolean
  consent_source: string | null
  consent_at: string | null
  opted_out_at: string | null
  tags: string[]
  value_estimate: number | null
  won_value: number | null
  notes: string | null
  last_activity_at: string
  is_sample: boolean
  created_at: string
  updated_at: string
}

export interface ContactDetail extends Contact {
  owner: Member | null
  handles: { id: string; channel: string; external_id: string; display_name: string | null }[]
}

export interface ContactList {
  contacts: Contact[]
  total: number
  by_stage: Record<Stage, number>
}

export interface Activity {
  id: string
  contact_id: string | null
  kind: string
  actor: 'system' | 'ai' | 'staff' | 'customer'
  ref_type: string | null
  ref_id: string | null
  summary: string
  payload: Record<string, unknown>
  at: string
}

export interface Member {
  id: string
  name: string
  role: string
  email: string | null
  phone_e164: string | null
  active: boolean
}

export interface Notification {
  id: string
  kind: string
  title: string
  body: string | null
  ref_type: string | null
  ref_id: string | null
  contact_id: string | null
  read_at: string | null
  created_at: string
}

export interface Option { id: string; label: string }

export interface CrmMeta {
  stages: Option[]
  classifications: Option[]
  sources: Option[]
  roles: Option[]
  languages: Option[]
}

export interface BookingKind { id: string; label: string; minutes: number; self_book: boolean }

export interface CrmSettings {
  public_slug: string
  hours: Record<'mon' | 'tue' | 'wed' | 'thu' | 'fri' | 'sat' | 'sun', [string, string][]>
  booking: { kinds: BookingKind[]; slot_step_minutes: number; buffer_minutes: number; lead_minutes: number; horizon_days: number }
  assistant: { enabled: boolean; name: string; handover_note: string; extra_instructions: string }
  languages: { content: string[]; publish: string }
  recovery: { avg_job_value: number | null; close_rate: number | null; receptionist_monthly_cost: number | null }
  widget: { enabled: boolean; allowed_domains: string[]; label: string; position: 'right' | 'left'
    feed: { enabled: boolean; count: number; title: string } }
  followups: { enabled: boolean; first_after_hours: number; second_after_hours: number }
  capture: { popup_delay_seconds: number; popup_question: string }
}

export type BookingStatus = 'confirmed' | 'cancelled' | 'completed' | 'no_show'

export interface Booking {
  id: string
  contact_id: string
  member_id: string | null
  listing_id: string | null
  kind: string
  kind_label: string
  title: string | null
  starts_at: string
  ends_at: string
  status: BookingStatus
  location: string | null
  notes: string | null
  created_via: 'staff' | 'ai_chat' | 'ai_voice' | 'customer'
  label: string
  contact: { id: string; name: string | null; phone_display: string; email: string | null }
  member: Member | null
  is_sample: boolean
}

export interface Slot { token: string; kind: string; start: string; end: string; member_id: string | null; label: string }

export type ConversationStatus = 'ai_active' | 'needs_human' | 'human_active' | 'closed'
export type Channel = 'web_chat' | 'instagram_dm' | 'facebook_dm' | 'whatsapp'

export interface Message {
  id: string
  conversation_id: string
  direction: 'in' | 'out'
  author: 'customer' | 'ai' | 'staff' | 'system'
  body: string
  delivery: 'sent' | 'failed' | 'dryrun' | 'not_permitted' | 'stored' | null
  error: string | null
  meta: Record<string, unknown>
  at: string
}

export interface AiReport {
  summary: string
  reason_for_contact: string
  intent: string
  key_details: string[]
  classification: string
  classification_reason: string
  recommended_next_action: string
  language: string
}

export interface Conversation {
  id: string
  contact_id: string
  channel: Channel
  status: ConversationStatus
  ai_enabled: boolean
  language: string | null
  intent: string | null
  classification: Classification | null
  summary: string | null
  report: AiReport | null
  cost_usd: number
  last_inbound_at: string | null
  last_outbound_at: string | null
  window_expires_at: string | null
  escalated_at: string | null
  escalation_reason: string | null
  is_test: boolean
  is_sample: boolean
  updated_at: string
  created_at: string
  can_reply_free: boolean
  contact: { id: string; name: string | null; phone_display: string; stage: Stage; classification: Classification }
  last_message: { body: string; author: Message['author']; at: string } | null
}

export interface ConversationDetail extends Conversation {
  messages: Message[]
  contact_detail: Contact
  upcoming_bookings: Booking[]
}

export interface KnowledgeItem { id: string; title: string; body: string; category: string | null; active: boolean; created_at: string }
