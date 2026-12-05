import { describe, expect, it } from 'vitest'
import { defaultChoices, requestPayload, validateChoices, type ListingChoices } from './listingChoices'
import { addPiece, addables, canLetFiggoChoose, pieceTitle, piecesOf, removePiece, setAlsoFacebook, setStyle, stylesFor } from './planPieces'

const plan = (change: (c: ListingChoices) => void) => { const c = defaultChoices(); change(c); return c }
const ids = (c: ListingChoices) => piecesOf(c).map(p => p.id)
const withInstagram = plan(c => {
  c.pictures.profile.templates = ['clean_studio']
  c.pictures.instagram = { on: true, templates: ['hero_poster', 'lifestyle'], note: 'Christmas', logo: true, sameAsInstagram: false }
})

describe('the plan as pieces', () => {
  it('has one piece per picture and the reel, with the backend’s ids', () => {
    expect(ids(withInstagram)).toEqual(['profile', 'instagram-1', 'instagram-2', 'reel'])
    expect(pieceTitle(piecesOf(withInstagram)[2], withInstagram)).toBe('Instagram picture 2')
    expect(pieceTitle(piecesOf(withInstagram)[0], withInstagram)).toBe('Profile image')
  })

  it('removes one picture and leaves the rest', () => {
    const c = removePiece(withInstagram, piecesOf(withInstagram)[1])
    expect(c.pictures.instagram.templates).toEqual(['lifestyle'])
    expect(c.pictures.instagram.note).toBe('Christmas')
    expect(ids(c)).toEqual(['profile', 'instagram-1', 'reel'])
  })

  it('removing the last Instagram picture takes Facebook’s reuse with it', () => {
    const shared = setAlsoFacebook(plan(c => { c.pictures.instagram.on = true }), true)
    expect(piecesOf(shared).find(p => p.id === 'instagram-1')).toMatchObject({ alsoFacebook: true })
    const c = removePiece(shared, piecesOf(shared)[1])
    expect(c.pictures.instagram.on).toBe(false)
    expect(c.pictures.facebook.on).toBe(false)
  })

  it('changes one picture’s style without touching its sisters', () => {
    const c = setStyle(withInstagram, piecesOf(withInstagram)[2], 'new_arrival')
    expect(c.pictures.instagram.templates).toEqual(['hero_poster', 'new_arrival'])
    const insta2 = piecesOf(withInstagram)[2]
    if (insta2.kind !== 'picture') throw new Error('a picture')
    expect(stylesFor(insta2, withInstagram).map(t => t.id)).not.toContain('hero_poster')
    expect(canLetFiggoChoose(insta2, withInstagram)).toBe(false)
  })

  it('adds a picture with a style of its own, so both stay distinct', () => {
    const one = plan(c => { c.pictures.instagram.on = true })
    const add = addables(one).find(a => a.label === 'Another Instagram picture')
    expect(add).toBeDefined()
    const two = addPiece(one, add!)
    expect(two.pictures.instagram.templates).toHaveLength(2)
    expect(new Set(two.pictures.instagram.templates).size).toBe(2)
    expect(validateChoices(two)).toEqual({})
  })

  it('offers what isn’t there yet, and the result saves cleanly', () => {
    const c = plan(c => { c.reel.on = false })
    expect(addables(c).map(a => a.label)).toEqual(['Instagram picture', 'Facebook picture', 'Product reel'])
    const back = addPiece(c, addables(c)[2])
    expect(requestPayload(back).reel).not.toBeNull()
  })
})
