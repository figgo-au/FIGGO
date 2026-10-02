import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Eye, EyeOff, Loader2, MailCheck } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { api, ApiError } from '@/lib/api'
import { SESSION_KEY } from '@/lib/session'
import { AuthFrame, FormError, textLink } from './AuthFrame'

// Forgotten password, in two screens:
//  1. /forgot-password: enter your email; the server asks Supabase to email a link. The
//     reply is the same whether or not the account exists.
//  2. /reset-password: where that link lands. Supabase puts a one-time session in the
//     URL fragment (#access_token=...&type=recovery); it is read once, wiped from the
//     address bar, and sent with the new password to /api/auth/reset, which signs you in.

const offline = 'Could not reach the server. Check your connection.'

export function ForgotPasswordPage() {
  const [params] = useSearchParams()
  const [email, setEmail] = useState(params.get('email') ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [sentTo, setSentTo] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    setBusy(true); setError(null)
    try {
      await api('/api/auth/forgot', { method: 'POST', json: { email: email.trim() } })
      setSentTo(email.trim())
    } catch (err) {
      setError(err instanceof ApiError ? err.message : offline)
    } finally {
      setBusy(false)
    }
  }

  if (sentTo) {
    return (
      <AuthFrame title="Check your email" footer={<Link to="/login" className={textLink}>Back to log in</Link>}>
        <div className="rounded-xl border bg-card p-5 animate-in fade-in zoom-in-95 duration-300">
          <span className="grid size-10 place-items-center rounded-full bg-brand-soft text-brand"><MailCheck className="size-5" aria-hidden /></span>
          <p className="mt-4 text-sm leading-relaxed" role="status">
            If there is an account for <span className="font-medium">{sentTo}</span>, we have sent it a link to
            choose a new password. The link works once, for an hour.
          </p>
          <p className="mt-3 text-sm text-muted-foreground">Nothing there after a few minutes? Check your spam folder, or try again.</p>
          <Button variant="outline" className="mt-5 w-full" onClick={() => setSentTo(null)}>Use a different email</Button>
        </div>
      </AuthFrame>
    )
  }

  return (
    <AuthFrame title="Forgot your password?" subtitle="Enter the email you sign in with and we'll send you a link to choose a new one."
      footer={<>Remembered it? <Link to="/login" className={textLink}>Log in</Link></>}>
      <form onSubmit={submit} className="space-y-5">
        {error && <FormError>{error}</FormError>}
        <div className="space-y-2">
          <Label htmlFor="email">Email</Label>
          <Input id="email" type="email" autoComplete="email" required autoFocus value={email}
            onChange={e => setEmail(e.target.value)} className="h-10" />
        </div>
        <Button type="submit" disabled={busy} className="h-10 w-full">
          {busy && <Loader2 className="animate-spin" />}Send reset link
        </Button>
      </form>
    </AuthFrame>
  )
}

interface RecoveryLink { accessToken: string | null; refreshToken: string; problem: string | null }

// The link is read once and the fragment wiped, so a second render (React's StrictMode
// renders twice in development) must get the same answer from here, not an empty URL.
let captured: RecoveryLink | null = null
function takeRecoveryLink(): RecoveryLink {
  if (window.location.hash) captured = readRecoveryLink()
  return captured ?? { accessToken: null, refreshToken: '', problem: 'Open this page from the link in your reset email.' }
}

/** Read the one-time session Supabase put in the URL fragment, then wipe it from the
 *  address bar and history so it cannot be bookmarked, shared or seen over a shoulder. */
function readRecoveryLink(): RecoveryLink {
  const h = new URLSearchParams(window.location.hash.replace(/^#/, ''))
  if (window.location.hash) window.history.replaceState(null, '', window.location.pathname + window.location.search)
  if (h.get('error') || h.get('error_code')) {
    const expired = h.get('error_code') === 'otp_expired'
    return { accessToken: null, refreshToken: '', problem: expired ? 'This reset link has expired or was already used.' : (h.get('error_description') ?? 'This reset link did not work.').replace(/\+/g, ' ') }
  }
  const token = h.get('access_token')
  if (!token || (h.get('type') && h.get('type') !== 'recovery')) {
    return { accessToken: null, refreshToken: '', problem: 'Open this page from the link in your reset email.' }
  }
  return { accessToken: token, refreshToken: h.get('refresh_token') ?? '', problem: null }
}

export function ResetPasswordPage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [link] = useState(takeRecoveryLink)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const mismatch = confirm.length > 0 && confirm !== password

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy || mismatch || !link.accessToken) return
    setBusy(true); setError(null)
    try {
      const r = await api<{ needs_onboarding: boolean }>('/api/auth/reset', {
        method: 'POST', json: { access_token: link.accessToken, refresh_token: link.refreshToken, password },
      })
      captured = null      // spent: never offer it again
      qc.setQueryData(SESSION_KEY, (old: object | undefined) => ({ ...old, signed_in: true, needs_onboarding: r.needs_onboarding }))
      void qc.invalidateQueries({ queryKey: SESSION_KEY })
      navigate(r.needs_onboarding ? '/onboarding' : '/app', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : offline)
      setBusy(false)
    }
  }

  if (!link.accessToken) {
    return (
      <AuthFrame title="This link can't be used" footer={<Link to="/login" className={textLink}>Back to log in</Link>}>
        <FormError>{link.problem}</FormError>
        <Button render={<Link to="/forgot-password" />} nativeButton={false} className="mt-5 h-10 w-full">Send a new link</Button>
      </AuthFrame>
    )
  }

  return (
    <AuthFrame title="Choose a new password" subtitle="You'll be signed in as soon as it's saved.">
      <form onSubmit={submit} className="space-y-5">
        {error && <FormError>{error}</FormError>}
        <div className="space-y-2">
          <Label htmlFor="new-password">New password</Label>
          <div className="relative">
            <Input id="new-password" type={show ? 'text' : 'password'} autoComplete="new-password" required minLength={8} autoFocus
              value={password} onChange={e => setPassword(e.target.value)} className="h-10 pr-10" aria-describedby="pw-hint" />
            <button type="button" onClick={() => setShow(s => !s)} aria-label={show ? 'Hide password' : 'Show password'}
              className="absolute inset-y-0 right-0 grid w-10 place-items-center text-muted-foreground hover:text-foreground">
              {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
            </button>
          </div>
          <p id="pw-hint" className="text-xs text-muted-foreground">At least 8 characters.</p>
        </div>
        <div className="space-y-2">
          <Label htmlFor="confirm-password">Type it again</Label>
          <Input id="confirm-password" type={show ? 'text' : 'password'} autoComplete="new-password" required minLength={8}
            value={confirm} onChange={e => setConfirm(e.target.value)} className="h-10"
            aria-invalid={mismatch || undefined} aria-describedby={mismatch ? 'pw-mismatch' : undefined} />
          {mismatch && <p id="pw-mismatch" className="text-xs font-medium text-destructive">The two passwords don't match.</p>}
        </div>
        <Button type="submit" disabled={busy || mismatch || password.length < 8} className="h-10 w-full">
          {busy && <Loader2 className="animate-spin" />}Save and sign in
        </Button>
      </form>
    </AuthFrame>
  )
}
