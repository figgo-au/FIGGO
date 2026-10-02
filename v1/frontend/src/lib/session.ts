import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import type { Session } from './types'

export const SESSION_KEY = ['session'] as const

interface Health { auth_required: boolean; signed_in?: boolean; needs_onboarding?: boolean }

// Who is here, from /api/health: it is public and already says whether this browser is
// signed in and onboarded, so a signed-out visitor costs no failing request. The email
// (for the sidebar) needs /api/auth/me, asked only once we know there is a session.
// A server with no accounts configured (local dev, the JSON store) serves one business to
// everyone: treat that as signed in, as the classic app does.
async function loadSession(): Promise<Session> {
  const h = await api<Health>('/api/health')
  if (!h.auth_required) return { signed_in: true, needs_onboarding: false, open: true }
  if (!h.signed_in) return { signed_in: false }
  const me = await api<Session>('/api/auth/me').catch(() => null)
  return { signed_in: true, needs_onboarding: !!h.needs_onboarding, email: me?.email }
}

export function useSession() {
  return useQuery({ queryKey: SESSION_KEY, queryFn: loadSession, staleTime: 60_000 })
}

export function useSignOut() {
  const qc = useQueryClient()
  return async () => {
    try { await api('/api/auth/logout', { method: 'POST' }) } catch { /* clear locally regardless */ }
    // Leave with a full page load rather than an in-app redirect: nothing from the
    // signed-in session (cached posts, a half-typed chat) survives into the next one,
    // and no screen gets the chance to refetch its data and be refused.
    qc.clear()
    try { sessionStorage.clear() } catch { /* nothing to clear */ }
    window.location.assign('/')
  }
}
