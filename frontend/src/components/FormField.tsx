import type { ReactNode } from 'react'
import { Label } from '@/components/ui/label'

// A labelled form field with its hint or its error underneath. The error replaces the hint,
// and the input should point at whichever is showing (describedBy, in lib/forms.ts).

export function FormField({ id, label, error, hint, children }:
  { id: string; label: string; error?: string; hint?: string; children: ReactNode }) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {error
        ? <p id={`${id}-error`} className="text-sm text-destructive">{error}</p>
        : hint && <p id={`${id}-hint`} className="text-sm text-muted-foreground">{hint}</p>}
    </div>
  )
}

// Plain <select> and <textarea>, looking like the Input component. text-base on phones so
// iPhones don't zoom in while typing.
export const selectClass = 'h-10 w-full rounded-lg border border-input bg-transparent px-2.5 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive sm:text-sm dark:bg-input/30'
export const textareaClass = 'min-h-24 w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive sm:text-sm dark:bg-input/30'
