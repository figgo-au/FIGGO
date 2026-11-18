import { useId, useState, type FormEvent } from 'react'
import { CalendarDays } from 'lucide-react'
import { formatDay } from '@/lib/insights'
import { PERIOD_PICKER_ID, PRESETS, checkDates, type Choice, type Period } from '@/lib/period'
import { cn } from '@/lib/utils'

// The reporting period (FIGG-29): 7, 30 or 90 days, or own dates. Every rule is in
// lib/period.ts; this file only lays it out. Own dates are checked before they are applied:
// a wrong period shows why and changes nothing, so the numbers on screen stay those of the
// period already applied (the ticket's scenario 4).

type Draft = { from: string; to: string; error: string | null }

export function PeriodPicker({ period, choice, onChoose, updating }:
  { period: Period; choice: Choice | null; onChoose: (choice: Choice | null) => void; updating: boolean }) {
  const [draft, setDraft] = useState<Draft | null>(null)       // own dates being chosen
  const formId = useId(), errorId = useId(), fromId = useId(), toId = useId()
  const defaultLabel = PRESETS.find(p => p.name === period.default_preset)?.label ?? '30 days'
  const pressed = draft ? 'custom' : choice === null ? period.default_preset : choice.kind === 'preset' ? choice.name : 'custom'

  const choosePreset = (preset: Choice & { kind: 'preset' }) => {
    setDraft(null)
    onChoose(preset.name === period.default_preset ? null : preset)
  }

  const apply = (event: FormEvent) => {
    event.preventDefault()
    if (!draft) return
    const error = checkDates(draft.from, draft.to, period)
    if (error) {
      setDraft({ ...draft, error })
      return
    }
    setDraft(null)
    onChoose({ kind: 'custom', from: draft.from, to: draft.to })
  }

  const edit = (field: 'from' | 'to', value: string) => draft && setDraft({ ...draft, [field]: value, error: null })

  return (
    <section id={PERIOD_PICKER_ID} tabIndex={-1} aria-label="Reporting period" className="rounded-2xl focus:outline-none">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <div role="group" aria-label="Choose a reporting period"
          className="grid w-full grid-cols-4 gap-1 rounded-2xl bg-muted p-1 sm:inline-grid sm:w-auto sm:rounded-full">
          {PRESETS.map(p => (
            <button key={p.name} type="button" aria-pressed={pressed === p.name}
              onClick={() => choosePreset({ kind: 'preset', name: p.name })} className={segment(pressed === p.name)}>
              {p.label}
            </button>
          ))}
          <button type="button" aria-pressed={pressed === 'custom'} aria-expanded={draft !== null} aria-controls={formId}
            onClick={() => setDraft(draft ?? { from: period.from, to: period.to, error: null })}
            className={cn(segment(pressed === 'custom'), 'inline-flex items-center justify-center gap-1.5')}>
            <CalendarDays className="hidden size-4 sm:block" aria-hidden="true" /> Custom
          </button>
        </div>
        {choice !== null && (
          <button type="button" onClick={() => { setDraft(null); onChoose(null) }}
            className="rounded-sm text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
            Back to the last {defaultLabel}
          </button>
        )}
        <span role="status" className="text-sm text-muted-foreground">{updating ? 'Updating…' : ''}</span>
      </div>

      {draft && (
        // noValidate: the browser's own date checks would show its own bubble instead of ours.
        <form id={formId} onSubmit={apply} noValidate
          className="mt-4 flex max-w-2xl flex-wrap items-end gap-3 rounded-2xl border bg-card p-4 sm:p-5">
          <DateField id={fromId} label="From" value={draft.from} period={period} invalid={!!draft.error}
            describedBy={draft.error ? errorId : undefined} onChange={value => edit('from', value)} />
          <DateField id={toId} label="To" value={draft.to} period={period} invalid={!!draft.error}
            describedBy={draft.error ? errorId : undefined} onChange={value => edit('to', value)} />
          <div className="flex gap-2">
            <button type="submit"
              className="rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
              Apply
            </button>
            <button type="button" onClick={() => setDraft(null)}
              className="rounded-full border px-5 py-2.5 text-sm font-medium hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
              Cancel
            </button>
          </div>
          {draft.error && <p id={errorId} role="alert" className="w-full text-sm font-medium text-destructive">{draft.error}</p>}
          <p className="w-full text-xs text-muted-foreground">
            Up to {period.max_days} days, between {formatDay(period.earliest, true)} and today. Days run on Sydney time.
          </p>
        </form>
      )}
    </section>
  )
}

function DateField({ id, label, value, period, invalid, describedBy, onChange }: {
  id: string; label: string; value: string; period: Period; invalid: boolean; describedBy?: string
  onChange: (value: string) => void
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">{label}</label>
      <input id={id} type="date" value={value} min={period.earliest} max={period.latest} aria-invalid={invalid}
        aria-describedby={describedBy} onChange={event => onChange(event.target.value)}
        className="h-11 rounded-xl border bg-background px-3 text-[15px] aria-invalid:border-destructive focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring" />
    </div>
  )
}

const segment = (on: boolean) => cn(
  'rounded-xl px-2 py-2 text-[13px] leading-tight font-medium transition-colors sm:rounded-full sm:px-4 sm:text-sm sm:whitespace-nowrap',
  'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
  on ? 'bg-primary text-primary-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
)
