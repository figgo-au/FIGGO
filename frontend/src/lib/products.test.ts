import { describe, expect, it } from 'vitest'
import {
  SUGGESTED_FIELDS, availabilityLabel, emptyProduct, productPayload, productValues,
  validateProduct, type Product,
} from './products'
import { CATEGORIES } from './businessSetup'

const filled = { ...emptyProduct('cafes_restaurants'), name: 'House Blend', category: 'Coffee beans' }

describe('emptyProduct', () => {
  it('suggests the usual details for the kind of business, empty', () => {
    expect(emptyProduct('real_estate').custom_fields.map(f => f.label))
      .toEqual(['Suburb', 'Bedrooms', 'Bathrooms', 'Car spaces', 'Land size'])
    expect(emptyProduct('real_estate').custom_fields.every(f => f.value === '')).toBe(true)
    expect(emptyProduct('other').custom_fields).toEqual([])
  })

  it('has suggestions for every kind of business', () => {
    for (const c of CATEGORIES) expect(SUGGESTED_FIELDS[c.value]).toBeDefined()
  })
})

describe('validateProduct', () => {
  it('needs only a name and a kind of product', () => {
    expect(validateProduct(filled)).toEqual({})
  })

  it('asks for the name and the kind', () => {
    const errors = validateProduct(emptyProduct('other'))
    expect(errors.name).toBeDefined()
    expect(errors.category).toBeDefined()
  })

  it('wants a name for every filled-in detail', () => {
    const v = { ...filled, custom_fields: [{ label: ' ', value: '250 ml' }] }
    expect(validateProduct(v).custom_fields).toBeDefined()
  })

  it('ignores suggested details left empty', () => {
    expect(validateProduct(filled).custom_fields).toBeUndefined()
  })

  it('limits the number of points', () => {
    expect(validateProduct({ ...filled, features: Array(16).fill('a point') }).features).toBeDefined()
  })
})

describe('productPayload', () => {
  it('trims, leaves out empty points and unfilled details, and sends empty boxes as null', () => {
    const payload = productPayload({
      ...filled, name: ' House Blend ', price_text: ' From $18 ', description: '  ',
      features: ['Roasted weekly', ' ', ''],
      custom_fields: [{ label: 'Ingredients', value: 'Arabica beans' }, { label: 'Serving size', value: '' }],
    })
    expect(payload).toEqual({
      name: 'House Blend', category: 'Coffee beans', description: null, price_text: 'From $18',
      target_audience: null, features: ['Roasted weekly'], availability: null,
      custom_fields: [{ label: 'Ingredients', value: 'Arabica beans' }],
    })
  })
})

describe('productValues', () => {
  it('turns a saved product back into the form, with one empty point to type in', () => {
    const product: Product = {
      id: 'p1', name: 'House Blend', category: 'Coffee beans', description: null, price_text: '$18',
      target_audience: null, features: [], availability: 'in_stock', custom_fields: [],
      created_at: '', updated_at: '',
    }
    const v = productValues(product)
    expect(v.features).toEqual([''])
    expect(v.description).toBe('')
    expect(v.availability).toBe('in_stock')
  })
})

describe('availabilityLabel', () => {
  it('names each choice, and nothing when not given', () => {
    expect(availabilityLabel('made_to_order')).toBe('Made to order')
    expect(availabilityLabel(null)).toBeNull()
  })
})
