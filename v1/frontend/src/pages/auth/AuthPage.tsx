import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { PasswordInput } from '@/components/PasswordInput'
import { Label } from '@/components/ui/label'
import { brand } from '@/config/brand'
import { api, ApiError } from '@/lib/api'
import { SESSION_KEY, useSession } from '@/lib/session'
import { AuthFrame, FormError, FormNotice, textLink } from './AuthFrame'

interface AuthResult { signed_in: boolean; needs_onboarding: boolean; confirm_email?: boolean; message?: string }

export function AuthPage({ mode }: { mode: 'login' | 'signup' }) {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const isSignup = mode === 'signup'
  const session = useSession()

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    setBusy(true); setError(null); setNotice(null)
    try {
      const r = await api<AuthResult>(`/api/auth/${mode}`, { method: 'POST', json: { email, password } })
      if (r.confirm_email) { setNotice(r.message ?? 'Check your email to finish signing up.'); return }
      // The response already says where to go. Record it and move on at once; the email
      // and other details refresh in the background (waiting for them added ~1-2s).
      qc.setQueryData(SESSION_KEY, (old: object | undefined) => ({ ...old, signed_in: true, needs_onboarding: r.needs_onboarding }))
      void qc.invalidateQueries({ queryKey: SESSION_KEY })
      navigate(r.needs_onboarding ? '/onboarding' : '/app', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach the server. Check your connection.')
    } finally {
      setBusy(false)
    }
  }

  // Already in, or a server with no accounts (local testing): there is nothing to log
  // in to, so go straight to the app rather than show a form that cannot work.
  if (session.data?.signed_in) {
    return <Navigate to={session.data.needs_onboarding ? '/onboarding' : '/app'} replace />
  }

  return (
    <AuthFrame
      title={isSignup ? 'Create your account' : 'Welcome back'}
      subtitle={isSignup ? 'Your first two weeks of posts are written as soon as you finish setting up.' : `Log in to ${brand.name}.`}
      footer={<>
        {isSignup ? 'Already have an account? ' : 'New here? '}
        <Link to={isSignup ? '/login' : '/signup'} className={textLink}>{isSignup ? 'Log in' : 'Create an account'}</Link>
      </>}>
      <form onSubmit={submit} className="space-y-5">
        {error && <FormError>{error}</FormError>}
        {notice && <FormNotice>{notice}</FormNotice>}
        <div className="space-y-2">
          <Label htmlFor="email">Email</Label>
          <Input id="email" type="email" autoComplete="email" required value={email}
            onChange={e => setEmail(e.target.value)} className="h-10" />
        </div>
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <Label htmlFor="password">Password</Label>
            {!isSignup && (
              <Link to={`/forgot-password${email ? `?email=${encodeURIComponent(email)}` : ''}`}
                className="text-xs font-medium text-muted-foreground underline-offset-4 hover:text-foreground hover:underline">
                Forgot password?
              </Link>
            )}
          </div>
          <PasswordInput id="password" required minLength={8}
            autoComplete={isSignup ? 'new-password' : 'current-password'}
            value={password} onChange={e => setPassword(e.target.value)} className="h-10"
            aria-describedby={isSignup ? 'pw-hint' : undefined} />
          {isSignup && <p id="pw-hint" className="text-xs text-muted-foreground">At least 8 characters.</p>}
        </div>
        <Button type="submit" disabled={busy} className="h-10 w-full">
          {busy && <Loader2 className="animate-spin" />}
          {isSignup ? 'Create account' : 'Log in'}
        </Button>
      </form>
    </AuthFrame>
  )
}
