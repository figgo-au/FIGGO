import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  PLACES, reelTemplates, STEPS, choicesFromRequest, clearDraft, creditsFor, defaultChoices, loadDraft, makesWords,
  needsOffer, pictureCount, requestPayload, saveDraft, stepFrom, templateWords, toggleTemplate,
  validateChoices, validatePictures, validateReel, type ListingChoices,
} from './listingChoices'

function choices(change: (c: ListingChoices) => void = () => {}): ListingChoices {
  const c = defaultChoices()
  change(c)
  return c
}

describe('the steps', () => {
  it('starts a new product with its basics, whatever the address says', () => {
    expect(stepFrom('review', false)).toBe('basics')
  })

  it('starts a saved product with the pictures, or the step in the address', () => {
    expect(stepFrom(null, true)).toBe('pictures')
    expect(stepFrom('reel', true)).toBe('reel')
    expect(stepFrom('nonsense', true)).toBe('pictures')
    expect(STEPS.map(s => s.id)).toEqual(['basics', 'pictures', 'reel', 'review'])
  })
})

describe('defaultChoices', () => {
  it('starts with the profile image and a reel, and Facebook the same as Instagram', () => {
    const c = defaultChoices()
    expect(c.pictures.profile.on).toBe(true)
    expect(c.pictures.instagram.on).toBe(false)
    expect(c.pictures.facebook.sameAsInstagram).toBe(true)
    expect(c.reel.on).toBe(true)
    expect(pictureCount(c)).toBe(1)
  })
})

describe('toggleTemplate', () => {
  it('replaces the choice when there is room for one', () => {
    expect(toggleTemplate(['clean_studio'], 'flat_lay', 1)).toEqual(['flat_lay'])
  })

  it('adds up to the limit, then adds no more', () => {
    expect(toggleTemplate(['a'], 'b', 3)).toEqual(['a', 'b'])
    expect(toggleTemplate(['a', 'b', 'c'], 'd', 3)).toEqual(['a', 'b', 'c'])
  })

  it('removes a template chosen again', () => {
    expect(toggleTemplate(['a', 'b'], 'a', 3)).toEqual(['b'])
  })
})

describe('counting the pictures', () => {
  it('makes one picture per template, or one when FIGGO picks', () => {
    const c = choices(c => {
      c.pictures.instagram = { ...c.pictures.instagram, on: true, templates: ['hero_poster', 'lifestyle'] }
    })
    expect(pictureCount(c)).toBe(3)                       // profile 1 + Instagram 2
  })

  it('makes nothing extra for Facebook when it is the same as Instagram', () => {
    const c = choices(c => {
      c.pictures.instagram.on = true
      c.pictures.facebook.on = true
    })
    expect(pictureCount(c)).toBe(2)
    c.pictures.facebook.sameAsInstagram = false
    expect(pictureCount(c)).toBe(3)
  })

  it('makes Facebook its own when Instagram is not chosen', () => {
    const c = choices(c => { c.pictures.facebook.on = true })
    expect(pictureCount(c)).toBe(2)
  })

  it('says what will be made', () => {
    expect(makesWords(defaultChoices())).toBe('1 picture and a 6-second reel')
    expect(makesWords(choices(c => { c.reel.on = false; c.pictures.instagram.on = true }))).toBe('2 pictures')
    expect(makesWords(choices(c => { c.pictures.profile.on = false }))).toBe('a 6-second reel')
  })

  it('names the templates, or says FIGGO picks', () => {
    expect(templateWords('instagram', ['hero_poster', 'sale_post', 'lifestyle'])).toBe('Hero poster, Sale post and Lifestyle')
    expect(templateWords('profile', [])).toBe('FIGGO picks the style')
  })
})

describe('the offer', () => {
  const sale = choices(c => { c.pictures.instagram = { ...c.pictures.instagram, on: true, templates: ['sale_post'] } })

  it('is needed only when a sale post is chosen', () => {
    expect(needsOffer(defaultChoices())).toBe(false)
    expect(needsOffer(sale)).toBe(true)
    expect(validatePictures(sale)).toEqual({
      offer: 'Write your offer, exactly as it should appear.',
      confirmed: 'Tick this to confirm it’s a real offer.',
    })
  })

  it('is fine once written and confirmed', () => {
    const c = { ...sale, offer: { text: '20% off until Sunday', confirmed: true } }
    expect(validatePictures(c)).toEqual({})
    expect(requestPayload(c).offer).toEqual({ text: '20% off until Sunday', confirmed: true })
  })

  it('is not sent when no sale post is chosen, even if one was typed', () => {
    const c = choices(c => { c.offer = { text: '20% off', confirmed: true } })
    expect(requestPayload(c).offer).toBeNull()
  })

  it('counts a sale post Facebook gets from Instagram only once, through Instagram', () => {
    const c = choices(c => {
      c.pictures.facebook = { ...c.pictures.facebook, on: true, templates: ['sale_post'] }
      c.pictures.instagram.on = true
    })
    expect(needsOffer(c)).toBe(false)                     // Facebook reuses Instagram's
  })
})

describe('validateReel', () => {
  it('needs something to make', () => {
    const c = choices(c => { c.pictures.profile.on = false; c.reel.on = false })
    expect(validateReel(c)).toEqual({ nothing: 'Choose at least one picture, or make a reel.' })
  })

  it('keeps notes short', () => {
    const c = choices(c => { c.reel.note = 'x'.repeat(501); c.pictures.profile.note = 'y'.repeat(501) })
    expect(validateChoices(c)).toEqual({ note_reel: 'Keep it to 500 characters.', note_profile: 'Keep it to 500 characters.' })
  })
})

describe('requestPayload and choicesFromRequest', () => {
  const full = choices(c => {
    c.pictures.profile = { on: true, templates: ['clean_studio'], note: '  On white ', logo: false, sameAsInstagram: false }
    c.pictures.instagram = { on: true, templates: ['hero_poster', 'sale_post'], note: '', logo: true, sameAsInstagram: false }
    c.pictures.facebook = { on: true, templates: [], note: '', logo: false, sameAsInstagram: true }
    c.offer = { text: ' 20% off until Sunday ', confirmed: true }
    c.reel = { on: true, template: 'slow_push_in', note: 'Calm', logo: true, seconds: 10, shape: '16:9' }
  })

  it('sends only what was chosen, trimmed, as the server expects', () => {
    expect(requestPayload(full)).toEqual({
      pictures: [
        { platform: 'profile', templates: ['clean_studio'], note: 'On white', logo: false },
        { platform: 'instagram', templates: ['hero_poster', 'sale_post'], note: '', logo: true },
        { platform: 'facebook', same_as_instagram: true },
      ],
      offer: { text: '20% off until Sunday', confirmed: true },
      reel: { templates: ['slow_push_in'], note: 'Calm', logo: true, seconds: 10, aspect_ratio: '16:9' },
    })
  })

  it('sends no reel when there is none', () => {
    expect(requestPayload(choices(c => { c.reel.on = false })).reel).toBeNull()
  })

  it('turns a saved request back into the same choices', () => {
    const back = choicesFromRequest(requestPayload(full))
    expect(requestPayload(back)).toEqual(requestPayload(full))
    expect(back.pictures.facebook.sameAsInstagram).toBe(true)
  })

  it('drops templates that are no longer offered, and leaves out places not saved', () => {
    const back = choicesFromRequest({
      pictures: [{ platform: 'instagram', templates: ['retired_style', 'hero_poster'], note: '', logo: false }],
      offer: null,
      reel: { templates: ['retired_motion'], note: '', logo: false },
    })
    expect(back.pictures.instagram.templates).toEqual(['hero_poster'])
    expect(back.pictures.profile.on).toBe(false)
    // A reel saved before lengths and shapes could be chosen: 6 seconds, vertical.
    expect(back.reel).toEqual({ on: true, template: null, note: '', logo: false, seconds: 6, shape: '9:16' })
  })

  it('counts the credits the choices would use', () => {
    expect(creditsFor(full)).toEqual({ pictures: 3, reel_seconds: 10 })
    expect(creditsFor(choices(c => { c.reel.on = false }))).toMatchObject({ reel_seconds: 0 })
  })
})

describe('the catalogue', () => {
  it('has unique template ids the server accepts', () => {
    const ids = [...PLACES.flatMap(p => p.templates.map(t => t.id)), ...reelTemplates().map(t => t.id)]
    for (const id of ids) expect(id).toMatch(/^[a-z0-9_]{1,40}$/)
    for (const p of PLACES) expect(new Set(p.templates.map(t => t.id)).size).toBe(p.templates.length)
    expect(new Set(reelTemplates().map(t => t.id)).size).toBe(reelTemplates().length)
  })
})

describe('the draft', () => {
  // The tests run without a browser: a small stand-in for the tab's sessionStorage.
  beforeEach(() => {
    const kept = new Map<string, string>()
    vi.stubGlobal('sessionStorage', {
      getItem: (k: string) => kept.get(k) ?? null,
      setItem: (k: string, v: string) => void kept.set(k, v),
      removeItem: (k: string) => void kept.delete(k),
    })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('is forgotten once cleared', () => {
    saveDraft('p1', defaultChoices())
    clearDraft('p1')
    expect(loadDraft('p1')).toBeNull()
  })

  it('never breaks the page when the browser refuses storage', () => {
    vi.stubGlobal('sessionStorage', { getItem: () => { throw new Error('SecurityError') }, setItem: () => { throw new Error('QuotaExceeded') } })
    expect(() => saveDraft('p1', defaultChoices())).not.toThrow()
    expect(loadDraft('p1')).toBeNull()
  })

  it('is kept for the product and read back', () => {
    const c = choices(c => { c.reel.note = 'Calm' })
    saveDraft('p1', c)
    expect(loadDraft('p1')).toEqual(c)
    expect(loadDraft('p2')).toBeNull()
  })

  it('ignores anything that is not a draft', () => {
    sessionStorage.setItem('figgo.listing-draft.p1', '{"pictures": 3}')
    expect(loadDraft('p1')).toBeNull()
    sessionStorage.setItem('figgo.listing-draft.p1', 'not json')
    expect(loadDraft('p1')).toBeNull()
  })
})
