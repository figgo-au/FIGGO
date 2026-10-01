import { useState } from 'react'
import { Palette, X } from 'lucide-react'
import { PALETTES, pickerEnabled, setPalette, usePalette } from '@/lib/palette'
import { cn } from '@/lib/utils'

// Floating "try a colour scheme" control, for choosing the brand palette together.
// Only in dev builds, or with ?palette in the URL. Remove once the palette is decided.
export function PalettePicker() {
  const current = usePalette()
  const [open, setOpen] = useState(false)
  if (!pickerEnabled()) return null

  return (
    <div className="fixed bottom-4 right-4 z-50">
      {open ? (
        <div className="w-64 rounded-xl border bg-popover p-2 text-popover-foreground shadow-2xl animate-in fade-in slide-in-from-bottom-2">
          <div className="flex items-center justify-between px-2 py-1.5">
            <p className="text-xs font-semibold">Colour scheme</p>
            <button onClick={() => setOpen(false)} aria-label="Close" className="rounded p-1 text-muted-foreground hover:bg-accent"><X className="size-3.5" /></button>
          </div>
          <div role="radiogroup" aria-label="Colour scheme" className="max-h-[70vh] space-y-1 overflow-y-auto">
            {PALETTES.map(p => (
              <button key={p.id} role="radio" aria-checked={current === p.id} onClick={() => setPalette(p.id)}
                className={cn('flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left transition-colors hover:bg-accent',
                  current === p.id && 'bg-accent')}>
                <span className="flex -space-x-1.5">
                  {p.swatch.map(c => <span key={c} className="size-5 rounded-full ring-2 ring-popover" style={{ background: c }} />)}
                </span>
                <span className="min-w-0">
                  <span className="block text-sm font-medium">{p.label}</span>
                  <span className="block truncate text-xs text-muted-foreground">{p.note}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <button onClick={() => setOpen(true)}
          className="inline-flex items-center gap-2 rounded-full border bg-popover px-3 py-2 text-xs font-medium text-popover-foreground shadow-lg transition-transform hover:scale-105">
          <Palette className="size-3.5" /> Colours
        </button>
      )}
    </div>
  )
}
