import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { PasswordInput } from '@/components/PasswordInput'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { brand } from '@/config/brand'
import { APP_HOME } from '@/config/nav'
import { ApiError, api } from '@/lib/api'
import { myBusiness } from '@/lib/businessSetup'
import {
  emailFromState, safeNext, validateLogin, type LoginField, type LoginValues,
} from '@/lib/loginForm'
import { AuthFrame, FormError, textLink } from './AuthFrame'

// Log in (FIGG-6). The server sets the session in httpOnly cookies; this page never sees a
// token. After logging in, the home page.

const FIELD_ORDER: LoginField[] = ['email', 'password']

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  // The email already typed on the sign-up or forgotten-password page, if they came from there.
  const [values, setValues] = useState<LoginValues>(
    () => ({ email: emailFromState(location.state), password: '' }))
  // Messages show once the person has pressed the button, not while they type.
  const [submitted, setSubmitted] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [passwordShown, setPasswordShown] = useState(false)
  const inputs = useRef<Partial<Record<LoginField, HTMLInputElement | null>>>({})

  const errors = validateLogin(values)
  const shown = (field: LoginField) => (submitted ? errors[field] : undefined)
  const change = (field: LoginField) => (e: { target: { value: string } }) =>
    setValues(v => ({ ...v, [field]: e.target.value }))

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return                                   // no double submits
    setSubmitted(true)
    setFormError(null)
    const firstBad = FIELD_ORDER.find(f => errors[f])
    if (firstBad) {                                    // missing fields: nothing is sent
      inputs.current[firstBad]?.focus()
      return
    }
    setBusy(true)
    try {
      await api('/api/auth/login', {
        method: 'POST', json: { email: values.email.trim(), password: values.password },
      })
      // First login: name the business. If the server can't say, the home page will.
      const business = await myBusiness().catch(() => undefined)
      // Sent here to log in on the way back from Instagram (M3): go back and finish. A full
      // page load, since it may be a server address (/api/...). Only FIGGO's own paths.
      const next = safeNext(new URLSearchParams(window.location.search).get('next'))
      if (next && business) {
        window.location.assign(next)
        return
      }
      navigate(business === null ? '/setup' : APP_HOME, { replace: true })
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message
        : `Couldn't reach ${brand.name}. Check your internet connection and try again.`)
    } finally {
      setBusy(false)
    }
  }

  const signupLink = <>New to {brand.name}? <Link to="/signup" className={textLink}>Create an account</Link></>

  return (
    <AuthFrame title="Log in" subtitle={`Welcome back to ${brand.name}.`} footer={signupLink}>
      <form onSubmit={submit} noValidate className="space-y-5">
        {formError && <FormError>{formError}</FormError>}

        <Field id="email" label="Email" error={shown('email')}>
          <Input id="email" name="email" type="email" autoComplete="email" inputMode="email"
            ref={el => { inputs.current.email = el }}
            value={values.email} onChange={change('email')}
            aria-invalid={!!shown('email')} aria-describedby={shown('email') ? 'email-error' : undefined} />
        </Field>

        <Field id="password" label="Password" error={shown('password')}
          aside={<Link to="/forgot-password" state={{ email: values.email.trim() }} className={textLink}>
            Forgot your password?
          </Link>}>
          <PasswordInput id="password" name="password" autoComplete="current-password"
            ref={el => { inputs.current.password = el }}
            shown={passwordShown} onShownChange={setPasswordShown}
            value={values.password} onChange={change('password')}
            aria-invalid={!!shown('password')}
            aria-describedby={shown('password') ? 'password-error' : undefined} />
        </Field>

        <Button type="submit" size="lg" disabled={busy} className="w-full">
          {busy ? 'Logging in…' : 'Log in'}
        </Button>
      </form>
    </AuthFrame>
  )
}

function Field({ id, label, error, aside, children }:
  { id: string; label: string; error?: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {error && <p id={`${id}-error`} className="text-sm text-destructive">{error}</p>}
      {/* After the field, so Tab goes from the email straight to the password. */}
      {aside && <p className="text-right text-sm">{aside}</p>}
    </div>
  )
}
