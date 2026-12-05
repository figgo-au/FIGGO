import { useId, useState, type FormEvent } from 'react'
import { LoaderCircle, RefreshCw } from 'lucide-react'
import { textareaClass } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

// "Write it again" / "Make it again": a button that opens a small form asking what should be
// different. Writing the prompt again is free; nothing is made until the owner chooses to.

const MAX = 300

export function ChangeForm({ label, busy, disabled, onSubmit }: {
  label: string                     // "Write it again", "Make it again"
  busy: boolean
  disabled?: boolean
  onSubmit: (change: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [change, setChange] = useState('')
  const id = useId()

  if (!open) {
    return (
      <Button type="button" variant="outline" size="sm" onClick={() => setOpen(true)} disabled={disabled || busy}>
        {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <RefreshCw aria-hidden="true" />}
        {busy ? 'Writing…' : label}
      </Button>
    )
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit(change.trim())
    setOpen(false)
    setChange('')
  }

  return (
    <form onSubmit={submit} className="w-full space-y-2 rounded-xl bg-muted/60 p-3">
      <label htmlFor={id} className="text-sm font-medium">What should be different? <span className="font-normal text-muted-foreground">(optional)</span></label>
      <textarea id={id} value={change} maxLength={MAX} rows={2} autoFocus
        onChange={e => setChange(e.target.value)}
        placeholder="For example: brighter, more Christmassy, the bottle a little bigger."
        className={cn(textareaClass, 'min-h-16 bg-card')} />
      <p className="text-xs text-muted-foreground">A new prompt is written for you to check. Nothing is made yet.</p>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={disabled || busy}><RefreshCw aria-hidden="true" />Write the new prompt</Button>
        <Button type="button" variant="ghost" size="sm" onClick={() => { setOpen(false); setChange('') }}>Cancel</Button>
      </div>
    </form>
  )
}
