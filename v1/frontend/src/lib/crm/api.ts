import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api, ApiError } from '@/lib/api'
import type { Activity, Booking, ContactDetail, ContactList, Conversation, ConversationDetail, ConversationStatus, CrmMeta, CrmSettings, KnowledgeItem, Member, Notification, Slot } from './types'

// CRM data hooks. Lists refresh every 20s while visible: a DM or a call can land at any time.
const LIVE = { refetchInterval: 20_000 }

export const errorMessage = (e: unknown) => e instanceof ApiError ? e.message : 'Something went wrong. Try again.'

/** Refresh every CRM list after a change. Cheap: only the queries on screen refetch. */
export const refreshCrm = (qc: ReturnType<typeof useQueryClient>) =>
  qc.invalidateQueries({ predicate: q => String(q.queryKey[0]).startsWith('crm') })

export const useCrmMeta = () =>
  useQuery({ queryKey: ['crm-meta'], queryFn: () => api<CrmMeta>('/api/crm/meta'), staleTime: Infinity })

export interface ContactFilters { q?: string; stage?: string; source?: string; classification?: string; limit?: number }

export function useContacts(f: ContactFilters) {
  const params = new URLSearchParams()
  Object.entries(f).forEach(([k, v]) => { if (v !== undefined && v !== '') params.set(k, String(v)) })
  return useQuery({
    queryKey: ['crm-contacts', f], queryFn: () => api<ContactList>(`/api/contacts?${params}`),
    placeholderData: keepPreviousData, ...LIVE,
  })
}

export const useContact = (id: string | undefined) =>
  useQuery({ queryKey: ['crm-contact', id], queryFn: () => api<ContactDetail>(`/api/contacts/${id}`), enabled: !!id, ...LIVE })

export const useTimeline = (id: string | undefined) =>
  useQuery({ queryKey: ['crm-timeline', id], queryFn: () => api<{ activities: Activity[] }>(`/api/contacts/${id}/timeline`), enabled: !!id, ...LIVE })

export const useTeam = () =>
  useQuery({ queryKey: ['crm-team'], queryFn: () => api<{ members: Member[] }>('/api/team') })

export const useCrmSettings = () =>
  useQuery({ queryKey: ['crm-settings'], queryFn: () => api<CrmSettings>('/api/crm/settings') })

export const useNotifications = () =>
  useQuery({ queryKey: ['crm-notifications'], queryFn: () => api<{ notifications: Notification[]; unread: number }>('/api/notifications'), refetchInterval: 15_000 })

/** A CRM write: toast on error (and optionally on success), refresh every CRM list after. */
export function useCrmMutation<V, R = unknown>(fn: (v: V) => Promise<R>, opts: { success?: string | ((r: R, v: V) => string); onSuccess?: (r: R, v: V) => void } = {}) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: (r, v) => {
      if (opts.success) toast.success(typeof opts.success === 'function' ? opts.success(r, v) : opts.success)
      opts.onSuccess?.(r, v)
    },
    onError: e => toast.error(errorMessage(e)),
    onSettled: () => refreshCrm(qc),
  })
}

export const useBookings = (start: string, end: string) =>
  useQuery({ queryKey: ['crm-bookings', start, end], queryFn: () => api<{ bookings: Booking[]; timezone: string }>(`/api/bookings?start=${start}&end=${end}`), placeholderData: keepPreviousData, ...LIVE })

export const useContactBookings = (contactId: string) =>
  useQuery({ queryKey: ['crm-bookings-contact', contactId], queryFn: () => api<{ bookings: Booking[] }>(`/api/bookings?contact_id=${contactId}`) })

export const useUpcomingBookings = () =>
  useQuery({ queryKey: ['crm-bookings-today'], queryFn: () => api<{ bookings: Booking[] }>('/api/bookings/today'), ...LIVE })

export function useAvailability(kind: string | undefined, start: string, days: number, memberId?: string) {
  const qs = new URLSearchParams({ kind: kind ?? '', start, days: String(days) })
  if (memberId) qs.set('member_id', memberId)
  return useQuery({ queryKey: ['crm-availability', kind, start, days, memberId], enabled: !!kind,
    queryFn: () => api<{ slots: Slot[]; timezone: string }>(`/api/availability?${qs}`) })
}

export function useConversations(f: { status?: string; channel?: string; q?: string; contact_id?: string }) {
  const params = new URLSearchParams()
  Object.entries(f).forEach(([k, v]) => { if (v) params.set(k, v) })
  return useQuery({ queryKey: ['crm-conversations', f], queryFn: () => api<{ conversations: Conversation[]; counts: Record<ConversationStatus, number> }>(`/api/conversations?${params}`),
    placeholderData: keepPreviousData, refetchInterval: 10_000 })
}

export const useConversation = (id: string | undefined) =>
  useQuery({ queryKey: ['crm-conversation', id], queryFn: () => api<ConversationDetail>(`/api/conversations/${id}`), enabled: !!id, refetchInterval: 5_000 })

export const useKnowledge = () =>
  useQuery({ queryKey: ['crm-knowledge'], queryFn: () => api<{ items: KnowledgeItem[]; starters: string[]; spent_today_usd: number }>('/api/knowledge') })
