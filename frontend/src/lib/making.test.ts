import { describe, expect, it } from 'vitest'
import { ASPECT_CLASS, pieceName, usd } from './making'

describe('making', () => {
  it('names each piece in words', () => {
    expect(pieceName('profile', 'Product reel')).toBe('Profile image')
    expect(pieceName('instagram-2', 'Product reel')).toBe('Instagram picture 2')
    expect(pieceName('facebook-1', 'Product reel')).toBe('Facebook picture 1')
    expect(pieceName('reel', 'Product reel')).toBe('Product reel')
  })

  it('shows costs in US dollars, to the cent', () => {
    expect(usd(1.03)).toBe('US$1.03')
    expect(usd(0.9135)).toBe('US$0.91')
  })

  it('has a tile shape for every shape the tools make', () => {
    expect(Object.keys(ASPECT_CLASS).sort()).toEqual(['1:1', '4:5', '9:16'])
  })
})
