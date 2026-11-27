import { useRef, useState } from 'react'
import { ImagePlus, LoaderCircle, X } from 'lucide-react'
import { Panel } from '@/components/app/page'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { api } from '@/lib/api'
import {
  MAX_PHOTOS, PHOTO_TYPES, photoProblem, photoUrl, uploadPhoto, type Photo,
} from '@/lib/products'

// A product's photos: shown, added (several at once, one upload each) and removed. The
// first is the cover. On an iPhone, the photo picker hands over JPEGs, because HEIC isn't
// in the list of types we accept.

export function ProductPhotos({ productId, photos: initial, problems: initialProblems = [] }:
  { productId: string; photos: Photo[]; problems?: string[] }) {
  const [photos, setPhotos] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [problems, setProblems] = useState<string[]>(initialProblems)
  const input = useRef<HTMLInputElement>(null)

  async function add(files: FileList | null) {
    if (!files?.length) return
    setBusy(true)
    setProblems([])
    const found: string[] = []
    let current = photos
    for (const file of Array.from(files)) {
      if (current.length >= MAX_PHOTOS) {
        found.push(`Up to ${MAX_PHOTOS} photos: ${file.name} wasn’t added.`)
        continue
      }
      const problem = photoProblem(file)
      if (problem) {
        found.push(problem)
        continue
      }
      try {
        current = [...current, await uploadPhoto(productId, file)]
        setPhotos(current)
      } catch (error) {
        found.push(`${file.name}: ${error instanceof Error ? error.message : 'it couldn’t be added.'}`)
      }
    }
    setProblems(found)
    setBusy(false)
    if (input.current) input.current.value = ''          // the same file can be chosen again
  }

  async function remove(photo: Photo) {
    if (!window.confirm('Remove this photo?')) return
    try {
      await api(`/api/products/${productId}/photos/${photo.id}`, { method: 'DELETE' })
      setPhotos(ps => ps.filter(p => p.id !== photo.id))
    } catch (error) {
      setProblems([error instanceof Error ? error.message : 'That photo couldn’t be removed.'])
    }
  }

  return (
    <Panel id="photos" title="Photos" description={<>
      One or two clear photos are enough (up to {MAX_PHOTOS}). They’re shown as they are:
      we only make them smaller and remove the location your phone saves inside them.
    </>}>
      <div className="space-y-4">

      {photos.length > 0 && (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {photos.map((photo, i) => (
            <li key={photo.id} className="relative overflow-hidden rounded-2xl border bg-muted">
              <img src={photoUrl(productId, photo.id)} alt={i === 0 ? 'Cover photo' : `Photo ${i + 1}`}
                className="aspect-square w-full object-cover" />
              {i === 0 && <Pill className="absolute top-2 left-2 bg-card/95 text-foreground shadow-sm">Cover</Pill>}
              <button type="button" onClick={() => void remove(photo)} aria-label={`Remove ${i === 0 ? 'the cover photo' : `photo ${i + 1}`}`}
                className="absolute top-2 right-2 grid size-8 place-items-center rounded-full bg-card/95 text-foreground shadow-sm hover:bg-card focus-visible:outline-2 focus-visible:outline-ring pointer-coarse:size-10">
                <X aria-hidden className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {problems.length > 0 && (
        <ul role="alert" className="space-y-1 rounded-2xl bg-error-soft px-4 py-3 text-sm text-destructive">
          {problems.map((p, i) => <li key={i}>{p}</li>)}
        </ul>
      )}

      {photos.length < MAX_PHOTOS && (
        <label className={buttonVariants({ variant: 'outline', className: 'cursor-pointer has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ring' })}>
          {busy ? <LoaderCircle aria-hidden className="size-4 animate-spin" /> : <ImagePlus aria-hidden className="size-4" />}
          {busy ? 'Adding…' : photos.length ? 'Add more photos' : 'Add photos'}
          <input ref={input} type="file" multiple accept={PHOTO_TYPES.join(',')} disabled={busy}
            onChange={e => void add(e.target.files)} className="sr-only" />
        </label>
      )}
      </div>
    </Panel>
  )
}
