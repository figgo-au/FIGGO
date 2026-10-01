import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import type { Session } from './types'

export const SESSION_KEY = ['session'] as const

// A server with no accounts configured (local dev, the JSON store) serves one business
// to everyone, and /api/auth/me always says "signed out". Treat that as signed in, the
// same way the classic app does, or the app would bounce to a login that cannot work.
async function loadSession(): Promise<Session> {
  const [me, health] = await Promise.all([
    api<Session>('/api/auth/me'),
    api<{ auth_required: boolean }>('/api/health'),
  ])
  if (!health.auth_required) return { signed_in: true, needs_onboarding: false, open: true }
  return me
}

export function useSession() {
  return useQuery({ queryKey: SESSION_KEY, queryFn: loadSession, staleTime: 60_000 })
}

export function useSignOut() {
  const qc = useQueryClient()
  return async () => {
    try { await api('/api/auth/logout', { method: 'POST' }) } catch { /* clear locally regardless */ }
    qc.clear()
    qc.setQueryData(SESSION_KEY, { signed_in: false })
  }
}
