import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Loader2 } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { brand } from '@/config/brand'
import { api, ApiError } from '@/lib/api'
import { SESSION_KEY, useSession } from '@/lib/session'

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
    <div className="grid min-h-dvh lg:grid-cols-2">
      <div className="flex flex-col px-4 py-6 sm:px-10">
        <Link to="/" className="self-start" aria-label={`${brand.name} home`}><Logo /></Link>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
          <h1 className="text-2xl font-semibold tracking-[-0.02em]">
            {isSignup ? 'Create your account' : 'Welcome back'}
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {isSignup ? 'Your first two weeks of posts are written as soon as you finish setting up.' : `Log in to ${brand.name}.`}
          </p>

          <form onSubmit={submit} className="mt-8 space-y-5" noValidate={false}>
            {error && <p role="alert" className="rounded-md bg-st-failed-soft px-3 py-2.5 text-sm text-st-failed">{error}</p>}
            {notice && <p role="status" className="rounded-md bg-brand-soft px-3 py-2.5 text-sm text-brand">{notice}</p>}
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" autoComplete="email" required value={email}
                onChange={e => setEmail(e.target.value)} className="h-10" />
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input id="password" type="password" required minLength={8}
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

          <p className="mt-6 text-center text-sm text-muted-foreground">
            {isSignup ? 'Already have an account? ' : 'New here? '}
            <Link to={isSignup ? '/login' : '/signup'} className="font-medium text-foreground underline-offset-4 hover:underline">
              {isSignup ? 'Log in' : 'Create an account'}
            </Link>
          </p>
        </div>
      </div>

      <aside className="relative hidden overflow-hidden bg-night p-12 text-night-ink lg:flex lg:flex-col lg:justify-end">
        <div aria-hidden className="pointer-events-none absolute -right-40 -top-40 size-[560px] rounded-full bg-[oklch(0.55_0.09_180/0.25)] blur-[120px]" />
        <blockquote className="relative max-w-md">
          <p className="text-2xl font-medium leading-snug tracking-[-0.02em]">
            Plan the week, write every post, publish on time. You just approve.
          </p>
          <footer className="mt-6 text-sm text-night-muted">{brand.tagline}</footer>
        </blockquote>
      </aside>
    </div>
  )
}
