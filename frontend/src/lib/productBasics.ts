// Add product, step 1: the basics (name, category, price, photos, an optional description).
// The rest of a product's details (who it's for, what makes it special, availability, the
// owner's own details) are on its Edit page, and step 1 never changes them. The server
// checks the same limits (backend/app.py, ProductIn).

import type { Category } from './businessSetup'
import { isListedCategory } from './productCategories'
import { LIMITS, productPayload, productValues, type Product } from './products'

export type BasicsValues = {
  name: string
  category: string
  ownCategory: boolean            // "Something else": the owner writes the category
  price: string                   // exactly as the owner would show it
  description: string
}

export type BasicsErrors = Partial<Record<keyof Omit<BasicsValues, 'ownCategory'> | 'photos', string>>

export const emptyBasics = (): BasicsValues => ({ name: '', category: '', ownCategory: false, price: '', description: '' })

export function basicsFrom(product: Product, kind: Category): BasicsValues {
  return {
    name: product.name,
    category: product.category,
    ownCategory: !isListedCategory(kind, product.category),
    price: product.price_text ?? '',
    description: product.description ?? '',
  }
}

// A photo is needed: FIGGO makes the pictures and the reel from it, so they show the real
// product.
export function validateBasics(v: BasicsValues, photoCount: number): BasicsErrors {
  const errors: BasicsErrors = {}
  const name = v.name.trim()
  const category = v.category.trim()
  const price = v.price.trim()
  if (!name) errors.name = 'Enter the product’s name.'
  else if (name.length > LIMITS.name) errors.name = `Use ${LIMITS.name} characters or fewer.`
  if (!category) errors.category = v.ownCategory ? 'Write the category, like “Gift hampers”.' : 'Choose a category, or “Something else”.'
  else if (category.length > LIMITS.category) errors.category = `Use ${LIMITS.category} characters or fewer.`
  if (!price) errors.price = 'Enter the price, exactly as you’d show it.'
  else if (price.length > LIMITS.price_text) errors.price = `Use ${LIMITS.price_text} characters or fewer.`
  if (v.description.trim().length > LIMITS.description) errors.description = `Use ${LIMITS.description} characters or fewer.`
  if (photoCount < 1) errors.photos = 'Add at least one photo of the product.'
  return errors
}

// What POST /api/products (new) or PUT /api/products/{id} (saved) sends. PUT replaces every
// detail, so a saved product keeps the ones step 1 doesn't show.
export function basicsPayload(v: BasicsValues, saved?: Product) {
  const basics = {
    name: v.name.trim(),
    category: v.category.trim(),
    price_text: v.price.trim() || null,
    description: v.description.trim() || null,
  }
  if (saved) return { ...productPayload(productValues(saved)), ...basics }
  return { ...basics, target_audience: null, features: [], availability: null, custom_fields: [] }
}
