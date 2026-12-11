// Products (FIGG-11): the shapes the server sends, the Add product form's rules, and the
// details suggested for each kind of business. The server checks the same rules again
// (backend/app.py, ProductIn).

import { api } from './api'
import type { Category } from './businessSetup'

export const AVAILABILITY = [
  { value: 'in_stock', label: 'In stock' },
  { value: 'out_of_stock', label: 'Out of stock' },
  { value: 'made_to_order', label: 'Made to order' },
  { value: 'seasonal', label: 'Seasonal' },
] as const

export type Availability = (typeof AVAILABILITY)[number]['value']

// How each availability shows as a status pill (components/ui/pill): in stock is good news,
// out of stock needs the owner's attention, the others are plain facts.
export const AVAILABILITY_TONE: Record<Availability, 'good' | 'attention' | 'neutral'> = {
  in_stock: 'good', out_of_stock: 'attention', made_to_order: 'neutral', seasonal: 'neutral',
}

export type CustomField = { label: string; value: string }
export type Photo = { id: string; width: number; height: number }

// GET /api/products/{id}
export type Product = {
  id: string
  name: string
  category: string
  description: string | null
  price_text: string | null
  target_audience: string | null
  features: string[]
  availability: Availability | null
  custom_fields: CustomField[]
  photos?: Photo[]
  // The listing copy the owner saved (AI-drafted, then reviewed and edited).
  ai_tagline?: string | null
  ai_description?: string | null
  ai_highlights?: string[]
  ai_enhanced_at?: string | null
  created_at: string
  updated_at: string
}

// What the form holds while the owner types: every box is text.
export type ProductValues = {
  name: string
  category: string
  description: string
  price_text: string
  target_audience: string
  features: string[]
  availability: Availability | ''
  custom_fields: CustomField[]
}

export const LIMITS = {
  name: 200, category: 100, description: 2000, price_text: 60, target_audience: 300,
  feature: 200, features: 15, label: 60, value: 300, custom_fields: 20,
} as const

// The usual details for each kind of business. They start as empty custom fields the
// owner fills in or removes; an empty one isn't saved.
export const SUGGESTED_FIELDS: Record<Category, string[]> = {
  cafes_restaurants: ['Ingredients', 'Dietary (vegan, gluten-free)', 'Serving size'],
  beauty_wellness: ['Size or volume', 'Skin or hair type', 'Key ingredients'],
  home_living: ['Dimensions', 'Material', 'Colour'],
  fashion_accessories: ['Sizes', 'Material', 'Colour'],
  health_fitness: ['Size or weight', 'Flavour', 'Key ingredients'],
  events_party: ['What’s included', 'Capacity', 'Notice needed'],
  electronics_gadgets: ['Brand and model', 'Works with', 'Warranty', 'What’s in the box'],
  real_estate: ['Suburb', 'Bedrooms', 'Bathrooms', 'Car spaces', 'Land size'],
  other: [],
}

export function emptyProduct(businessCategory: Category): ProductValues {
  return {
    name: '', category: '', description: '', price_text: '', target_audience: '',
    features: [''], availability: '',
    custom_fields: SUGGESTED_FIELDS[businessCategory].map(label => ({ label, value: '' })),
  }
}

export function productValues(product: Product): ProductValues {
  return {
    name: product.name,
    category: product.category,
    description: product.description ?? '',
    price_text: product.price_text ?? '',
    target_audience: product.target_audience ?? '',
    features: product.features.length ? [...product.features] : [''],
    availability: product.availability ?? '',
    custom_fields: product.custom_fields.map(f => ({ ...f })),
  }
}

export type ProductErrors = Partial<Record<'name' | 'category' | 'description' | 'price_text' |
  'target_audience' | 'features' | 'custom_fields', string>>

export function validateProduct(v: ProductValues): ProductErrors {
  const errors: ProductErrors = {}
  const tooLong = (text: string, max: number) => text.trim().length > max
  if (!v.name.trim()) errors.name = 'Enter a name.'
  else if (tooLong(v.name, LIMITS.name)) errors.name = `Use ${LIMITS.name} characters or fewer.`
  if (!v.category.trim()) errors.category = 'Say what kind of thing it is, like “Coffee beans” or “Plumbing”.'
  else if (tooLong(v.category, LIMITS.category)) errors.category = `Use ${LIMITS.category} characters or fewer.`
  if (tooLong(v.description, LIMITS.description)) errors.description = `Use ${LIMITS.description} characters or fewer.`
  if (tooLong(v.price_text, LIMITS.price_text)) errors.price_text = `Use ${LIMITS.price_text} characters or fewer.`
  if (tooLong(v.target_audience, LIMITS.target_audience)) errors.target_audience = `Use ${LIMITS.target_audience} characters or fewer.`
  const features = v.features.filter(f => f.trim())
  if (features.length > LIMITS.features) errors.features = `Up to ${LIMITS.features} points.`
  else if (features.some(f => tooLong(f, LIMITS.feature))) errors.features = `Keep each point to ${LIMITS.feature} characters.`
  const filled = v.custom_fields.filter(f => f.value.trim())
  if (filled.length > LIMITS.custom_fields) errors.custom_fields = `Up to ${LIMITS.custom_fields} details.`
  else if (filled.some(f => !f.label.trim())) errors.custom_fields = 'Give each detail a name, like “Size”.'
  else if (filled.some(f => tooLong(f.label, LIMITS.label) || tooLong(f.value, LIMITS.value))) {
    errors.custom_fields = `Keep names to ${LIMITS.label} and details to ${LIMITS.value} characters.`
  }
  return errors
}

// What POST/PUT /api/products send: trimmed, with empty points and unfilled details left out.
export function productPayload(v: ProductValues) {
  return {
    name: v.name.trim(),
    category: v.category.trim(),
    description: v.description.trim() || null,
    price_text: v.price_text.trim() || null,
    target_audience: v.target_audience.trim() || null,
    features: v.features.map(f => f.trim()).filter(Boolean),
    availability: v.availability || null,
    custom_fields: v.custom_fields
      .map(f => ({ label: f.label.trim(), value: f.value.trim() }))
      .filter(f => f.value),
  }
}

export function availabilityLabel(value: Availability | null): string | null {
  return AVAILABILITY.find(a => a.value === value)?.label ?? null
}

// --- Photos ---------------------------------------------------------------------------------
// The server checks all of this again, and shrinks each photo and removes the location
// phones hide in it (backend/photos.py).

export const MAX_PHOTOS = 5
export const MAX_PHOTO_BYTES = 10 * 1024 * 1024
export const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/avif']

// Why this file can't be added, or null if it can.
export function photoProblem(file: { name: string; type: string; size: number }): string | null {
  if (!PHOTO_TYPES.includes(file.type)) return `${file.name}: use a JPG, PNG or WebP photo.`
  if (file.size > MAX_PHOTO_BYTES) return `${file.name} is over 10 MB. Try a smaller one.`
  return null
}

export const photoUrl = (productId: string, photoId: string) => `/api/products/${productId}/photos/${photoId}`

export function uploadPhoto(productId: string, file: File): Promise<Photo> {
  // The file itself is the request's body; the server reads its type from Content-Type.
  return api<Photo>(`/api/products/${productId}/photos`, {
    method: 'POST', body: file, headers: { 'Content-Type': file.type },
  })
}

// Whether the listing has a saved write-up (the AI-drafted copy the owner reviewed). Shown on
// its card, because a post's caption comes from it.
export const hasWriteUp = (product: Pick<Product, 'ai_description'>) => !!product.ai_description?.trim()
