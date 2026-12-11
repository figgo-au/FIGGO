import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { AboutForm } from '@/components/about/AboutForm'
import { selectClass } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { brand } from '@/config/brand'
import { APP_HOME } from '@/config/nav'
import { ApiError, api } from '@/lib/api'
import {
  BUSINESS_NAME_MAX, CATEGORIES, myBusiness, validateBusiness,
  type BusinessValues,
} from '@/lib/businessSetup'
import { AuthFrame, FormError } from './auth/AuthFrame'

// Business set-up: after the first login, name the business and say what kind it is.
// Everything FIGGO stores (linked accounts, products) then belongs to that business.
// Step 2 (11 Dec 2026): the About section (logo, what it does, where, who for, how it
// sounds), which the campaign planner reads. It can be skipped and filled in later in
// Settings.

export function SetupPage() {
  const navigate = useNavigate()
  const [values, setValues] = useState<BusinessValues>({ name: '', category: '' })
  const [submitted, setSubmitted] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [step, setStep] = useState<'name' | 'about'>('name')
  const nameInput = useRef<HTMLInputElement | null>(null)
  const categoryInput = useRef<HTMLSelectElement | null>(null)

  // Not logged in: log in first. Already set up: nothing to do here (except step 2, which
  // runs once the business exists).
  useEffect(() => {
    if (step === 'about') return
    const controller = new AbortController()
    myBusiness(controller.signal)
      .then(business => { if (business) navigate(APP_HOME, { replace: true }) })
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) navigate('/login', { replace: true })
      })
    return () => controller.abort()
  }, [navigate, step])

  const errors = validateBusiness(values)
  const shown = (field: keyof BusinessValues) => (submitted ? errors[field] : undefined)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    setSubmitted(true)
    setFormError(null)
    if (errors.name) return nameInput.current?.focus()
    if (errors.category) return categoryInput.current?.focus()
    setBusy(true)
    try {
      await api('/api/business', { method: 'POST', json: { name: values.name.trim(), category: values.category } })
      setStep('about')
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) return navigate(APP_HOME, { replace: true })
      setFormError(err instanceof ApiError ? err.message
        : `Couldn't reach ${brand.name}. Check your internet connection and try again.`)
    } finally {
      setBusy(false)
    }
  }

  if (step === 'about') {
    return (
      <AuthFrame title={`Tell ${brand.name} about ${values.name.trim()}`}
        subtitle="Your logo and a few details make every post sound like you. Skip anything you like; it’s all in Settings later.">
        <AboutForm compact submitLabel="Save and continue" onSaved={() => navigate(APP_HOME, { replace: true })}
          secondary={<Button type="button" variant="ghost" size="lg" onClick={() => navigate(APP_HOME, { replace: true })}>Skip for now</Button>} />
      </AuthFrame>
    )
  }

  return (
    <AuthFrame title="Set up your business" subtitle="Two quick questions, then a few details.">
      <form onSubmit={submit} noValidate className="space-y-5">
        {formError && <FormError>{formError}</FormError>}

        <div className="space-y-2">
          <Label htmlFor="name">What’s your business called?</Label>
          <Input id="name" name="organization" autoComplete="organization" ref={nameInput}
            maxLength={BUSINESS_NAME_MAX + 20} value={values.name}
            onChange={e => setValues(v => ({ ...v, name: e.target.value }))}
            aria-invalid={!!shown('name')} aria-describedby={shown('name') ? 'name-error' : undefined} />
          {shown('name') && <p id="name-error" className="text-sm text-destructive">{shown('name')}</p>}
        </div>

        <div className="space-y-2">
          <Label htmlFor="category">What kind of business is it?</Label>
          <select id="category" name="category" ref={categoryInput} value={values.category}
            onChange={e => setValues(v => ({ ...v, category: e.target.value as BusinessValues['category'] }))}
            aria-invalid={!!shown('category')} aria-describedby={shown('category') ? 'category-error' : undefined}
            className={selectClass}>
            <option value="" disabled>Choose one</option>
            {CATEGORIES.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
          {shown('category') && <p id="category-error" className="text-sm text-destructive">{shown('category')}</p>}
        </div>

        <Button type="submit" size="lg" disabled={busy} className="w-full">
          {busy ? 'Setting up…' : 'Continue'}
        </Button>
      </form>
    </AuthFrame>
  )
}
