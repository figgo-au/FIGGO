// AI listing copy (FIGG-11): what POST /api/products/{id}/enhance answers, and the words
// the product page uses for it. The server writes and checks the draft (backend/enhance.py);
// nothing is saved until the owner presses Save (PUT /api/products/{id}/listing).

import type { Product } from './products'

export type Draft = { tagline: string; description: string; highlights: string[] }
export type MissingField = 'description' | 'target_audience' | 'features' | 'custom_fields' | 'photos'
export type Missing = { field: MissingField; question: string }
export type EnhanceResult = { enough: boolean; missing: Missing[]; draft: Draft | null }

// Where on the form each missing detail goes.
const FIELD_LABELS: Record<MissingField, string> = {
  description: 'Description',
  target_audience: 'Who it’s for',
  features: 'What makes it special',
  custom_fields: 'Details',
  photos: 'Photos',
}

export const missingLabel = (field: MissingField) => FIELD_LABELS[field] ?? 'Details'

// The listing the owner saved, or null if there isn't one yet.
export function savedListing(product: Product): Draft | null {
  if (!product.ai_tagline && !product.ai_description) return null
  return {
    tagline: product.ai_tagline ?? '',
    description: product.ai_description ?? '',
    highlights: product.ai_highlights ?? [],
  }
}

// What PUT .../listing sends: trimmed, with empty highlights left out.
export function listingPayload(d: Draft): Draft {
  return {
    tagline: d.tagline.trim(),
    description: d.description.trim(),
    highlights: d.highlights.map(h => h.trim()).filter(Boolean),
  }
}
