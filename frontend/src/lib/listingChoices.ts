// Add product, steps 2 to 4: what FIGGO makes for a product. The places (profile image,
// Instagram, Facebook), the templates for each, the offer for a sale post, and a product
// reel. The owner's choices are saved as the product's waiting request
// (PUT /api/products/{id}/listing-requests/waiting); the server checks the same rules
// (backend/listing_requests.py, ListingRequestIn). The product's page then shows what making
// them costs and makes them on the owner's go-ahead (ListingRequestPanel, lib/making.ts).

// On (5 Dec 2026): the product page shows the cost and a "Make them" button. Off, it only
// says the choices are waiting.
export const MAKING_IS_ON = true

// --- The steps --------------------------------------------------------------------------

export const STEPS = [
  { id: 'basics', label: 'Product' },
  { id: 'pictures', label: 'Pictures' },
  { id: 'reel', label: 'Reel' },
  { id: 'review', label: 'Check' },
] as const

export type StepId = (typeof STEPS)[number]['id']

// The step in the address (?step=reel). A new product always starts with its basics; an
// existing one starts with the pictures, since its basics are saved.
export function stepFrom(param: string | null, hasProduct: boolean): StepId {
  if (!hasProduct) return 'basics'
  return STEPS.some(s => s.id === param) ? (param as StepId) : 'pictures'
}

// --- Templates --------------------------------------------------------------------------
// The team will decide the real templates and make an example of each (Nikhil, 2 Dec 2026).
// Until then a card shows a sketch of the layout. A template's id is what is saved and what
// The agent will look up in its prompt library, so change an id only with the agent's library.

export type Sketch = 'studio' | 'setting' | 'flatlay' | 'closeup' | 'hero' | 'sale' | 'lifestyle' | 'info' | 'new'

export type PictureTemplate = {
  id: string
  name: string
  blurb: string
  sketch: Sketch
  example: string | null          // an example picture's address, once there is one
  needsOffer?: boolean            // shows the owner's offer, so it needs a real one
}

const PROFILE_TEMPLATES: PictureTemplate[] = [
  { id: 'clean_studio', name: 'Clean studio', blurb: 'On a plain, bright background, like a shop photo.', sketch: 'studio', example: null },
  { id: 'natural_setting', name: 'In a setting', blurb: 'On a surface that suits it, in soft light.', sketch: 'setting', example: null },
  { id: 'flat_lay', name: 'Flat lay', blurb: 'Seen from above, with a few simple props.', sketch: 'flatlay', example: null },
  { id: 'close_up', name: 'Close-up', blurb: 'The details and texture, up close.', sketch: 'closeup', example: null },
]

const POST_TEMPLATES: PictureTemplate[] = [
  { id: 'hero_poster', name: 'Hero poster', blurb: 'Your product big and bold, with its name.', sketch: 'hero', example: null },
  { id: 'sale_post', name: 'Sale post', blurb: 'Your offer, front and centre.', sketch: 'sale', example: null, needsOffer: true },
  { id: 'lifestyle', name: 'Lifestyle', blurb: 'In a scene that suits it.', sketch: 'lifestyle', example: null },
  { id: 'product_info', name: 'Product info', blurb: 'Your product with a few key points.', sketch: 'info', example: null },
  { id: 'new_arrival', name: 'New arrival', blurb: 'Tells people it has just arrived.', sketch: 'new', example: null },
]

// --- Places -----------------------------------------------------------------------------

export type PlatformId = 'profile' | 'instagram' | 'facebook'

export type Place = {
  id: PlatformId
  name: string
  blurb: string
  shape: string
  ratio: 'square' | 'portrait'
  maxTemplates: number            // each template chosen makes one picture
  templates: PictureTemplate[]
  notePlaceholder: string
}

export const PLACES: Place[] = [
  {
    id: 'profile', name: 'Profile image', blurb: 'Your product’s main picture, for your shop, website and listings.',
    shape: 'Square', ratio: 'square', maxTemplates: 1, templates: PROFILE_TEMPLATES,
    notePlaceholder: 'For example: on light marble, in soft morning light.',
  },
  {
    id: 'instagram', name: 'Instagram', blurb: 'Posts for your feed.',
    shape: 'Portrait (4:5)', ratio: 'portrait', maxTemplates: 3, templates: POST_TEMPLATES,
    notePlaceholder: 'For example: warm colours and a summery feel.',
  },
  {
    id: 'facebook', name: 'Facebook', blurb: 'Posts for your Page.',
    shape: 'Portrait (4:5)', ratio: 'portrait', maxTemplates: 3, templates: POST_TEMPLATES,
    notePlaceholder: 'For example: bright and cheerful, for families.',
  },
]

export const COMING_SOON = ['Shopify', 'TikTok', 'Google Business', 'WhatsApp status'] as const

export const place = (id: PlatformId): Place => PLACES.find(p => p.id === id) as Place

// --- The reel ---------------------------------------------------------------------------
// Until the team has example videos, a card plays a rough preview of the style's movement
// on the owner's own photo (index.css, "Product reel styles"). Give a style a `video` (and
// a `poster`) and the card plays that instead.

export const REEL_NAME = 'Product reel'

export type Motion = 'push' | 'turn' | 'sweep' | 'reveal' | 'float' | 'pan'

export type ReelTemplate = {
  id: string
  name: string
  blurb: string
  motion: Motion
  video: string | null
  poster: string | null
}

export const REEL_TEMPLATES: ReelTemplate[] = [
  { id: 'slow_push_in', name: 'Slow push-in', blurb: 'The camera moves slowly closer to your product.', motion: 'push', video: null, poster: null },
  { id: 'gentle_turn', name: 'Gentle turn', blurb: 'Your product turns a little, as if on a display stand.', motion: 'turn', video: null, poster: null },
  { id: 'light_sweep', name: 'Light sweep', blurb: 'A soft band of light glides across it.', motion: 'sweep', video: null, poster: null },
  { id: 'soft_reveal', name: 'Soft reveal', blurb: 'It comes into focus from a soft blur.', motion: 'reveal', video: null, poster: null },
  { id: 'float', name: 'Float', blurb: 'It floats gently above a clean background.', motion: 'float', video: null, poster: null },
  { id: 'scene_pan', name: 'Scene pan', blurb: 'The camera glides past it, in a setting that suits it.', motion: 'pan', video: null, poster: null },
]

// How long the reel is, and its shape. Each second uses one of the month's reel credits
// (lib/credits.ts). The same lists as REEL_SECONDS and REEL_SHAPES in the backend's
// listing_requests.py.
export const REEL_SECONDS = [5, 6, 8, 10] as const
export type ReelSeconds = (typeof REEL_SECONDS)[number]
export const REEL_SHAPES = [
  { id: '9:16', name: 'Vertical', use: 'Reels and Stories' },
  { id: '1:1', name: 'Square', use: 'The feed' },
  { id: '16:9', name: 'Wide', use: 'Facebook and websites' },
] as const
export type ReelShape = (typeof REEL_SHAPES)[number]['id']
export const reelShapeName = (id: string) => REEL_SHAPES.find(s => s.id === id)?.name ?? id

// --- The owner's choices ----------------------------------------------------------------

export type PictureChoice = {
  on: boolean
  templates: string[]             // none: FIGGO picks the style
  note: string
  logo: boolean                   // add the logo and business name where it suits
  sameAsInstagram: boolean        // Facebook only
}

export type ListingChoices = {
  pictures: Record<PlatformId, PictureChoice>
  offer: { text: string; confirmed: boolean }
  reel: { on: boolean; template: string | null; note: string; logo: boolean; seconds: ReelSeconds; shape: ReelShape }
}

export const LIMITS = { note: 500, offer: 120 } as const

// The profile image is chosen to start with (Nikhil, 2 Dec 2026), and so is the reel.
// Facebook starts as "same as Instagram", so choosing both makes nothing twice.
export function defaultChoices(): ListingChoices {
  const off = (): PictureChoice => ({ on: false, templates: [], note: '', logo: false, sameAsInstagram: false })
  return {
    pictures: { profile: { ...off(), on: true }, instagram: off(), facebook: { ...off(), sameAsInstagram: true } },
    offer: { text: '', confirmed: false },
    reel: { on: true, template: null, note: '', logo: false, seconds: 6, shape: '9:16' },
  }
}

// Choosing a template: with room for one, it replaces the last; with more, it's added until
// the limit (the page stops further ones); choosing it again removes it.
export function toggleTemplate(chosen: string[], id: string, max: number): string[] {
  if (chosen.includes(id)) return chosen.filter(t => t !== id)
  if (max === 1) return [id]
  return chosen.length >= max ? chosen : [...chosen, id]
}

// Facebook reuses Instagram's pictures only when Instagram is chosen too.
export const sharesInstagram = (c: ListingChoices) => c.pictures.facebook.sameAsInstagram && c.pictures.instagram.on

// How many pictures a place makes: one per template, or one styled by FIGGO.
export function picturesFor(c: ListingChoices, id: PlatformId): number {
  const p = c.pictures[id]
  if (!p.on || (id === 'facebook' && sharesInstagram(c))) return 0
  return Math.max(1, p.templates.length)
}

export const pictureCount = (c: ListingChoices) => PLACES.reduce((n, p) => n + picturesFor(c, p.id), 0)

// A sale post shows the owner's offer, so one chosen anywhere needs it.
export function needsOffer(c: ListingChoices): boolean {
  return PLACES.some(p => picturesFor(c, p.id) > 0 &&
    c.pictures[p.id].templates.some(id => p.templates.find(t => t.id === id)?.needsOffer))
}

export type ChoiceErrors = Partial<Record<'nothing' | 'offer' | 'confirmed' | `note_${PlatformId | 'reel'}`, string>>

const NOTE_TOO_LONG = `Keep it to ${LIMITS.note} characters.`

// Step 2's rules.
export function validatePictures(c: ListingChoices): ChoiceErrors {
  const errors: ChoiceErrors = {}
  for (const p of PLACES) {
    if (picturesFor(c, p.id) > 0 && c.pictures[p.id].note.trim().length > LIMITS.note) errors[`note_${p.id}`] = NOTE_TOO_LONG
  }
  if (needsOffer(c)) {
    const offer = c.offer.text.trim()
    if (!offer) errors.offer = 'Write your offer, exactly as it should appear.'
    else if (offer.length > LIMITS.offer) errors.offer = `Keep it to ${LIMITS.offer} characters.`
    if (!c.offer.confirmed) errors.confirmed = 'Tick this to confirm it’s a real offer.'
  }
  return errors
}

// Step 3's rules, and the one rule for the whole request: something to make.
export function validateReel(c: ListingChoices): ChoiceErrors {
  const errors: ChoiceErrors = {}
  if (c.reel.on && c.reel.note.trim().length > LIMITS.note) errors.note_reel = NOTE_TOO_LONG
  if (!pictureCount(c) && !c.reel.on) errors.nothing = 'Choose at least one picture, or make a reel.'
  return errors
}

export const validateChoices = (c: ListingChoices): ChoiceErrors => ({ ...validatePictures(c), ...validateReel(c) })

// --- To and from the server -------------------------------------------------------------

export type RequestPayload = {
  pictures: { platform: PlatformId; same_as_instagram?: boolean; templates?: string[]; note?: string; logo?: boolean }[]
  offer: { text: string; confirmed: boolean } | null
  reel: { templates: string[]; note: string; logo: boolean; seconds?: number; aspect_ratio?: string } | null
}

export type ListingRequest = {
  id: string
  product_id: string
  status: string                  // 'waiting', then 'making' and 'made' once approved
  choices: RequestPayload
  credits?: { pictures: number; reel_seconds: number }   // what making them would use
  created_at: string
  updated_at: string
}

// What PUT .../listing-requests/waiting sends: only the places chosen, trimmed notes, and
// the offer only when a sale post needs it.
export function requestPayload(c: ListingChoices): RequestPayload {
  return {
    pictures: PLACES.filter(p => c.pictures[p.id].on).map(({ id }) => {
      if (id === 'facebook' && sharesInstagram(c)) return { platform: id, same_as_instagram: true }
      const p = c.pictures[id]
      return { platform: id, templates: p.templates, note: p.note.trim(), logo: p.logo }
    }),
    offer: needsOffer(c) ? { text: c.offer.text.trim(), confirmed: true } : null,
    reel: c.reel.on
      ? { templates: c.reel.template ? [c.reel.template] : [], note: c.reel.note.trim(), logo: c.reel.logo,
          seconds: c.reel.seconds, aspect_ratio: c.reel.shape }
      : null,
  }
}

// A saved request back into choices, to change them. Templates no longer offered are
// dropped.
export function choicesFromRequest(saved: RequestPayload): ListingChoices {
  const c = defaultChoices()
  c.pictures.profile.on = false
  for (const p of saved.pictures ?? []) {
    const known = place(p.platform)
    if (!known) continue
    c.pictures[p.platform] = {
      on: true,
      templates: (p.templates ?? []).filter(id => known.templates.some(t => t.id === id)).slice(0, known.maxTemplates),
      note: p.note ?? '',
      logo: !!p.logo,
      sameAsInstagram: !!p.same_as_instagram,
    }
  }
  if (saved.offer) c.offer = { text: saved.offer.text, confirmed: saved.offer.confirmed }
  const seconds = REEL_SECONDS.find(s => s === saved.reel?.seconds) ?? 6
  const shape = REEL_SHAPES.find(s => s.id === saved.reel?.aspect_ratio)?.id ?? '9:16'
  c.reel = saved.reel
    ? { on: true, template: REEL_TEMPLATES.find(t => t.id === saved.reel?.templates[0])?.id ?? null, note: saved.reel.note,
        logo: saved.reel.logo, seconds, shape }
    : { ...c.reel, on: false }
  return c
}

// --- Words for the summary --------------------------------------------------------------

export function listWords(items: string[]): string {
  if (items.length <= 1) return items[0] ?? ''
  return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`
}

export function templateWords(id: PlatformId, templates: string[]): string {
  const names = templates.map(t => place(id).templates.find(x => x.id === t)?.name).filter((n): n is string => !!n)
  return names.length ? listWords(names) : 'FIGGO picks the style'
}

export const reelTemplateWords = (id: string | null) =>
  REEL_TEMPLATES.find(t => t.id === id)?.name ?? 'FIGGO picks the style'

// "3 pictures and a reel", "1 picture", "a reel".
export function makesWords(c: ListingChoices): string {
  const n = pictureCount(c)
  const parts = [n ? `${n} ${n === 1 ? 'picture' : 'pictures'}` : '', c.reel.on ? `a ${c.reel.seconds}-second reel` : ''].filter(Boolean)
  return listWords(parts) || 'nothing yet'
}

// The monthly credits making them would use: a picture each, and a credit per reel second.
export const creditsFor = (c: ListingChoices) => ({ pictures: pictureCount(c), reel_seconds: c.reel.on ? c.reel.seconds : 0 })

// --- A draft, kept while the owner moves between steps ----------------------------------
// In this browser tab only (sessionStorage), so a refresh or the phone's back button
// doesn't lose the choices. Saved choices live on the server; this is only a convenience,
// and every read and write may fail (private windows), so each is guarded.

const draftKey = (productId: string) => `figgo.listing-draft.${productId}`

export function loadDraft(productId: string): ListingChoices | null {
  try {
    const raw = sessionStorage.getItem(draftKey(productId))
    const draft: unknown = raw ? JSON.parse(raw) : null
    return isChoices(draft) ? draft : null
  } catch {
    return null
  }
}

export function saveDraft(productId: string, c: ListingChoices): void {
  try { sessionStorage.setItem(draftKey(productId), JSON.stringify(c)) } catch { /* a convenience only */ }
}

export function clearDraft(productId: string): void {
  try { sessionStorage.removeItem(draftKey(productId)) } catch { /* a convenience only */ }
}

function isChoices(x: unknown): x is ListingChoices {
  const c = x as ListingChoices | null
  const isPicture = (p: PictureChoice | undefined) => !!p && typeof p.on === 'boolean' && Array.isArray(p.templates) &&
    p.templates.every(t => typeof t === 'string') && typeof p.note === 'string' && typeof p.logo === 'boolean' &&
    typeof p.sameAsInstagram === 'boolean'
  return !!c && typeof c === 'object' && !!c.pictures && PLACES.every(p => isPicture(c.pictures[p.id])) &&
    !!c.offer && typeof c.offer.text === 'string' && typeof c.offer.confirmed === 'boolean' &&
    !!c.reel && typeof c.reel.on === 'boolean' && typeof c.reel.note === 'string' && typeof c.reel.logo === 'boolean' &&
    (c.reel.template === null || typeof c.reel.template === 'string') &&
    REEL_SECONDS.some(s => s === c.reel.seconds) && REEL_SHAPES.some(s => s.id === c.reel.shape)
}
