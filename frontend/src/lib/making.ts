// Making the pictures and reel the owner chose (backend: agent/making.py).
//
//   POST /api/products/{id}/listing-requests/waiting/prompts   step 1, free: write the prompts
//   POST /api/products/{id}/listing-requests/waiting/make      step 2: make the prompts shown
//   GET  /api/products/{id}/outputs                             progress; each ask moves it on
//
// While anything is still being made, the page asks every few seconds: that is what makes
// them (there is no worker on the server).

import { api } from '@/lib/api'
import type { RequestPayload } from '@/lib/listingChoices'

export type Output = {
  id: string
  piece_id: string                  // "profile", "instagram-1", "reel"...
  kind: 'image' | 'video'
  status: 'working' | 'done' | 'failed'
  url: string | null                // the finished file, once there is one
  error: string | null
  cost_usd: number | null
  aspect_ratio: string | null       // "1:1", "4:5", "9:16"
  prompt_by: string | null
}

// A prompt written for the owner to check before anything is made.
export type DraftPrompt = {
  id: string
  piece_id: string
  kind: 'image' | 'video'
  aspect_ratio: string | null
  scene: string | null              // the part written for this product
  prompt: string                    // the whole prompt, FIGGO's rules included
  prompt_by: string | null          // "ai" or "rules"
  estimate_usd: number
}

export type Prompts = {
  request_id: string
  stale: boolean                    // the choices changed after they were written
  estimated_cost_usd: number
  pieces: DraftPrompt[]
}

export type Progress = {
  request: { id: string; status: 'making' | 'made'; choices: RequestPayload } | null
  outputs: Output[]
  spent_usd: number
  prompts: Prompts | null
}

// How often the page asks while something is being made. A picture takes about 15 seconds,
// a reel about a minute.
export const ASK_EVERY_MS = 4000

export const getProgress = (productId: string, signal?: AbortSignal) =>
  api<Progress>(`/api/products/${productId}/outputs`, { signal })

export const writePrompts = (productId: string) =>
  api<Progress>(`/api/products/${productId}/listing-requests/waiting/prompts`, { method: 'POST' })

// Makes exactly the prompts the owner was shown.
export const startMaking = (productId: string, prompts: Prompts) =>
  api<Progress>(`/api/products/${productId}/listing-requests/waiting/make`,
    { method: 'POST', json: { prompt_ids: prompts.pieces.map(p => p.id) } })

export const SHAPE_WORDS: Record<string, string> = {
  '1:1': 'Square', '4:5': 'Portrait (4:5)', '9:16': 'Vertical (9:16)',
}

// "US$1.03": the tools charge in US dollars.
export const usd = (amount: number) => `US$${amount.toFixed(2)}`

// What a piece is, in words: "Profile image", "Instagram picture 2", "Product reel".
export function pieceName(pieceId: string, reelName: string): string {
  if (pieceId === 'reel') return reelName
  if (pieceId === 'profile') return 'Profile image'
  const [place, n] = pieceId.split('-')
  const where = place === 'instagram' ? 'Instagram' : place === 'facebook' ? 'Facebook' : place
  return `${where} picture${n ? ` ${n}` : ''}`
}

// The tile's shape while it's being made, so the grid doesn't jump when the file arrives.
export const ASPECT_CLASS: Record<string, string> = {
  '1:1': 'aspect-square', '4:5': 'aspect-[4/5]', '9:16': 'aspect-[9/16]',
}
