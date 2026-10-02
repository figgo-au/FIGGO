import { useSyncExternalStore } from 'react'
import { brand } from '@/config/brand'

// Which colour scheme is showing. brand.palette is the shipped choice. Opening a page with
// ?palette in the URL shows a picker that overrides it per browser, for comparing options;
// without ?palette any saved override is ignored, so nobody gets stuck on an old trial.

export const PALETTES = [
  { id: 'cobalt', label: 'Cobalt', note: 'Modern SaaS: cobalt, navy, coral', swatch: ['oklch(0.52 0.21 264)', 'oklch(0.21 0.055 272)', 'oklch(0.68 0.18 38)'] },
  { id: 'navy', label: 'Navy & sky', note: 'Trust: navy, sky blue, white', swatch: ['oklch(0.55 0.14 240)', 'oklch(0.24 0.07 280)', 'oklch(0.80 0.12 230)'] },
  { id: 'emerald', label: 'Emerald', note: 'Growth: charcoal, emerald, amber', swatch: ['oklch(0.53 0.13 160)', 'oklch(0.20 0.01 260)', 'oklch(0.80 0.15 75)'] },
  { id: 'royal', label: 'Royal & gold', note: 'Royal blue, midnight, gold', swatch: ['oklch(0.46 0.19 266)', 'oklch(0.19 0.06 268)', 'oklch(0.82 0.13 85)'] },
  { id: 'ocean', label: 'Ocean', note: 'Azure, deep navy, mint', swatch: ['oklch(0.53 0.15 245)', 'oklch(0.22 0.05 255)', 'oklch(0.84 0.12 170)'] },
  { id: 'harbour', label: 'Harbour', note: 'Cobalt, navy, warm amber', swatch: ['oklch(0.50 0.17 258)', 'oklch(0.22 0.06 270)', 'oklch(0.80 0.15 70)'] },
  { id: 'slate', label: 'Slate', note: 'Bright blue, slate grey, orange', swatch: ['oklch(0.55 0.20 262)', 'oklch(0.28 0.025 250)', 'oklch(0.72 0.17 50)'] },
] as const
export type PaletteId = (typeof PALETTES)[number]['id']

const KEY = 'ct-palette'
const listeners = new Set<() => void>()

function read(): PaletteId {
  if (!pickerEnabled()) return brand.palette
  try {
    const v = localStorage.getItem(KEY)
    if (PALETTES.some(p => p.id === v)) return v as PaletteId
  } catch { /* storage blocked: use the shipped palette */ }
  return brand.palette
}

export function applyPalette() {
  document.documentElement.dataset.palette = read()
}

export function setPalette(id: PaletteId) {
  try { localStorage.setItem(KEY, id) } catch { /* won't persist */ }
  applyPalette()
  listeners.forEach(l => l())
}

export function usePalette() {
  return useSyncExternalStore(
    fn => { listeners.add(fn); return () => listeners.delete(fn) },
    read,
    () => brand.palette,
  )
}

// Remembered for the visit, so the picker survives in-app navigation once opened.
let pickerOn = false
export function pickerEnabled() {
  if (!pickerOn && typeof window !== 'undefined' && new URLSearchParams(window.location.search).has('palette')) pickerOn = true
  return pickerOn
}
