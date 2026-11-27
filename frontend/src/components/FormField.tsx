import type { ReactNode } from 'react'
import { fieldClass } from '@/components/ui/field-class'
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

// Plain <select> and <textarea>, looking like the Input component (components/ui/field-class).
export const selectClass = `${fieldClass} h-10 pointer-coarse:h-11`
export const textareaClass = `${fieldClass} min-h-28 py-2.5 leading-relaxed`
