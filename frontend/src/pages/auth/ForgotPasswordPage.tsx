import { useRef, useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { FormField } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import { describedBy } from '@/lib/forms'
import { emailFromState } from '@/lib/loginForm'
import { emailError } from '@/lib/signupForm'
import { AuthFrame, FormError, textLink } from './AuthFrame'

// Forgotten password, step 1 (FIGG-6): ask for an email with a link to choose a new
// password. The link opens ResetPasswordPage. The answer is the same whether or not the
// address has an account: Supabase doesn't tell us, and only emails one that does.

export function ForgotPasswordPage() {
  const location = useLocation()
  // The email already typed on the login or sign-up page, if they came from there.
  const [email, setEmail] = useState(() => emailFromState(location.state))
  const [submitted, setSubmitted] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [sentTo, setSentTo] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)

  const error = submitted ? emailError(email) : undefined

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return                                   // no double submits
    setSubmitted(true)
    setFormError(null)
    if (emailError(email)) {
      input.current?.focus()
      return
    }
    setBusy(true)
    const address = email.trim()
    try {
      await api('/api/auth/forgot-password', { method: 'POST', json: { email: address } })
      setSentTo(address)
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message
        : `Couldn't reach ${brand.name}. Check your internet connection and try again.`)
    } finally {
      setBusy(false)
    }
  }

  if (sentTo) {
    return (
      <AuthFrame title="Check your email"
        subtitle={<>If an account uses <strong className="text-foreground">{sentTo}</strong>, we've sent it a link to choose a new password.</>}>
        <div role="status" className="space-y-4 text-sm text-muted-foreground">
          <p>Can't see it? Check your spam or junk folder. It can take a few minutes to arrive.</p>
          <p>The link works once, and only for a short time. If it has expired, ask for a new one here.</p>
          <p>
            Wrong address?{' '}
            <button type="button" onClick={() => { setSentTo(null); setSubmitted(false) }} className={textLink}>
              Try another email
            </button>
          </p>
          <p><Link to="/login" state={{ email: sentTo }} className={textLink}>Back to log in</Link></p>
        </div>
      </AuthFrame>
    )
  }

  const loginLink = <>Remembered it? <Link to="/login" state={{ email }} className={textLink}>Log in</Link></>

  return (
    <AuthFrame title="Reset your password"
      subtitle="Enter the email you signed up with. We'll email you a link to choose a new password."
      footer={loginLink}>
      <form onSubmit={submit} noValidate className="space-y-5">
        {formError && <FormError>{formError}</FormError>}

        <FormField id="email" label="Email" error={error}>
          <Input id="email" name="email" type="email" autoComplete="email" inputMode="email"
            ref={input} value={email} onChange={e => setEmail(e.target.value)}
            aria-invalid={!!error} aria-describedby={describedBy('email', error)} />
        </FormField>

        <Button type="submit" size="lg" disabled={busy} className="w-full">
          {busy ? 'Sending…' : 'Email me a link'}
        </Button>
      </form>
    </AuthFrame>
  )
}
