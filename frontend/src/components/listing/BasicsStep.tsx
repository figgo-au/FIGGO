import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ImagePlus, X } from 'lucide-react'
import { Notice, Panel } from '@/components/app/page'
import { FormField, textareaClass } from '@/components/FormField'
import { buttonVariants } from '@/components/ui/button-variants'
import { Input } from '@/components/ui/input'
import { Pill } from '@/components/ui/pill'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import type { Business } from '@/lib/businessSetup'
import { describedBy } from '@/lib/forms'
import { basicsFrom, basicsPayload, emptyBasics, validateBasics, type BasicsValues } from '@/lib/productBasics'
import { categoriesFor } from '@/lib/productCategories'
import {
  LIMITS, MAX_PHOTOS, PHOTO_TYPES, photoProblem, photoUrl, uploadPhoto, type Photo, type Product,
} from '@/lib/products'
import { cn } from '@/lib/utils'
import { StepNav } from './parts'

// Step 1: the basics. "Next" saves the product (so nothing typed is lost), then adds the
// photos chosen here one by one. A photo that fails stays here with the reason, to try
// again; the product is not added twice.

export function BasicsStep({ business, product, onSaved }: {
  business: Business; product: Product | null; onSaved: (product: Product) => void
}) {
  const [values, setValues] = useState<BasicsValues>(() => (product ? basicsFrom(product, business.category) : emptyBasics()))
  const [made, setMade] = useState<Product | null>(product)        // once saved, it's changed, not added again
  const [photos, setPhotos] = useState<Photo[]>(product?.photos ?? [])
  const [files, setFiles] = useState<File[]>([])                   // chosen here, not added yet
  const [fileProblems, setFileProblems] = useState<string[]>([])
  const [submitted, setSubmitted] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState<false | 'saving' | 'photos'>(false)
  const ownCategory = useRef<HTMLInputElement>(null)
  const previews = useMemo(() => files.map(file => URL.createObjectURL(file)), [files])
  useEffect(() => () => previews.forEach(url => URL.revokeObjectURL(url)), [previews])

  const errors = validateBasics(values, photos.length + files.length)
  const shown = (field: keyof typeof errors) => (submitted ? errors[field] : undefined)
  const set = (change: Partial<BasicsValues>) => setValues(v => ({ ...v, ...change }))

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    setSubmitted(true)
    setFormError(null)
    if (Object.keys(errors).length) {
      document.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
      return
    }
    setBusy('saving')
    let saved: Product
    try {
      saved = await api<Product>(made ? `/api/products/${made.id}` : '/api/products', {
        method: made ? 'PUT' : 'POST', json: basicsPayload(values, made ?? undefined),
      })
      setMade(saved)
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message
        : `Couldn't reach ${brand.name}. Check your internet connection and try again.`)
      setBusy(false)
      return
    }
    let added = photos
    const failed: File[] = []
    const problems: string[] = []
    if (files.length) setBusy('photos')
    for (const file of files) {
      try {
        added = [...added, await uploadPhoto(saved.id, file)]
      } catch (error) {
        failed.push(file)
        problems.push(`${file.name}: ${error instanceof Error ? error.message : 'it couldn’t be added.'}`)
      }
    }
    if (failed.length) {
      setPhotos(added)
      setFiles(failed)
      setFileProblems([...problems, 'Your other details are saved. Try these again, or remove them.'])
      setBusy(false)
      return
    }
    onSaved({ ...saved, photos: added })
  }

  function choose(list: FileList | null) {
    const kept = [...files]
    const problems: string[] = []
    for (const file of Array.from(list ?? [])) {
      const problem = photos.length + kept.length >= MAX_PHOTOS
        ? `Up to ${MAX_PHOTOS} photos: ${file.name} wasn’t added.` : photoProblem(file)
      if (problem) problems.push(problem)
      else kept.push(file)
    }
    setFiles(kept)
    setFileProblems(problems)
  }

  async function removeSaved(photo: Photo) {
    if (!made || !window.confirm('Remove this photo from the product?')) return
    try {
      await api(`/api/products/${made.id}/photos/${photo.id}`, { method: 'DELETE' })
      setPhotos(ps => ps.filter(p => p.id !== photo.id))
    } catch (error) {
      setFileProblems([error instanceof Error ? error.message : 'That photo couldn’t be removed.'])
    }
  }

  const categoryInvalid = !!shown('category')
  const thumbnails = [
    ...photos.map(p => ({ key: p.id, src: made ? photoUrl(made.id, p.id) : '', name: 'saved photo', remove: () => void removeSaved(p) })),
    ...files.map((file, i) => ({ key: previews[i], src: previews[i], name: file.name, remove: () => setFiles(fs => fs.filter((_, n) => n !== i)) })),
  ]

  return (
    <form onSubmit={submit} noValidate className="space-y-6">
      {formError && <Notice>{formError}</Notice>}

      <Panel title="The basics">
        <div className="space-y-5">
          <FormField id="name" label="Product name" error={shown('name')}>
            <Input id="name" value={values.name} onChange={e => set({ name: e.target.value })} maxLength={LIMITS.name + 20}
              autoComplete="off" aria-invalid={!!shown('name')} aria-describedby={describedBy('name', shown('name'))} />
          </FormField>

          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">Category</legend>
            <div className="flex flex-wrap gap-2 pt-2">
              {categoriesFor(business.category).map(c => (
                <Chip key={c} checked={!values.ownCategory && values.category === c} invalid={categoryInvalid && !values.ownCategory}
                  onChange={() => set({ category: c, ownCategory: false })}>{c}</Chip>
              ))}
              <Chip checked={values.ownCategory} invalid={categoryInvalid && !values.ownCategory}
                onChange={() => {
                  set({ ownCategory: true, category: '' })
                  requestAnimationFrame(() => ownCategory.current?.focus())
                }}>Something else</Chip>
            </div>
            {values.ownCategory && (
              <Input ref={ownCategory} aria-label="Your category" placeholder="For example: Gift hampers" value={values.category}
                onChange={e => set({ category: e.target.value })} maxLength={LIMITS.category + 20} className="mt-2"
                aria-invalid={categoryInvalid} aria-describedby={categoryInvalid ? 'category-error' : undefined} />
            )}
            {shown('category') && <p id="category-error" className="text-sm text-destructive">{shown('category')}</p>}
          </fieldset>

          <div className="sm:max-w-xs">
            <FormField id="price" label="Price" error={shown('price')} hint="Exactly as you’d show it: $25, From $45, Auction.">
              <Input id="price" value={values.price} onChange={e => set({ price: e.target.value })} maxLength={LIMITS.price_text + 10}
                autoComplete="off" aria-invalid={!!shown('price')} aria-describedby={describedBy('price', shown('price'), 'hint')} />
            </FormField>
          </div>
        </div>
      </Panel>

      <Panel title="Photos" description={`At least one clear photo, up to ${MAX_PHOTOS}. ${brand.name} makes your pictures and reel from it, so they show your real product. We remove the location your phone saves inside photos.`}>
        <div className="space-y-4">
          {thumbnails.length > 0 && (
            <ul className="grid grid-cols-3 gap-3 sm:grid-cols-5">
              {thumbnails.map((t, i) => (
                <li key={t.key} className="relative overflow-hidden rounded-2xl border bg-muted">
                  <img src={t.src} alt={i === 0 ? 'Cover photo' : `Photo ${i + 1}`} className="aspect-square w-full object-cover" />
                  {i === 0 && <Pill className="absolute bottom-1.5 left-1.5 bg-card/95 text-foreground shadow-sm">Cover</Pill>}
                  <button type="button" aria-label={`Remove ${i === 0 ? 'the cover photo' : `photo ${i + 1}`}`} onClick={t.remove}
                    className="absolute top-1.5 right-1.5 grid size-8 place-items-center rounded-full bg-card/95 text-foreground shadow-sm hover:bg-card focus-visible:outline-2 focus-visible:outline-ring pointer-coarse:size-10">
                    <X aria-hidden="true" className="size-4" />
                  </button>
                </li>
              ))}
            </ul>
          )}
          {fileProblems.length > 0 && (
            <ul role="alert" className="space-y-1 rounded-2xl bg-error-soft px-4 py-3 text-sm text-destructive">
              {fileProblems.map((p, i) => <li key={i}>{p}</li>)}
            </ul>
          )}
          {thumbnails.length < MAX_PHOTOS && (
            <label className={buttonVariants({ variant: 'outline', className: 'cursor-pointer has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring' })}>
              <ImagePlus aria-hidden="true" className="size-4" />{thumbnails.length ? 'Add more photos' : 'Choose photos'}
              <input type="file" multiple accept={PHOTO_TYPES.join(',')} className="sr-only" disabled={!!busy}
                aria-invalid={!!shown('photos')} aria-describedby={shown('photos') ? 'photos-error' : undefined}
                onChange={e => { choose(e.target.files); e.target.value = '' }} />
            </label>
          )}
          {shown('photos') && <p id="photos-error" className="text-sm text-destructive">{shown('photos')}</p>}
        </div>
      </Panel>

      <Panel title="About it (optional)" description="In your own words. FIGGO’s AI only ever uses what you write here.">
        <FormField id="description" label="Description" error={shown('description')}>
          <textarea id="description" value={values.description} onChange={e => set({ description: e.target.value })}
            className={textareaClass} aria-invalid={!!shown('description')} aria-describedby={describedBy('description', shown('description'))} />
        </FormField>
      </Panel>

      <StepNav next="Next: Pictures" busy={busy === 'saving' ? 'Saving…' : busy === 'photos' ? 'Adding photos…' : false}
        back={
          <Link to={made ? `/products/${made.id}` : '/products'} className={buttonVariants({ variant: 'ghost', size: 'lg' })}>Cancel</Link>
        } />
    </form>
  )
}

// One category to tap: a round button, hidden, inside a pill.
function Chip({ checked, invalid, onChange, children }: {
  checked: boolean; invalid?: boolean; onChange: () => void; children: string
}) {
  return (
    <label className={cn('inline-flex min-h-9 cursor-pointer items-center rounded-full border bg-card px-3.5 text-sm font-medium transition-colors hover:border-primary/40 has-checked:border-primary has-checked:bg-leaf-soft has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring pointer-coarse:min-h-11',
      invalid && 'border-destructive/50')}>
      <input type="radio" name="category" checked={checked} onChange={onChange} className="sr-only"
        aria-invalid={invalid || undefined} aria-describedby={invalid ? 'category-error' : undefined} />
      {children}
    </label>
  )
}
