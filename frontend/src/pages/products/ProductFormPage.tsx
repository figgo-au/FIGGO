import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ImagePlus, Plus, X } from 'lucide-react'
import { AppLayout } from '@/components/AppLayout'
import { FormField, selectClass, textareaClass } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import type { Business } from '@/lib/businessSetup'
import { describedBy } from '@/lib/forms'
import {
  AVAILABILITY, LIMITS, MAX_PHOTOS, PHOTO_TYPES, emptyProduct, photoProblem, productPayload,
  productValues, uploadPhoto, validateProduct, type CustomField, type Product, type ProductValues,
} from '@/lib/products'

// Add product (/products/new) and Edit product (/products/:id/edit): one form. Fixed fields
// for every business, the usual details for this kind of business already listed (fill
// them in or remove them), and the owner's own details.

export function ProductFormPage() {
  const { id } = useParams()
  return <AppLayout>{business => <ProductForm key={id ?? 'new'} business={business} productId={id} />}</AppLayout>
}

function ProductForm({ business, productId }: { business: Business; productId?: string }) {
  const navigate = useNavigate()
  const [values, setValues] = useState<ProductValues | null>(productId ? null : emptyProduct(business.category))
  const [loadError, setLoadError] = useState<string | null>(null)
  const [submitted, setSubmitted] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState<false | 'saving' | 'photos'>(false)
  // Photos chosen on Add product, uploaded once the product exists. (On Edit, photos are
  // added and removed on the product's page.)
  const [files, setFiles] = useState<File[]>([])
  const [fileProblems, setFileProblems] = useState<string[]>([])
  const previews = useMemo(() => files.map(file => URL.createObjectURL(file)), [files])
  useEffect(() => () => previews.forEach(url => URL.revokeObjectURL(url)), [previews])

  useEffect(() => {
    if (!productId) return
    const controller = new AbortController()
    api<Product>(`/api/products/${productId}`, { signal: controller.signal })
      .then(product => setValues(productValues(product)))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoadError(error instanceof Error ? error.message : 'Something went wrong.')
      })
    return () => controller.abort()
  }, [productId])

  if (loadError) return <p role="alert" className="text-destructive">{loadError}</p>
  if (!values) return <p className="text-muted-foreground">Loading…</p>

  const errors = validateProduct(values)
  const shown = (field: keyof typeof errors) => (submitted ? errors[field] : undefined)
  const set = <K extends keyof ProductValues>(field: K, value: ProductValues[K]) =>
    setValues(v => (v ? { ...v, [field]: value } : v))
  const text = (field: 'name' | 'category' | 'description' | 'price_text' | 'target_audience') =>
    (e: { target: { value: string } }) => set(field, e.target.value)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy || !values) return
    setSubmitted(true)
    setFormError(null)
    if (Object.keys(errors).length) {
      document.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
      return
    }
    setBusy('saving')
    try {
      const saved = await api<Product>(productId ? `/api/products/${productId}` : '/api/products', {
        method: productId ? 'PUT' : 'POST', json: productPayload(values),
      })
      // The product is saved; a photo that fails is reported on its page, to try again there.
      const photoProblems: string[] = []
      if (files.length) setBusy('photos')
      for (const file of files) {
        try {
          await uploadPhoto(saved.id, file)
        } catch (error) {
          photoProblems.push(`${file.name}: ${error instanceof Error ? error.message : 'it couldn’t be added.'}`)
        }
      }
      navigate(`/products/${saved.id}`, { state: photoProblems.length ? { photoProblems } : undefined })
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message
        : `Couldn't reach ${brand.name}. Check your internet connection and try again.`)
      setBusy(false)
    }
  }

  function choose(list: FileList | null) {
    const kept = [...files]
    const problems: string[] = []
    for (const file of Array.from(list ?? [])) {
      const problem = kept.length >= MAX_PHOTOS ? `Up to ${MAX_PHOTOS} photos: ${file.name} wasn’t added.` : photoProblem(file)
      if (problem) problems.push(problem)
      else kept.push(file)
    }
    setFiles(kept)
    setFileProblems(problems)
  }

  const features = values.features
  const custom = values.custom_fields
  const setFeature = (i: number, value: string) => set('features', features.map((f, n) => (n === i ? value : f)))
  const setCustom = (i: number, change: Partial<CustomField>) =>
    set('custom_fields', custom.map((f, n) => (n === i ? { ...f, ...change } : f)))

  return (
    <form onSubmit={submit} noValidate className="mx-auto max-w-2xl space-y-8">
      <div>
        <Link to={productId ? `/products/${productId}` : '/products'} className="text-sm text-muted-foreground hover:text-foreground">
          ← {productId ? 'Back to the product' : 'Products'}
        </Link>
        <h1 className="mt-2 text-2xl font-semibold tracking-[-0.02em]">{productId ? 'Edit product' : 'Add a product'}</h1>
      </div>

      {formError && <p role="alert" className="rounded-md bg-error-soft px-3 py-2.5 text-sm text-destructive">{formError}</p>}

      <Section title="The basics">
        <FormField id="name" label="Product name" error={shown('name')}>
          <Input id="name" value={values.name} onChange={text('name')} maxLength={LIMITS.name + 20}
            aria-invalid={!!shown('name')} aria-describedby={describedBy('name', shown('name'))} className="h-10" />
        </FormField>
        <FormField id="category" label="Kind of product" error={shown('category')} hint="For example: Coffee beans, Candles, Facial serum, House.">
          <Input id="category" value={values.category} onChange={text('category')} maxLength={LIMITS.category + 20}
            aria-invalid={!!shown('category')}
            aria-describedby={describedBy('category', shown('category'), 'hint')} className="h-10" />
        </FormField>
        <div className="grid gap-5 sm:grid-cols-2">
          <FormField id="price" label="Price (optional)" error={shown('price_text')} hint="Exactly as you’d show it: $12, From $45, Auction.">
            <Input id="price" value={values.price_text} onChange={text('price_text')} maxLength={LIMITS.price_text + 10}
              aria-invalid={!!shown('price_text')}
              aria-describedby={describedBy('price', shown('price_text'), 'hint')} className="h-10" />
          </FormField>
          <FormField id="availability" label="Availability (optional)">
            <select id="availability" value={values.availability} className={selectClass}
              onChange={e => set('availability', e.target.value as ProductValues['availability'])}>
              <option value="">Not saying</option>
              {AVAILABILITY.map(a => <option key={a.value} value={a.value}>{a.label}</option>)}
            </select>
          </FormField>
        </div>
      </Section>

      <Section title="About it" note="In your own words. The AI only ever uses what you write here.">
        <FormField id="description" label="Description (optional)" error={shown('description')}>
          <textarea id="description" value={values.description} onChange={text('description')} className={textareaClass}
            aria-invalid={!!shown('description')} aria-describedby={describedBy('description', shown('description'))} />
        </FormField>
        <FormField id="audience" label="Who it’s for (optional)" error={shown('target_audience')} hint="For example: busy parents, gym-goers, first home buyers.">
          <Input id="audience" value={values.target_audience} onChange={text('target_audience')}
            aria-invalid={!!shown('target_audience')}
            aria-describedby={describedBy('audience', shown('target_audience'), 'hint')} className="h-10" />
        </FormField>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">What makes it special (optional)</legend>
          <p className="text-sm text-muted-foreground">One fact per line: “Roasted every week”, “Made in Brisbane”.</p>
          {features.map((feature, i) => (
            <div key={i} className="flex gap-2">
              <Input aria-label={`Point ${i + 1}`} value={feature} onChange={e => setFeature(i, e.target.value)} className="h-10" />
              <RemoveButton label={`Remove point ${i + 1}`} onClick={() => set('features', features.filter((_, n) => n !== i))} />
            </div>
          ))}
          {shown('features') && <p className="text-sm text-destructive">{shown('features')}</p>}
          {features.length < LIMITS.features && (
            <AddButton onClick={() => set('features', [...features, ''])}>Add a point</AddButton>
          )}
        </fieldset>
      </Section>

      <Section title="Details" note="The usual details for your kind of business are listed; fill in the ones that apply. Empty ones aren’t saved.">
        {custom.map((field, i) => (
          <div key={i} className="grid gap-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)_auto]">
            <Input aria-label={`Detail ${i + 1}: name`} placeholder="Name, like Size" value={field.label}
              onChange={e => setCustom(i, { label: e.target.value })} className="h-10" />
            <Input aria-label={`Detail ${i + 1}: ${field.label || 'value'}`} placeholder={field.label ? '' : 'Value, like 250 ml'} value={field.value}
              onChange={e => setCustom(i, { value: e.target.value })} className="h-10" />
            <RemoveButton label={`Remove ${field.label || `detail ${i + 1}`}`} onClick={() => set('custom_fields', custom.filter((_, n) => n !== i))} />
          </div>
        ))}
        {shown('custom_fields') && <p className="text-sm text-destructive">{shown('custom_fields')}</p>}
        {custom.length < LIMITS.custom_fields && (
          <AddButton onClick={() => set('custom_fields', [...custom, { label: '', value: '' }])}>Add your own detail</AddButton>
        )}
      </Section>

      {!productId && (
        <Section title="Photos (optional)" note={`One or two clear photos are enough (up to ${MAX_PHOTOS}). They’re shown as they are: we only make them smaller and remove the location your phone saves inside them.`}>
          {files.length > 0 && (
            <ul className="grid grid-cols-3 gap-3 sm:grid-cols-5">
              {files.map((file, i) => (
                <li key={previews[i]} className="relative overflow-hidden rounded-lg border bg-muted">
                  <img src={previews[i]} alt={file.name} className="aspect-square w-full object-cover" />
                  <button type="button" aria-label={`Remove ${file.name}`} onClick={() => setFiles(files.filter((_, n) => n !== i))}
                    className="absolute right-1 top-1 grid size-7 place-items-center rounded-full bg-background/90 hover:bg-background">
                    <X aria-hidden className="size-4" />
                  </button>
                </li>
              ))}
            </ul>
          )}
          {fileProblems.length > 0 && (
            <ul role="alert" className="space-y-1 text-sm text-destructive">{fileProblems.map((p, i) => <li key={i}>{p}</li>)}</ul>
          )}
          {files.length < MAX_PHOTOS && (
            <label className="inline-flex h-10 cursor-pointer items-center gap-2 rounded-lg border px-4 text-sm font-medium hover:bg-muted has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50">
              <ImagePlus aria-hidden className="size-4" />{files.length ? 'Choose more photos' : 'Choose photos'}
              <input type="file" multiple accept={PHOTO_TYPES.join(',')} className="sr-only"
                onChange={e => { choose(e.target.files); e.target.value = '' }} />
            </label>
          )}
        </Section>
      )}

      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={!!busy} className="h-10 px-5">
          {busy === 'saving' ? 'Saving…' : busy === 'photos' ? 'Adding photos…' : productId ? 'Save changes' : 'Add product'}
        </Button>
        <Link to={productId ? `/products/${productId}` : '/products'}
          className="inline-flex h-10 items-center rounded-lg px-3 text-sm text-muted-foreground hover:text-foreground">
          Cancel
        </Link>
      </div>
    </form>
  )
}

function Section({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="space-y-5 rounded-xl border bg-card p-5 shadow-sm">
      <div>
        <h2 className="font-medium">{title}</h2>
        {note && <p className="mt-1 text-sm text-muted-foreground">{note}</p>}
      </div>
      {children}
    </section>
  )
}

function AddButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" onClick={onClick}
      className="inline-flex items-center gap-1.5 rounded-md text-sm font-medium text-brand hover:underline">
      <Plus aria-hidden className="size-4" />{children}
    </button>
  )
}

function RemoveButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} aria-label={label}
      className="grid size-10 shrink-0 place-items-center rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground">
      <X aria-hidden className="size-4" />
    </button>
  )
}
