import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import {
  BUSINESS_NAME_MAX, CATEGORIES, myBusiness, validateBusiness,
  type BusinessValues,
} from '@/lib/businessSetup'
import { AuthFrame, FormError } from './auth/AuthFrame'

// Business set-up: after the first login, name the business and say what kind it is.
// Everything FIGGO stores (linked accounts, products) then belongs to that business.

export function SetupPage() {
  const navigate = useNavigate()
  const [values, setValues] = useState<BusinessValues>({ name: '', category: '' })
  const [submitted, setSubmitted] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const nameInput = useRef<HTMLInputElement | null>(null)
  const categoryInput = useRef<HTMLSelectElement | null>(null)

  // Not logged in: log in first. Already set up: nothing to do here.
  useEffect(() => {
    const controller = new AbortController()
    myBusiness(controller.signal)
      .then(business => { if (business) navigate('/products', { replace: true }) })
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) navigate('/login', { replace: true })
      })
    return () => controller.abort()
  }, [navigate])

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
      navigate('/products', { replace: true })
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) return navigate('/products', { replace: true })
      setFormError(err instanceof ApiError ? err.message
        : `Couldn't reach ${brand.name}. Check your internet connection and try again.`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthFrame title="Set up your business" subtitle="Two quick questions, then you’re in.">
      <form onSubmit={submit} noValidate className="space-y-5">
        {formError && <FormError>{formError}</FormError>}

        <div className="space-y-2">
          <Label htmlFor="name">What’s your business called?</Label>
          <Input id="name" name="organization" autoComplete="organization" ref={nameInput}
            maxLength={BUSINESS_NAME_MAX + 20} value={values.name}
            onChange={e => setValues(v => ({ ...v, name: e.target.value }))}
            aria-invalid={!!shown('name')} aria-describedby={shown('name') ? 'name-error' : undefined}
            className="h-10" />
          {shown('name') && <p id="name-error" className="text-sm text-destructive">{shown('name')}</p>}
        </div>

        <div className="space-y-2">
          <Label htmlFor="category">What kind of business is it?</Label>
          <select id="category" name="category" ref={categoryInput} value={values.category}
            onChange={e => setValues(v => ({ ...v, category: e.target.value as BusinessValues['category'] }))}
            aria-invalid={!!shown('category')} aria-describedby={shown('category') ? 'category-error' : undefined}
            className="h-10 w-full rounded-lg border border-input bg-transparent px-2.5 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive sm:text-sm dark:bg-input/30">
            <option value="" disabled>Choose one</option>
            {CATEGORIES.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
          {shown('category') && <p id="category-error" className="text-sm text-destructive">{shown('category')}</p>}
        </div>

        <Button type="submit" disabled={busy} className="h-10 w-full">
          {busy ? 'Setting up…' : 'Continue'}
        </Button>
      </form>
    </AuthFrame>
  )
}
