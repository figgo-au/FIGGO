// About your business (11 Dec 2026): what the owner tells FIGGO beyond the name and kind.
// Asked straight after set-up and editable in Settings; the campaign planner reads it. The
// server checks the same rules (backend/business_profile.py, ProfileIn).

import { api } from './api'

export const TONES = [
  { value: 'friendly', label: 'Friendly and warm' },
  { value: 'premium', label: 'Premium and elegant' },
  { value: 'playful', label: 'Fun and playful' },
  { value: 'professional', label: 'Professional' },
  { value: 'bold', label: 'Bold and energetic' },
] as const

export type Tone = (typeof TONES)[number]['value']

export type Profile = {
  about: string; website: string; phone: string; address: string; audience: string
  tone: Tone | ''; colours: string[]; has_logo: boolean
}
export type ProfileValues = Omit<Profile, 'has_logo'>
export type ProfileErrors = Partial<Record<keyof ProfileValues, string>>

export const EMPTY_PROFILE: ProfileValues = {
  about: '', website: '', phone: '', address: '', audience: '', tone: '', colours: [],
}

export const LIMITS = { about: 1000, website: 200, phone: 40, address: 200, audience: 300 } as const
export const MAX_COLOURS = 3
export const LOGO_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/avif']
export const MAX_LOGO_BYTES = 5 * 1024 * 1024

const WEBSITE = /^(https?:\/\/)?[\w-]+(\.[\w-]+)+(\/\S*)?$/i
const HEX = /^#[0-9a-f]{6}$/i

export function validateProfile(values: ProfileValues): ProfileErrors {
  const errors: ProfileErrors = {}
  for (const field of Object.keys(LIMITS) as (keyof typeof LIMITS)[]) {
    if (values[field].trim().length > LIMITS[field]) errors[field] = `Keep it under ${LIMITS[field]} characters.`
  }
  if (!errors.website && values.website.trim() && !WEBSITE.test(values.website.trim())) {
    errors.website = 'Enter a web address, like yourbusiness.com.au.'
  }
  if (values.colours.length > MAX_COLOURS || values.colours.some(c => !HEX.test(c))) {
    errors.colours = `Up to ${MAX_COLOURS} colours.`
  }
  return errors
}

// What's saved: trimmed, colours in one spelling.
export function cleanProfile(values: ProfileValues): ProfileValues {
  return {
    about: values.about.trim(), website: values.website.trim(), phone: values.phone.trim(),
    address: values.address.trim(), audience: values.audience.trim(), tone: values.tone,
    colours: values.colours.map(c => c.toLowerCase()),
  }
}

// How much of the About section is filled in: the logo and four main answers, for Home's
// nudge and the planner's screen. Never a percentage on screen, just "3 of 5".
export function filledIn(profile: Profile): { done: number; of: number } {
  const parts = [profile.has_logo, !!profile.about, !!profile.address || !!profile.website,
    !!profile.audience, !!profile.tone]
  return { done: parts.filter(Boolean).length, of: parts.length }
}

export function logoProblem(file: { type: string; size: number }): string | null {
  if (!LOGO_TYPES.includes(file.type)) return 'Use a PNG, JPG or WebP file.'
  if (file.size > MAX_LOGO_BYTES) return 'That logo is over 5 MB. Try a smaller file.'
  return null
}

export const getProfile = (signal?: AbortSignal) => api<Profile>('/api/business/profile', { signal })
export const saveProfile = (values: ProfileValues) =>
  api<Profile>('/api/business/profile', { method: 'PUT', json: cleanProfile(values) })
export const uploadLogo = (file: File) =>
  api<{ has_logo: boolean }>('/api/business/logo', { method: 'POST', body: file, headers: { 'Content-Type': file.type } })
export const removeLogo = () => api<{ has_logo: boolean }>('/api/business/logo', { method: 'DELETE' })
// A new address after each change, so the browser shows the new logo at once.
export const logoUrl = (version: number) => `/api/business/logo?v=${version}`
