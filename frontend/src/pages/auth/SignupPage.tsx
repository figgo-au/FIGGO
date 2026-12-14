import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { PasswordInput } from '@/components/PasswordInput'
import { Button } from '@/components/ui/button'
import { buttonVariants } from '@/components/ui/button-variants'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import {
  NAME_MAX, serverFieldErrors, validateSignup,
  type SignupErrors, type SignupField, type SignupValues,
} from '@/lib/signupForm'
import { AuthFrame, FormError, textLink } from './AuthFrame'

type SignupResult = { confirm_email: boolean; message: string }

const EMPTY: SignupValues = { name: '', email: '', password: '', confirmPassword: '' }
const FIELD_ORDER: SignupField[] = ['name', 'email', 'password', 'confirmPassword']

export function SignupPage() {
  const [values, setValues] = useState<SignupValues>(EMPTY)
  // A field's message shows once the person has left that field, or pressed the button.
  const [touched, setTouched] = useState<Partial<Record<SignupField, boolean>>>({})
  const [submitted, setSubmitted] = useState(false)
  const [serverErrors, setServerErrors] = useState<SignupErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [passwordsShown, setPasswordsShown] = useState(false)
  const [done, setDone] = useState<{ result: SignupResult; email: string } | null>(null)
  // The server said this email already has an account: offer logging in or a reset.
  const [emailTaken, setEmailTaken] = useState(false)
  const inputs = useRef<Partial<Record<SignupField, HTMLInputElement | null>>>({})

  const errors = validateSignup(values)
  const shown = (field: SignupField) =>
    (submitted || touched[field]) ? (errors[field] ?? serverErrors[field]) : serverErrors[field]

  const change = (field: SignupField) => (e: { target: { value: string } }) => {
    setValues(v => ({ ...v, [field]: e.target.value }))
    // A server message was about the old value; editing the field clears it.
    setServerErrors(s => ({ ...s, [field]: undefined }))
    if (field === 'email') setEmailTaken(false)
  }
  const leave = (field: SignupField) => () => setTouched(t => ({ ...t, [field]: true }))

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
    const email = values.email.trim()
    try {
      const result = await api<SignupResult>('/api/auth/signup', {
        method: 'POST',
        json: { name: values.name.trim(), email, password: values.password },
      })
      setDone({ result, email })
    } catch (err) {
      if (err instanceof ApiError) {
        const fields = serverFieldErrors(err.detail)
        setServerErrors(fields)
        setEmailTaken(err.status === 409)
        const first = FIELD_ORDER.find(f => fields[f])
        if (first) inputs.current[first]?.focus()
        else setFormError(err.message)
      } else {
        setFormError(`Couldn't reach ${brand.name}. Check your internet connection and try again.`)
      }
    } finally {
      setBusy(false)
    }
  }

  if (done) {
    return <CheckEmail result={done.result} email={done.email}
      onStartOver={() => { setDone(null); setValues(EMPTY); setTouched({}); setSubmitted(false) }} />
  }

  const loginLink = <>Already have an account? <Link to="/login" className={textLink}>Log in</Link></>

  return (
    <AuthFrame title="Create your account" subtitle={`Start using ${brand.name} in a few minutes.`} footer={loginLink}>
      <form onSubmit={submit} noValidate className="space-y-5">
        {formError && <FormError>{formError}</FormError>}

        <Field id="name" label="Your name" error={shown('name')}>
          <Input id="name" name="name" autoComplete="name" maxLength={NAME_MAX + 20}
            ref={el => { inputs.current.name = el }}
            value={values.name} onChange={change('name')} onBlur={leave('name')}
            aria-invalid={!!shown('name')} aria-describedby={shown('name') ? 'name-error' : undefined} />
        </Field>

        <Field id="email" label="Email" error={shown('email')}
          after={emailTaken && serverErrors.email && (
            <p className="text-sm text-muted-foreground">
              <Link to="/login" state={{ email: values.email.trim() }} className={textLink}>Log in</Link>
              {' '}instead, or{' '}
              <Link to="/forgot-password" state={{ email: values.email.trim() }} className={textLink}>reset your password</Link>
              {' '}if you've forgotten it.
            </p>
          )}>
          <Input id="email" name="email" type="email" autoComplete="email" inputMode="email"
            ref={el => { inputs.current.email = el }}
            value={values.email} onChange={change('email')} onBlur={leave('email')}
            aria-invalid={!!shown('email')} aria-describedby={shown('email') ? 'email-error' : undefined} />
        </Field>

        <Field id="password" label="Password" error={shown('password')}
          hint="At least 8 characters.">
          <PasswordInput id="password" name="password" autoComplete="new-password"
            ref={el => { inputs.current.password = el }}
            shown={passwordsShown} onShownChange={setPasswordsShown}
            value={values.password} onChange={change('password')} onBlur={leave('password')}
            aria-invalid={!!shown('password')}
            aria-describedby={shown('password') ? 'password-error' : 'password-hint'} />
        </Field>

        <Field id="confirmPassword" label="Confirm password" error={shown('confirmPassword')}>
          <PasswordInput id="confirmPassword" name="confirmPassword" autoComplete="new-password"
            ref={el => { inputs.current.confirmPassword = el }}
            shown={passwordsShown} onShownChange={setPasswordsShown}
            value={values.confirmPassword} onChange={change('confirmPassword')} onBlur={leave('confirmPassword')}
            aria-invalid={!!shown('confirmPassword')}
            aria-describedby={shown('confirmPassword') ? 'confirmPassword-error' : undefined} />
        </Field>

        <Button type="submit" size="lg" disabled={busy} className="w-full">
          {busy ? 'Creating your account…' : 'Create account'}
        </Button>
      </form>
    </AuthFrame>
  )
}

function Field({ id, label, error, hint, after, children }:
  { id: string; label: string; error?: string; hint?: string; after?: ReactNode; children: ReactNode }) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {error
        ? <p id={`${id}-error`} className="text-sm text-destructive">{error}</p>
        : hint && <p id={`${id}-hint`} className="text-sm text-muted-foreground">{hint}</p>}
      {after}
    </div>
  )
}

function CheckEmail({ result, email, onStartOver }:
  { result: SignupResult; email: string; onStartOver: () => void }) {
  if (!result.confirm_email) {
    return (
      <AuthFrame title="Your account is ready" subtitle={result.message}>
        <Link to="/login" className={buttonVariants({ size: 'lg', className: 'w-full' })}>Log in</Link>
      </AuthFrame>
    )
  }
  return (
    <AuthFrame title="Check your email"
      subtitle={<>We've sent a link to <strong className="text-foreground">{email}</strong>. Click it to confirm your address, then log in.</>}>
      <div role="status" className="space-y-4 text-sm text-muted-foreground">
        <p>Can't see it? Check your spam or junk folder. It can take a few minutes to arrive.</p>
        <p>
          Wrong address?{' '}
          <button type="button" onClick={onStartOver} className={textLink}>Sign up again</button>
        </p>
        <p><Link to="/login" className={textLink}>Go to log in</Link></p>
      </div>
    </AuthFrame>
  )
}
