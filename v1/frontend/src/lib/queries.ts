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

export const useBusiness = () =>
  useQuery({ queryKey: ['business'], queryFn: () => api<BusinessInfo>('/api/business'), staleTime: 5 * 60_000 })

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
