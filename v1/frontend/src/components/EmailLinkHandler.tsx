import { useEffect } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api, ApiError } from '@/lib/api'
import { SESSION_KEY } from '@/lib/session'

// Supabase's emailed links come back with a one-time session, or an error, in the URL
// fragment: #access_token=...&type=signup, or #error_code=otp_expired&... They can land on
// any page (our /login, or the project's Site URL), so this runs on every route, once.
// - A sign-up confirmation is exchanged for this app's cookies and the person goes straight
//   to onboarding (or the app, if they had already onboarded).
// - A password-reset link that landed anywhere but /reset-password is sent there, fragment
//   and all, for that page's own flow.
// - An expired or used link says so instead of leaving a confusing page.
// The fragment is wiped before anything else, so the token never lingers in the address bar.

const LINK_FAILED = 'That link has expired or was already used. Log in with your email and password, or sign up again.'

export function EmailLinkHandler() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const qc = useQueryClient()

  useEffect(() => {
    const hash = window.location.hash
    if (!hash || pathname === '/reset-password') return
    const h = new URLSearchParams(hash.replace(/^#/, ''))
    const token = h.get('access_token')
    const failed = h.get('error_code') || h.get('error')
    if (!token && !failed) return            // an ordinary in-page anchor, not a link from an email
    if (h.get('type') === 'recovery') { window.location.replace(`/reset-password${hash}`); return }
    window.history.replaceState(null, '', window.location.pathname + window.location.search)

    if (!token) {
      toast.error(LINK_FAILED)
      navigate('/login', { replace: true })
      return
    }
    api<{ needs_onboarding: boolean }>('/api/auth/confirm', {
      method: 'POST', json: { access_token: token, refresh_token: h.get('refresh_token') ?? '' },
    }).then(r => {
      qc.setQueryData(SESSION_KEY, { signed_in: true, needs_onboarding: r.needs_onboarding })
      void qc.invalidateQueries({ queryKey: SESSION_KEY })
      toast.success('Email confirmed. Welcome to CareTide.')
      navigate(r.needs_onboarding ? '/onboarding' : '/app', { replace: true })
    }).catch(e => {
      toast.error(e instanceof ApiError ? e.message : LINK_FAILED)
      navigate('/login', { replace: true })
    })
    // Once, on first load: the fragment only exists on the page the email link opened.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return null
}
