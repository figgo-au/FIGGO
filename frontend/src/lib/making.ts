// Making the pictures and reel the owner chose (backend: agent/making.py).
//
//   POST /api/products/{id}/listing-requests/waiting/make   the owner's go-ahead
//   GET  /api/products/{id}/outputs                          progress; each ask moves it on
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

export type Progress = {
  request: { id: string; status: 'making' | 'made'; choices: RequestPayload } | null
  outputs: Output[]
  spent_usd: number
}

// How often the page asks while something is being made. A picture takes about 15 seconds,
// a reel about a minute.
export const ASK_EVERY_MS = 4000

export const getProgress = (productId: string, signal?: AbortSignal) =>
  api<Progress>(`/api/products/${productId}/outputs`, { signal })

export const startMaking = (productId: string) =>
  api<Progress>(`/api/products/${productId}/listing-requests/waiting/make`, { method: 'POST' })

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
