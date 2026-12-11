import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { Check, ChevronDown, type LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'

// A small dropdown of tick boxes above the campaign's message box: where to post, and which
// listings FIGGO may use. Opens upwards (the message box sits at the bottom of the screen).
// Escape or a click outside closes it; the keyboard reaches every box.

export type PickItem = { id: string; label: string; detail?: string; media?: ReactNode }

export function ChoicePicker({ icon: Icon, label, title, items, chosen, onChange, empty, footer, disabled = false }: {
  icon: LucideIcon; label: string; title: string; items: PickItem[]; chosen: string[]
  onChange: (ids: string[]) => void; empty?: ReactNode; footer?: ReactNode; disabled?: boolean
}) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const panelId = useId()

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const toggle = (id: string) => onChange(chosen.includes(id) ? chosen.filter(c => c !== id) : [...chosen, id])
  const all = items.length > 0 && items.every(i => chosen.includes(i.id))

  return (
    <div ref={box} className="relative min-w-0">
      <button type="button" disabled={disabled} onClick={() => setOpen(o => !o)}
        aria-expanded={open} aria-controls={panelId} title={title}
        className={cn('inline-flex h-8 max-w-full items-center gap-1.5 rounded-md border bg-background px-2.5 text-xs font-medium text-foreground transition-colors pointer-coarse:h-10',
          'hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring disabled:opacity-60',
          open && 'border-ring')}>
        <Icon className="size-3.5 shrink-0 text-leaf-ink" aria-hidden="true" />
        <span className="truncate">{label}</span>
        <ChevronDown className={cn('size-3.5 shrink-0 text-muted-foreground transition-transform', open && 'rotate-180')} aria-hidden="true" />
      </button>
      {open && (
        <div id={panelId} role="group" aria-label={title}
          className="fade-in absolute bottom-full left-0 z-20 mb-2 w-[min(20rem,calc(100vw-3rem))] rounded-lg border bg-card p-2 shadow-lift">
          <div className="flex items-center justify-between gap-2 px-2 pt-1 pb-2">
            <p className="text-xs font-semibold text-muted-foreground">{title}</p>
            {items.length > 1 && (
              <button type="button" onClick={() => onChange(all ? [] : items.map(i => i.id))}
                className="rounded text-xs font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-ring">
                {all ? 'Clear all' : 'Choose all'}
              </button>
            )}
          </div>
          {items.length === 0 && <div className="px-2 pb-2 text-sm text-muted-foreground">{empty}</div>}
          <ul className="max-h-64 space-y-0.5 overflow-y-auto">
            {items.map(item => {
              const on = chosen.includes(item.id)
              return (
                <li key={item.id}>
                  <label className="flex min-h-10 cursor-pointer items-center gap-3 rounded-md px-2 py-1.5 hover:bg-muted">
                    <input type="checkbox" checked={on} onChange={() => toggle(item.id)} className="peer sr-only" />
                    <span aria-hidden="true" className={cn('grid size-4.5 shrink-0 place-items-center rounded border transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ring',
                      on ? 'border-primary bg-primary text-primary-foreground' : 'border-input bg-card')}>
                      {on && <Check className="size-3" strokeWidth={3} />}
                    </span>
                    {item.media}
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm">{item.label}</span>
                      {item.detail && <span className="block truncate text-xs text-muted-foreground">{item.detail}</span>}
                    </span>
                  </label>
                </li>
              )
            })}
          </ul>
          {footer && <div className="border-t px-2 pt-2 mt-1 text-xs text-muted-foreground">{footer}</div>}
        </div>
      )}
    </div>
  )
}
