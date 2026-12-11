// Business set-up: the kinds of business, the form's rules, and asking the server for the
// logged-in person's business. The server checks the same rules again (backend/app.py,
// BusinessIn) and keeps the same list of kinds (backend/businesses.py, CATEGORIES).

import { ApiError, api } from './api'

export const CATEGORIES = [
  { value: 'cafes_restaurants', label: 'Cafés & Restaurants' },
  { value: 'beauty_wellness', label: 'Beauty & Wellness' },
  { value: 'home_living', label: 'Home & Living' },
  { value: 'events_party', label: 'Events & Party Services' },
  { value: 'health_fitness', label: 'Health & Fitness' },
  { value: 'fashion_accessories', label: 'Fashion & Accessories' },
  { value: 'electronics_gadgets', label: 'Electronics & Gadgets' },
  { value: 'real_estate', label: 'Real Estate' },
  { value: 'other', label: 'Something else' },
] as const

export type Category = (typeof CATEGORIES)[number]['value']
export type Business = { id: string; name: string; category: Category }
export type BusinessValues = { name: string; category: Category | '' }
export type BusinessErrors = Partial<Record<keyof BusinessValues, string>>

export const BUSINESS_NAME_MAX = 100

export const BUSINESS_MESSAGES = {
  nameMissing: 'Enter your business’s name.',
  nameTooLong: `Use ${BUSINESS_NAME_MAX} characters or fewer.`,
  categoryMissing: 'Choose the kind of business.',
} as const

export function validateBusiness(values: BusinessValues): BusinessErrors {
  const errors: BusinessErrors = {}
  const name = values.name.trim()
  if (!name) errors.name = BUSINESS_MESSAGES.nameMissing
  else if (name.length > BUSINESS_NAME_MAX) errors.name = BUSINESS_MESSAGES.nameTooLong
  if (!values.category) errors.category = BUSINESS_MESSAGES.categoryMissing
  return errors
}

// The logged-in person's business, or null when they haven't set one up yet (the server
// answers 404). Anything else (not logged in, server down) is thrown.
export async function myBusiness(signal?: AbortSignal): Promise<Business | null> {
  try {
    return await api<Business>('/api/business', { signal })
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null
    throw error
  }
}
