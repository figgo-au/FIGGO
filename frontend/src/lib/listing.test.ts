import { describe, expect, it } from 'vitest'
import { listingPayload, missingLabel, savedListing } from './listing'
import type { Product } from './products'

const product: Product = {
  id: 'p1', name: 'House Blend', category: 'Coffee beans', description: null, price_text: null,
  target_audience: null, features: [], availability: null, custom_fields: [],
  created_at: '', updated_at: '',
}

describe('savedListing', () => {
  it('is null before the owner has saved a listing', () => {
    expect(savedListing(product)).toBeNull()
    expect(savedListing({ ...product, ai_tagline: null, ai_description: null })).toBeNull()
  })

  it('returns the saved listing', () => {
    expect(savedListing({ ...product, ai_tagline: 'Smooth', ai_description: 'Roasted weekly.', ai_highlights: ['A'] }))
      .toEqual({ tagline: 'Smooth', description: 'Roasted weekly.', highlights: ['A'] })
  })
})

describe('listingPayload', () => {
  it('trims and leaves out empty highlights', () => {
    expect(listingPayload({ tagline: ' Smooth ', description: ' Roasted. ', highlights: ['A', ' ', ''] }))
      .toEqual({ tagline: 'Smooth', description: 'Roasted.', highlights: ['A'] })
  })
})

describe('missingLabel', () => {
  it('names the part of the form to fill in', () => {
    expect(missingLabel('target_audience')).toBe('Who it’s for')
    expect(missingLabel('custom_fields')).toBe('Details')
  })
})
