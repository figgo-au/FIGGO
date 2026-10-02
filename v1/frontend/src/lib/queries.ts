import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api, ApiError } from './api'
import type { BusinessInfo, Campaign, Stats } from './types'

// Posts change underneath the page (the scheduler publishes them), so the main lists
// refresh every 30s while the tab is visible. React Query pauses this in background tabs.
const LIVE = { refetchInterval: 30_000 }

export const useCampaigns = () =>
  useQuery({ queryKey: ['campaigns'], queryFn: () => api<Campaign[]>('/api/campaigns'), ...LIVE })

export const useStats = () =>
  useQuery({ queryKey: ['stats'], queryFn: () => api<Stats>('/api/stats'), ...LIVE })

export const useBusiness = ({ enabled = true }: { enabled?: boolean } = {}) =>
  useQuery({ queryKey: ['business'], queryFn: () => api<BusinessInfo>('/api/business'), staleTime: 5 * 60_000, enabled })

/** A post action (approve, unapprove, discard...) that refreshes the lists after. */
export function usePostAction(action: 'approve' | 'unapprove' | 'discard', success: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (postId: string) => api(`/api/posts/${postId}/${action}`, { method: 'POST' }),
    onSuccess: () => toast.success(success),
    onError: (e) => toast.error(e instanceof ApiError ? e.message : 'Something went wrong. Try again.'),
    onSettled: () => qc.invalidateQueries({ predicate: q => ['campaigns', 'stats'].includes(q.queryKey[0] as string) }),
  })
}

const refreshLists = (qc: ReturnType<typeof useQueryClient>) =>
  qc.invalidateQueries({ predicate: q => ['campaigns', 'stats'].includes(q.queryKey[0] as string) })

/** Any POST/PATCH against a post that then refreshes the lists. Errors become toasts. */
export function usePostRequest<V>(build: (v: V) => { path: string; method?: string; json?: unknown },
  success?: string | ((v: V) => string)) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: V) => { const r = build(v); return api(r.path, { method: r.method ?? 'POST', json: r.json }) },
    onSuccess: (_d, v) => { if (success) toast.success(typeof success === 'function' ? success(v) : success) },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : 'Something went wrong. Try again.'),
    onSettled: () => refreshLists(qc),
  })
}

/** Move a post to a new local date/time. Moves it on screen immediately and puts it
 *  back if the server refuses (e.g. that day already has a post on that platform). */
export function useReschedule() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, date, time }: { id: string; date: string; time: string; iso: string }) =>
      api(`/api/posts/${id}`, { method: 'PATCH', json: { date, time } }),
    onMutate: async ({ id, iso }) => {
      await qc.cancelQueries({ queryKey: ['campaigns'] })
      const before = qc.getQueryData<Campaign[]>(['campaigns'])
      qc.setQueryData<Campaign[]>(['campaigns'], cs => cs?.map(c => ({
        ...c, posts: c.posts.map(p => p.id === id ? { ...p, scheduled_at: iso } : p),
      })))
      return { before }
    },
    onError: (e, _v, ctx) => {
      if (ctx?.before) qc.setQueryData(['campaigns'], ctx.before)
      toast.error(e instanceof ApiError ? e.message : 'Could not move that post.')
    },
    onSuccess: () => toast.success('Moved.'),
    onSettled: () => refreshLists(qc),
  })
}
