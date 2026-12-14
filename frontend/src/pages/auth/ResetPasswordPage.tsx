import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { FormField } from '@/components/FormField'
import { PasswordInput } from '@/components/PasswordInput'
import { Button } from '@/components/ui/button'
import { buttonVariants } from '@/components/ui/button-variants'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import { describedBy } from '@/lib/forms'
import { readResetLink } from '@/lib/passwordReset'
import {
  serverFieldErrors, validatePasswords, type PasswordErrors, type PasswordValues,
} from '@/lib/signupForm'
import { AuthFrame, FormError, textLink } from './AuthFrame'

// Forgotten password, step 2 (FIGG-6): the emailed link opens this page with a short-lived
// sign-in after the # (lib/passwordReset.ts). The person types a new password twice; the
// server sets it and logs the account out everywhere; then they log in with it.

type Field = keyof PasswordValues
const FIELD_ORDER: Field[] = ['password', 'confirmPassword']
const HINT = 'At least 8 characters.'

export function ResetPasswordPage() {
  const location = useLocation()
  const navigate = useNavigate()
  // Read once, then the address is cleaned (below), so the sign-in doesn't stay in the
  // browser's history or get copied along with the address.
  const [link] = useState(() => readResetLink(location.hash, location.search))
  const [expired, setExpired] = useState(false)
  const [done, setDone] = useState(false)
  useEffect(() => {
    if (location.hash || location.search) navigate(location.pathname, { replace: true })
  }, [location.hash, location.search, location.pathname, navigate])

  if (done) {
    return (
      <AuthFrame title="Your password is changed"
        subtitle="Log in with your new password. To be safe, we've logged your account out everywhere else.">
        <Link to="/login" className={buttonVariants({ size: 'lg', className: 'w-full' })}>Log in</Link>
      </AuthFrame>
    )
  }
  if (link.kind === 'expired' || expired) {
    return (
      <AuthFrame title="This link has expired"
        subtitle="A link to reset your password works once, and only for a short time. Ask for a new one.">
        <Link to="/forgot-password" className={buttonVariants({ size: 'lg', className: 'w-full' })}>Email me a new link</Link>
      </AuthFrame>
    )
  }
  if (link.kind === 'missing') {
    return (
      <AuthFrame title="Reset your password"
        subtitle="To choose a new password, open the link we emailed you. No email? Ask for one.">
        <Link to="/forgot-password" className={buttonVariants({ size: 'lg', className: 'w-full' })}>Email me a link</Link>
      </AuthFrame>
    )
  }
  return <NewPasswordForm token={link.token} onExpired={() => setExpired(true)} onDone={() => setDone(true)} />
}

function NewPasswordForm({ token, onExpired, onDone }:
  { token: string; onExpired: () => void; onDone: () => void }) {
  const [values, setValues] = useState<PasswordValues>({ password: '', confirmPassword: '' })
  const [submitted, setSubmitted] = useState(false)
  const [serverErrors, setServerErrors] = useState<PasswordErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [passwordsShown, setPasswordsShown] = useState(false)
  const inputs = useRef<Partial<Record<Field, HTMLInputElement | null>>>({})

  const errors = validatePasswords(values)
  const shown = (field: Field) => (submitted ? errors[field] : undefined) ?? serverErrors[field]

  const change = (field: Field) => (e: { target: { value: string } }) => {
    setValues(v => ({ ...v, [field]: e.target.value }))
    setServerErrors(s => ({ ...s, [field]: undefined }))   // it was about the old value
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return                                   // no double submits
    setSubmitted(true)
    setFormError(null)
    const firstBad = FIELD_ORDER.find(f => errors[f])
    if (firstBad) {
      inputs.current[firstBad]?.focus()
      return
    }
    setBusy(true)
    try {
      await api('/api/auth/reset-password', { method: 'POST', json: { token, password: values.password } })
      onDone()
    } catch (err) {
      if (!(err instanceof ApiError)) {
        setFormError(`Couldn't reach ${brand.name}. Check your internet connection and try again.`)
      } else if (serverFieldErrors(err.detail).password) {
        setServerErrors({ password: serverFieldErrors(err.detail).password })
        inputs.current.password?.focus()
      } else if (err.status === 400) {
        onExpired()                                    // the link's sign-in was refused
      } else {
        setFormError(err.message)
      }
    } finally {
      setBusy(false)
    }
  }

  const passwordError = shown('password')
  const confirmError = shown('confirmPassword')
  const loginLink = <>Remembered it? <Link to="/login" className={textLink}>Log in</Link></>

  return (
    <AuthFrame title="Choose a new password" subtitle={`For your ${brand.name} account.`} footer={loginLink}>
      <form onSubmit={submit} noValidate className="space-y-5">
        {formError && <FormError>{formError}</FormError>}

        <FormField id="password" label="New password" error={passwordError} hint={HINT}>
          <PasswordInput id="password" name="password" autoComplete="new-password"
            ref={el => { inputs.current.password = el }}
            shown={passwordsShown} onShownChange={setPasswordsShown}
            value={values.password} onChange={change('password')}
            aria-invalid={!!passwordError} aria-describedby={describedBy('password', passwordError, HINT)} />
        </FormField>

        <FormField id="confirmPassword" label="Confirm new password" error={confirmError}>
          <PasswordInput id="confirmPassword" name="confirmPassword" autoComplete="new-password"
            ref={el => { inputs.current.confirmPassword = el }}
            shown={passwordsShown} onShownChange={setPasswordsShown}
            value={values.confirmPassword} onChange={change('confirmPassword')}
            aria-invalid={!!confirmError} aria-describedby={describedBy('confirmPassword', confirmError)} />
        </FormField>

        <Button type="submit" size="lg" disabled={busy} className="w-full">
          {busy ? 'Saving…' : 'Save new password'}
        </Button>
      </form>
    </AuthFrame>
  )
}
