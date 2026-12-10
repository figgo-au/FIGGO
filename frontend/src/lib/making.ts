// Making the pictures and reel the owner chose (backend: agent/making.py).
//
//   POST /api/products/{id}/listing-requests/waiting/prompts   free: write every prompt
//   POST /api/products/{id}/outputs/{output}/rewrite            free: write one prompt again,
//                                                               or a made one, to make it again
//   POST /api/products/{id}/listing-requests/waiting/make      make the prompts chosen
//   GET  /api/products/{id}/outputs                             progress; each ask moves it on
//
// While anything is still being made, the page asks every few seconds: that is what makes
// them (there is no worker on the server). Making uses the month's credits (lib/credits.ts).

import { api } from '@/lib/api'
import type { Credits } from '@/lib/credits'
import type { RequestPayload } from '@/lib/listingChoices'

export type Output = {
  id: string
  piece_id: string                  // "profile", "instagram-1", "reel"...
  kind: 'image' | 'video'
  status: 'working' | 'done' | 'failed'
  url: string | null                // the finished file, once there is one
  error: string | null
  aspect_ratio: string | null       // "1:1", "4:5", "9:16", "16:9"
  seconds: number | null            // a reel's length
  scene: string | null
  change: string | null             // what the owner asked to change, if it was made again
  prompt_by: string | null
  elapsed_seconds: number | null    // how long it has been making; null while waiting its turn
  expected_seconds: number          // about how long it takes (for the progress bar)
}

// A prompt written for the owner to check before anything is made.
export type Draft = {
  id: string
  request_id: string
  piece_id: string
  kind: 'image' | 'video'
  aspect_ratio: string | null
  seconds: number | null
  scene: string | null              // the part written for this product
  prompt: string                    // the whole prompt, FIGGO's rules included
  change: string | null             // what the owner asked to change, if written again
  prompt_by: string | null          // "ai" or "rules"
  stale: boolean                    // the choices changed after it was written
  credits: number                   // 1 for a picture; a reel's seconds
}

export type Progress = {
  request: { id: string; status: 'making' | 'made'; choices: RequestPayload } | null
  outputs: Output[]
  drafts: Draft[]
  credits: Credits
}

// How often the page asks while something is being made. A picture takes about 15 seconds,
// a reel about a minute.
export const ASK_EVERY_MS = 4000

// Each ask moves the making along, which can wait on the picture tool for half a minute.
// `look` only reads: what the page asks when it opens, so it shows at once.
export const getProgress = (productId: string, signal?: AbortSignal, look = false) =>
  api<Progress>(`/api/products/${productId}/outputs${look ? '?look=true' : ''}`, { signal })

// Writes the prompts not written yet (or edited since); or just one piece's; or all again.
export const writePrompts = (productId: string, which: { piece_id?: string; everything?: boolean } = {}) =>
  api<Progress>(`/api/products/${productId}/listing-requests/waiting/prompts`, { method: 'POST', json: which })

export const rewritePrompt = (productId: string, outputId: string, change: string) =>
  api<Progress>(`/api/products/${productId}/outputs/${outputId}/rewrite`, { method: 'POST', json: { change } })

// Makes exactly the prompts chosen (all of one request).
export const startMaking = (productId: string, draftIds: string[]) =>
  api<Progress>(`/api/products/${productId}/listing-requests/waiting/make`,
    { method: 'POST', json: { prompt_ids: draftIds } })

// What the chosen drafts use: {pictures, reel_seconds}.
export const draftCredits = (drafts: Draft[]) => ({
  pictures: drafts.filter(d => d.kind === 'image').reduce((n, d) => n + d.credits, 0),
  reel_seconds: drafts.filter(d => d.kind === 'video').reduce((n, d) => n + d.credits, 0),
})

export const SHAPE_WORDS: Record<string, string> = {
  '1:1': 'Square', '4:5': 'Portrait (4:5)', '9:16': 'Vertical (9:16)', '16:9': 'Wide (16:9)',
}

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
  '1:1': 'aspect-square', '4:5': 'aspect-[4/5]', '9:16': 'aspect-[9/16]', '16:9': 'aspect-video',
}
