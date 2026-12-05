import { describe, expect, it } from 'vitest'
import { creditWords, shortBy, type Credits } from './credits'
import { ASPECT_CLASS, draftCredits, pieceName, type Draft } from './making'

const draft = (over: Partial<Draft>): Draft => ({
  id: 'd', request_id: 'r', piece_id: 'profile', kind: 'image', aspect_ratio: '1:1', seconds: null,
  scene: null, prompt: 'p', change: null, prompt_by: 'ai', stale: false, credits: 1, ...over,
})

const credits = (pictures: number, seconds: number): Credits => ({
  month: '2026-12-01', resets_on: '2027-01-01',
  pictures: { used: 20 - pictures, limit: 20, left: pictures },
  reel_seconds: { used: 40 - seconds, limit: 40, left: seconds },
})

describe('making', () => {
  it('names each piece in words', () => {
    expect(pieceName('profile', 'Product reel')).toBe('Profile image')
    expect(pieceName('instagram-2', 'Product reel')).toBe('Instagram picture 2')
    expect(pieceName('facebook-1', 'Product reel')).toBe('Facebook picture 1')
    expect(pieceName('reel', 'Product reel')).toBe('Product reel')
  })

  it('has a tile shape for every shape the tools make', () => {
    expect(Object.keys(ASPECT_CLASS).sort()).toEqual(['16:9', '1:1', '4:5', '9:16'])
  })

  it('adds up the credits of the ticked prompts', () => {
    const ticked = [draft({}), draft({ id: 'e' }), draft({ id: 'f', kind: 'video', piece_id: 'reel', credits: 8 })]
    expect(draftCredits(ticked)).toEqual({ pictures: 2, reel_seconds: 8 })
  })
})

describe('credits', () => {
  it('says what making uses, in words', () => {
    expect(creditWords({ pictures: 3, reel_seconds: 6 })).toBe('3 pictures and 6 seconds of reel')
    expect(creditWords({ pictures: 1, reel_seconds: 0 })).toBe('1 picture')
    expect(creditWords({ pictures: 0, reel_seconds: 10 })).toBe('10 seconds of reel')
  })

  it('says when there are not enough left', () => {
    expect(shortBy({ pictures: 2, reel_seconds: 6 }, credits(2, 6))).toBeNull()
    expect(shortBy({ pictures: 3, reel_seconds: 6 }, credits(2, 40))).toBe('You have 2 pictures left this month.')
    expect(shortBy({ pictures: 0, reel_seconds: 8 }, credits(20, 5))).toBe('You have 5 seconds of reel left this month.')
  })
})
