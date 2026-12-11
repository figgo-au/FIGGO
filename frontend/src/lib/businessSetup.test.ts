import { describe, expect, it } from 'vitest'
import { BUSINESS_MESSAGES, CATEGORIES, validateBusiness } from './businessSetup'

describe('validateBusiness', () => {
  it('accepts a name and a kind of business', () => {
    expect(validateBusiness({ name: 'Bean There Café', category: 'cafes_restaurants' })).toEqual({})
  })

  it('asks for both when both are missing', () => {
    expect(validateBusiness({ name: '', category: '' })).toEqual({
      name: BUSINESS_MESSAGES.nameMissing,
      category: BUSINESS_MESSAGES.categoryMissing,
    })
  })

  it('treats a name of only spaces as missing', () => {
    expect(validateBusiness({ name: '   ', category: 'other' }).name).toBe(BUSINESS_MESSAGES.nameMissing)
  })

  it('limits the name to 100 characters', () => {
    expect(validateBusiness({ name: 'x'.repeat(100), category: 'other' }).name).toBeUndefined()
    expect(validateBusiness({ name: 'x'.repeat(101), category: 'other' }).name).toBe(BUSINESS_MESSAGES.nameTooLong)
  })
})

describe('CATEGORIES', () => {
  it('lists the landing page’s kinds, gadgets, real estate, and a way out', () => {
    expect(CATEGORIES.map(c => c.value)).toEqual([
      'cafes_restaurants', 'beauty_wellness', 'home_living', 'events_party',
      'health_fitness', 'fashion_accessories', 'electronics_gadgets', 'real_estate', 'other',
    ])
  })
})
