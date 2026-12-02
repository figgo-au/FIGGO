import { describe, expect, it } from 'vitest'
import { CATEGORIES } from './businessSetup'
import { basicsFrom, basicsPayload, emptyBasics, validateBasics } from './productBasics'
import { categoriesFor, isListedCategory } from './productCategories'
import type { Product } from './products'

const filled = { ...emptyBasics(), name: 'Rose Oud', category: 'Fragrance', price: '$89' }

const saved: Product = {
  id: 'p1', name: 'Rose Oud', category: 'Fragrance', description: null, price_text: '$89',
  target_audience: 'Gift buyers', features: ['Made in Sydney'], availability: 'in_stock',
  custom_fields: [{ label: 'Size', value: '50 ml' }], created_at: '', updated_at: '',
}

describe('validateBasics', () => {
  it('needs a name, a category, a price and a photo', () => {
    expect(validateBasics(filled, 1)).toEqual({})
    expect(validateBasics(emptyBasics(), 0)).toEqual({
      name: 'Enter the product’s name.',
      category: 'Choose a category, or “Something else”.',
      price: 'Enter the price, exactly as you’d show it.',
      photos: 'Add at least one photo of the product.',
    })
  })

  it('asks for the written category when the owner chose "Something else"', () => {
    expect(validateBasics({ ...filled, ownCategory: true, category: ' ' }, 1).category).toBe('Write the category, like “Gift hampers”.')
  })

  it('keeps the same limits as the rest of the product', () => {
    const errors = validateBasics({ ...filled, name: 'x'.repeat(201), category: 'y'.repeat(101), price: '$'.repeat(61), description: 'z'.repeat(2001) }, 1)
    expect(Object.keys(errors).sort()).toEqual(['category', 'description', 'name', 'price'])
  })

  it('takes any price wording, as typed', () => {
    for (const price of ['$12', 'From $45', 'Auction', 'Contact us']) expect(validateBasics({ ...filled, price }, 1)).toEqual({})
  })
})

describe('basicsPayload', () => {
  it('sends a new product with nothing else filled in', () => {
    expect(basicsPayload({ ...filled, name: ' Rose Oud ', description: '  ' })).toEqual({
      name: 'Rose Oud', category: 'Fragrance', price_text: '$89', description: null,
      target_audience: null, features: [], availability: null, custom_fields: [],
    })
  })

  it('keeps the details step 1 does not show when a saved product changes', () => {
    const payload = basicsPayload({ ...filled, price: '$79' }, saved)
    expect(payload.price_text).toBe('$79')
    expect(payload.target_audience).toBe('Gift buyers')
    expect(payload.features).toEqual(['Made in Sydney'])
    expect(payload.availability).toBe('in_stock')
    expect(payload.custom_fields).toEqual([{ label: 'Size', value: '50 ml' }])
  })
})

describe('categories', () => {
  it('offers some for every kind of business', () => {
    for (const c of CATEGORIES) expect(categoriesFor(c.value).length).toBeGreaterThan(3)
  })

  it('knows a written category from a listed one', () => {
    expect(isListedCategory('beauty_wellness', 'Skincare')).toBe(true)
    expect(isListedCategory('beauty_wellness', 'Gift hampers')).toBe(false)
    expect(basicsFrom({ ...saved, category: 'Gift hampers' }, 'beauty_wellness').ownCategory).toBe(true)
    expect(basicsFrom(saved, 'beauty_wellness').ownCategory).toBe(false)
  })
})
