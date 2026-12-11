import { useRef, useState } from 'react'
import { CalendarDays, Check, CircleCheck, ImagePlus, LoaderCircle, MessageCircleQuestion, SkipForward } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { fieldClass } from '@/components/ui/field-class'
import { photoProblem } from '@/lib/products'
import { answersText, dayLabel, isoDay, quickDates, unanswered, type Answer, type Question } from '@/lib/campaigns'
import { cn } from '@/lib/utils'

// FIGGO's questions as a card the owner answers with taps (DESIGN.md has no pattern for
// this yet: built from the field, chip and button looks). Each question is one of:
//   choice / choices   suggestions as chips (one, or any), and "Something else" to type
//   text               a short answer
//   date               quick picks (lib/campaigns.ts, quickDates) or a calendar
//   photo              add a photo; it's kept with the campaign for FIGGO to use
//   listings           pick from the listings chosen for this campaign
// "Send answers" sends them as one message; "Skip" lets FIGGO plan with what it has.

export type ListingOption = { id: string; name: string }

const chip = (on: boolean) => cn(
  'inline-flex min-h-9 items-center gap-1.5 rounded-md border px-3 text-left text-sm transition-colors pointer-coarse:min-h-11',
  'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:pointer-events-none',
  on ? 'border-primary bg-leaf-soft font-medium text-foreground' : 'bg-card text-foreground hover:border-primary/40 hover:bg-muted/60')

export function QuestionCard({ intro, questions, answered, disabled, listings, onSend, onPhoto }: {
  intro: string; questions: Question[]; answered: boolean; disabled: boolean
  listings: ListingOption[]; onSend: (text: string) => void
  onPhoto: (file: File, question: string) => Promise<void>
}) {
  // Today, fixed while the card is open (for the quick dates and the calendar's first day).
  const [today] = useState(() => new Date())
  const [answers, setAnswers] = useState<Record<string, Answer>>({})
  const [other, setOther] = useState<Record<string, string>>({})
  const [uploading, setUploading] = useState<string | null>(null)
  const [photoError, setPhotoError] = useState<Record<string, string>>({})
  const files = useRef<Record<string, HTMLInputElement | null>>({})
  
  const set = (id: string, value: Answer) => setAnswers(a => ({ ...a, [id]: value }))
  const toggle = (id: string, label: string) => {
    const now = Array.isArray(answers[id]) ? answers[id] as string[] : []
    set(id, now.includes(label) ? now.filter(x => x !== label) : [...now, label])
  }

  // "Something else" typed: added to the chips' answer when sending.
  const merged = (): Record<string, Answer> => {
    const all: Record<string, Answer> = { ...answers }
    for (const q of questions) {
      const typed = (other[q.id] ?? '').trim()
      if (!typed) continue
      const a = all[q.id]
      all[q.id] = q.kind === 'choices' ? [...(Array.isArray(a) ? a : []), typed] : typed
    }
    return all
  }

  async function addPhoto(q: Question, file: File | undefined) {
    if (!file) return
    const problem = photoProblem(file)
    setPhotoError(e => ({ ...e, [q.id]: problem ?? '' }))
    if (problem) return
    setUploading(q.id)
    try {
      await onPhoto(file, q.question)
      set(q.id, 'Added a photo')
    } catch (e) {
      setPhotoError(err => ({ ...err, [q.id]: e instanceof Error ? e.message : 'That photo couldn’t be added.' }))
    } finally {
      setUploading(null)
    }
  }

  const left = unanswered(questions, merged())

  // Answered: folded to its questions (the owner's answers are the next message), so the
  // chat stays short.
  if (answered) return (
    <details className="group rounded-lg border bg-card">
      <summary className="flex cursor-pointer list-none items-start gap-3 rounded-lg px-4 py-3 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring [&::-webkit-details-marker]:hidden">
        <MessageCircleQuestion className="mt-0.5 size-4 shrink-0 text-leaf-ink" aria-hidden="true" />
        <span className="min-w-0 flex-1 text-sm">
          <span className="font-medium">{intro || 'A few quick questions'}</span>
          <span className="block text-xs text-muted-foreground">
            {questions.length} {questions.length === 1 ? 'question' : 'questions'} · <span className="group-open:hidden">show</span><span className="hidden group-open:inline">hide</span>
          </span>
        </span>
        <span className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-leaf-ink"><CircleCheck className="size-3.5" aria-hidden="true" />Answered</span>
      </summary>
      <ol className="list-decimal space-y-1 border-t py-3 pr-4 pl-11 text-sm text-muted-foreground marker:tabular-nums">
        {questions.map(q => <li key={q.id}>{q.question}</li>)}
      </ol>
    </details>
  )

  return (
    <div className={cn('rounded-lg border bg-card', !disabled && 'border-primary/40 shadow-soft')}>
      <div className="flex items-start gap-3 border-b px-4 py-3">
        <MessageCircleQuestion className="mt-0.5 size-4 shrink-0 text-leaf-ink" aria-hidden="true" />
        <p className="text-sm font-medium">{intro || 'A few quick questions'}</p>
      </div>
      <fieldset disabled={disabled} className="space-y-5 px-4 py-4">
        {questions.map((q, n) => (
          <div key={q.id} className="space-y-2">
            <p className="text-sm font-semibold"><span className="mr-1.5 text-muted-foreground tabular-nums">{n + 1}.</span>{q.question}</p>

            {(q.kind === 'choice' || q.kind === 'choices') && (
              <div className="flex flex-wrap gap-2" role={q.kind === 'choice' ? 'radiogroup' : 'group'} aria-label={q.question}>
                {q.options.map(o => {
                  const on = q.kind === 'choice' ? answers[q.id] === o.label
                    : Array.isArray(answers[q.id]) && (answers[q.id] as string[]).includes(o.label)
                  return (
                    <button key={o.label} type="button" role={q.kind === 'choice' ? 'radio' : 'checkbox'} aria-checked={on}
                      onClick={() => q.kind === 'choice' ? set(q.id, on ? '' : o.label) : toggle(q.id, o.label)} className={chip(on)}>
                      {on && <Check className="size-3.5 shrink-0 text-leaf-ink" aria-hidden="true" />}
                      <span>{o.label}{o.detail && <span className="font-normal text-muted-foreground"> · {o.detail}</span>}</span>
                    </button>
                  )
                })}
              </div>
            )}

            {q.kind === 'listings' && (
              <div className="flex flex-wrap gap-2" role="group" aria-label={q.question}>
                {listings.map(l => {
                  const on = Array.isArray(answers[q.id]) && (answers[q.id] as string[]).includes(l.name)
                  return (
                    <button key={l.id} type="button" role="checkbox" aria-checked={on} onClick={() => toggle(q.id, l.name)} className={chip(on)}>
                      {on && <Check className="size-3.5 shrink-0 text-leaf-ink" aria-hidden="true" />}{l.name}
                    </button>
                  )
                })}
                {!listings.length && <p className="text-sm text-muted-foreground">No listings chosen for this campaign.</p>}
              </div>
            )}

            {q.kind === 'date' && (
              <div className="flex flex-wrap items-center gap-2">
                {quickDates(today).map(d => {
                  const value = `${dayLabel(d.iso)} (${d.iso})`
                  return (
                    <button key={d.label} type="button" aria-pressed={answers[q.id] === value}
                      onClick={() => set(q.id, answers[q.id] === value ? '' : value)} className={chip(answers[q.id] === value)}>
                      {d.label} <span className="text-muted-foreground">{dayLabel(d.iso)}</span>
                    </button>
                  )
                })}
                <label className="inline-flex items-center gap-2 text-sm">
                  <CalendarDays className="size-4 text-muted-foreground" aria-hidden="true" />
                  <span className="sr-only">Pick a date for: {q.question}</span>
                  <input type="date" min={isoDay(today)} className={cn(fieldClass, 'h-9 w-auto pointer-coarse:h-11')}
                    onChange={e => set(q.id, e.target.value ? `${dayLabel(e.target.value)} (${e.target.value})` : '')} />
                </label>
              </div>
            )}

            {q.kind === 'photo' && (
              <div className="flex flex-wrap items-center gap-3">
                <input ref={el => { files.current[q.id] = el }} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only"
                  aria-label={`Add a photo for: ${q.question}`} onChange={e => void addPhoto(q, e.target.files?.[0])} />
                <Button type="button" variant="outline" size="sm" disabled={uploading === q.id || answers[q.id] === 'Added a photo'}
                  onClick={() => files.current[q.id]?.click()}>
                  {uploading === q.id ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : answers[q.id] ? <Check aria-hidden="true" /> : <ImagePlus aria-hidden="true" />}
                  {uploading === q.id ? 'Adding…' : answers[q.id] ? 'Photo added' : 'Add a photo'}
                </Button>
                {photoError[q.id] && <p role="alert" className="text-sm text-destructive">{photoError[q.id]}</p>}
              </div>
            )}

            {(q.kind === 'text' || ((q.kind === 'choice' || q.kind === 'choices') && q.allow_other)) && (
              <input type="text" aria-label={q.kind === 'text' ? q.question : `Something else for: ${q.question}`}
                placeholder={q.kind === 'text' ? (q.placeholder || 'Type your answer') : 'Or type something else'}
                value={q.kind === 'text' ? (typeof answers[q.id] === 'string' ? answers[q.id] as string : '') : (other[q.id] ?? '')}
                onChange={e => q.kind === 'text' ? set(q.id, e.target.value) : setOther(o => ({ ...o, [q.id]: e.target.value }))}
                maxLength={300} className={cn(fieldClass, 'h-10 pointer-coarse:h-11')} />
            )}
          </div>
        ))}

        <div className="flex flex-wrap items-center gap-2 pt-1">
          <Button type="button" disabled={disabled || uploading !== null || left === questions.length}
            onClick={() => onSend(answersText(questions, merged()))}>
            Send answers
          </Button>
          <Button type="button" variant="ghost" disabled={disabled || uploading !== null}
            onClick={() => onSend(answersText(questions, {}))}>
            <SkipForward aria-hidden="true" />Skip, just plan it
          </Button>
          {left > 0 && left < questions.length && (
            <span className="text-xs text-muted-foreground">{left} left unanswered: FIGGO will choose for you.</span>
          )}
        </div>
      </fieldset>
    </div>
  )
}
