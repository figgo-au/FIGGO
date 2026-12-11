import { useEffect, useSyncExternalStore } from 'react'
import { api } from '@/lib/api'

// FIGGO's templates: the looks an owner browses (like a stock-photo site) and chooses for a
// picture or a reel. They come from the server (GET /api/templates; the list is
// backend/agent/templates.json), each with an example photo (Unsplash) or video (Pixabay)
// and its maker's credit. The prompt writer follows the chosen one's look.
//
// One catalogue for the whole page, kept here: it starts with the built-in templates (the
// ids every saved plan uses), so everything works before the list arrives, and is replaced
// once it does. useTemplates() loads it and re-renders when it changes.

export type Use = 'profile' | 'post' | 'reel'

export type Example = {
  type: 'photo' | 'video'
  site: 'Unsplash' | 'Pixabay'
  src: string                     // the photo, or the video (MP4)
  thumb?: string | null           // a smaller photo for the gallery
  poster?: string | null          // a video's still
  width?: number | null
  height?: number | null
  alt?: string | null
  credit: string                  // who took it
  credit_url?: string | null
  source_url: string              // its page on Unsplash or Pixabay
}

export type Template = {
  id: string
  kind: 'picture' | 'reel'
  use: Use
  name: string
  blurb: string
  categories: string[]            // none: suits anything
  needs_offer?: boolean | null
  sketch?: string | null          // the drawing shown when there is no example
  motion?: string | null          // a reel's movement, for its drawn preview
  example: Example | null
}

export type Catalogue = { categories: Record<string, string>; templates: Template[] }

const built = (id: string, use: Use, name: string, blurb: string, extra: Partial<Template> = {}): Template =>
  ({ id, kind: use === 'reel' ? 'reel' : 'picture', use, name, blurb, categories: [], example: null, ...extra })

// The built-in templates: what the page shows until the list arrives (or if it can't load).
export const BUILT_IN: Catalogue = {
  categories: {},
  templates: [
    built('clean_studio', 'profile', 'Clean studio', 'On a plain, bright background, like a shop photo.', { sketch: 'studio' }),
    built('natural_setting', 'profile', 'In a setting', 'On a surface that suits it, in soft light.', { sketch: 'setting' }),
    built('flat_lay', 'profile', 'Flat lay', 'Seen from above, with a few simple props.', { sketch: 'flatlay' }),
    built('close_up', 'profile', 'Close-up', 'The details and texture, up close.', { sketch: 'closeup' }),
    built('hero_poster', 'post', 'Hero poster', 'What you sell, big and bold, with its name.', { sketch: 'hero' }),
    built('sale_post', 'post', 'Sale post', 'Your offer, front and centre.', { sketch: 'sale', needs_offer: true }),
    built('lifestyle', 'post', 'Lifestyle', 'In a scene that suits it.', { sketch: 'lifestyle' }),
    built('product_info', 'post', 'Key points', 'What you sell, with a few key points.', { sketch: 'info' }),
    built('new_arrival', 'post', 'New arrival', 'Tells people it has just arrived.', { sketch: 'new' }),
    built('slow_push_in', 'reel', 'Slow push-in', 'The camera moves slowly closer to it.', { motion: 'push' }),
    built('gentle_turn', 'reel', 'Gentle turn', 'It turns a little, as if on a display stand.', { motion: 'turn' }),
    built('light_sweep', 'reel', 'Light sweep', 'A soft band of light glides across it.', { motion: 'sweep' }),
    built('soft_reveal', 'reel', 'Soft reveal', 'It comes into focus from a soft blur.', { motion: 'reveal' }),
    built('float', 'reel', 'Float', 'It floats gently above a clean background.', { motion: 'float' }),
    built('scene_pan', 'reel', 'Scene pan', 'The camera glides past it, in a setting that suits it.', { motion: 'pan' }),
  ],
}

type State = { catalogue: Catalogue; status: 'built-in' | 'loading' | 'ready' | 'failed' }

let state: State = { catalogue: BUILT_IN, status: 'built-in' }
const listeners = new Set<() => void>()

const setState = (next: State) => {
  state = next
  listeners.forEach(l => l())
}

export const getCatalogue = (): Catalogue => state.catalogue

// For tests, and for a list that arrived another way.
export function setCatalogue(catalogue: Catalogue): void {
  setState({ catalogue, status: 'ready' })
}

export function resetCatalogue(): void {
  setState({ catalogue: BUILT_IN, status: 'built-in' })
}

function load(): void {
  if (state.status === 'loading' || state.status === 'ready') return
  setState({ ...state, status: 'loading' })
  api<Catalogue>('/api/templates')
    .then(catalogue => setState({ catalogue, status: 'ready' }))
    .catch(() => setState({ ...state, status: 'failed' }))
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

// The catalogue, loaded once for the page; `status` is 'failed' if the list couldn't load
// (the built-in templates are still there), and `retry` asks again.
export function useTemplates() {
  const current = useSyncExternalStore(subscribe, () => state)
  useEffect(() => { load() }, [])
  return { ...current, retry: () => { if (state.status === 'failed') { setState({ ...state, status: 'built-in' }); load() } } }
}

// --- Looking things up -------------------------------------------------------------------

export const templatesFor = (use: Use, catalogue = getCatalogue()): Template[] =>
  catalogue.templates.filter(t => t.use === use)

export const findTemplate = (id: string | null | undefined, catalogue = getCatalogue()): Template | undefined =>
  id ? catalogue.templates.find(t => t.id === id) : undefined

export const categoryName = (id: string, catalogue = getCatalogue()): string => catalogue.categories[id] ?? id

// The gallery's search and filter: words match the name, the blurb and the category names;
// a category keeps the templates for it and those that suit anything.
export function filterTemplates(list: Template[], { query = '', category = null as string | null } = {},
  catalogue = getCatalogue()): Template[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  return list.filter(t => {
    if (category && t.categories.length && !t.categories.includes(category)) return false
    if (!words.length) return true
    const text = [t.name, t.blurb, ...t.categories.map(c => categoryName(c, catalogue))].join(' ').toLowerCase()
    return words.every(w => text.includes(w))
  })
}

// The categories that have templates for this use, in the catalogue's order.
export function categoriesFor(use: Use, catalogue = getCatalogue()): [string, string][] {
  const used = new Set(templatesFor(use, catalogue).flatMap(t => t.categories))
  return Object.entries(catalogue.categories).filter(([id]) => used.has(id))
}
