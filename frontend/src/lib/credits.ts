// Each business's monthly credits for making pictures and reels (backend: agent/credits.py):
// 20 pictures and 40 seconds of reel a month, starting again on the 1st (Sydney time). A
// picture uses one picture credit; a reel uses one credit per second. A piece that fails
// gets its credits back.
//   GET /api/credits

import { api } from '@/lib/api'

export type Allowance = { used: number; limit: number; left: number }
export type Credits = { month: string; resets_on: string; pictures: Allowance; reel_seconds: Allowance }
export type CreditsNeeded = { pictures: number; reel_seconds: number }

export const getCredits = (signal?: AbortSignal) => api<Credits>('/api/credits', { signal })

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

// "3 pictures and 6 seconds of reel", "1 picture", "8 seconds of reel".
export function creditWords(need: CreditsNeeded): string {
  const parts = [
    need.pictures ? plural(need.pictures, 'picture', 'pictures') : '',
    need.reel_seconds ? `${plural(need.reel_seconds, 'second', 'seconds')} of reel` : '',
  ].filter(Boolean)
  return parts.join(' and ') || 'no credits'
}

// What doesn't fit in what's left this month, in words, or null if it all fits.
export function shortBy(need: CreditsNeeded, credits: Credits): string | null {
  const problems = [
    need.pictures > credits.pictures.left ? `${plural(credits.pictures.left, 'picture', 'pictures')} left` : '',
    need.reel_seconds > credits.reel_seconds.left ? `${plural(credits.reel_seconds.left, 'second', 'seconds')} of reel left` : '',
  ].filter(Boolean)
  return problems.length ? `You have ${problems.join(' and ')} this month.` : null
}

// "1 January": when the credits start again.
export const resetsOn = (credits: Credits) =>
  new Date(`${credits.resets_on}T00:00:00`).toLocaleDateString('en-AU', { day: 'numeric', month: 'long' })
