import { useSyncExternalStore } from 'react'
import { brand } from '@/config/brand'

// Which colour scheme is showing. brand.palette is the shipped choice; while we are still
// choosing, the palette picker (dev builds, or any build with ?palette in the URL) can
// override it per browser so the team can compare live.

export const PALETTES = [
  { id: 'cobalt', label: 'Cobalt', note: 'Modern SaaS: cobalt, navy, coral', swatch: ['oklch(0.52 0.21 264)', 'oklch(0.21 0.055 272)', 'oklch(0.68 0.18 38)'] },
  { id: 'navy', label: 'Navy & sky', note: 'Trust: navy, sky blue, white', swatch: ['oklch(0.55 0.14 240)', 'oklch(0.24 0.07 280)', 'oklch(0.80 0.12 230)'] },
  { id: 'emerald', label: 'Emerald', note: 'Growth: charcoal, emerald, amber', swatch: ['oklch(0.53 0.13 160)', 'oklch(0.20 0.01 260)', 'oklch(0.80 0.15 75)'] },
] as const
export type PaletteId = (typeof PALETTES)[number]['id']

const KEY = 'ct-palette'
const listeners = new Set<() => void>()

function read(): PaletteId {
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

export const pickerEnabled = () =>
  import.meta.env.DEV || new URLSearchParams(window.location.search).has('palette')
