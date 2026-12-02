import type { ReactNode, Ref } from 'react'
import { ArrowLeft, ArrowRight, Check, ImageIcon } from 'lucide-react'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { Button } from '@/components/ui/button'
import { STEPS, type PlatformId, type StepId } from '@/lib/listingChoices'
import { cn } from '@/lib/utils'

// Small parts shared by the Add product steps (pages/products/NewListingPage.tsx).

// Where the owner is: Product, Pictures, Reel, Check. Steps can be revisited once the
// product is saved (`canGo`).
export function Stepper({ current, canGo, onGo, ref }: {
  current: StepId; canGo: boolean; onGo: (step: StepId) => void; ref?: Ref<HTMLElement>
}) {
  const at = STEPS.findIndex(s => s.id === current)
  return (
    <nav ref={ref} tabIndex={-1} aria-label="Steps" className="mb-6 outline-none sm:mb-8">
      <ol className="grid grid-cols-4 gap-1.5 sm:gap-3">
        {STEPS.map((s, i) => {
          const state = i < at ? 'done' : i === at ? 'current' : 'next'
          const body = (
            <>
              <span aria-hidden="true" className={cn('h-1.5 w-full rounded-full',
                state === 'next' ? 'bg-border' : 'bg-primary')} />
              <span className="flex flex-col items-start gap-1 text-[13px] min-[400px]:flex-row min-[400px]:items-center min-[400px]:gap-1.5 sm:text-sm">
                <span aria-hidden="true" className={cn('grid size-5 shrink-0 place-items-center rounded-full text-[11px] font-semibold',
                  state === 'next' ? 'bg-muted text-muted-foreground' : 'bg-primary text-primary-foreground')}>
                  {state === 'done' ? <Check className="size-3" /> : i + 1}
                </span>
                <span className={cn('truncate', state === 'current' ? 'font-semibold text-foreground' : 'text-muted-foreground group-hover:text-foreground')}>{s.label}</span>
              </span>
            </>
          )
          return (
            <li key={s.id} aria-current={state === 'current' ? 'step' : undefined}>
              {canGo && state !== 'current' ? (
                <button type="button" onClick={() => onGo(s.id)}
                  className="group flex w-full flex-col items-start gap-2 rounded-lg pb-1 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
                  {body}<span className="sr-only">{state === 'done' ? '(done)' : ''}</span>
                </button>
              ) : (
                <div className="flex flex-col items-start gap-2 pb-1">{body}</div>
              )}
            </li>
          )
        })}
      </ol>
    </nav>
  )
}

// The end of a step: the main button (Next, or Save), and Back. Full width on phones, the
// main one first; on wider screens Back sits on the left.
export function StepNav({ next, busy, onBack, back }: {
  next: string; busy?: string | false; onBack?: () => void; back?: ReactNode
}) {
  return (
    <div className="flex flex-col gap-2 pt-2 sm:flex-row-reverse sm:items-center sm:justify-between">
      <Button type="submit" size="lg" disabled={!!busy} className="w-full sm:w-auto">
        {busy || <>{next}<ArrowRight aria-hidden="true" /></>}
      </Button>
      {onBack
        ? <Button type="button" variant="ghost" size="lg" onClick={onBack}><ArrowLeft aria-hidden="true" />Back</Button>
        : back}
    </div>
  )
}

// A tick box with its words and an optional hint underneath.
export function CheckRow({ id, checked, onChange, label, hint }: {
  id: string; checked: boolean; onChange: (checked: boolean) => void; label: ReactNode; hint?: ReactNode
}) {
  return (
    <label htmlFor={id} className="flex cursor-pointer items-start gap-3 rounded-2xl border p-3.5 has-checked:border-primary has-checked:bg-leaf-soft has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring">
      <input id={id} type="checkbox" checked={checked} onChange={e => onChange(e.target.checked)}
        aria-describedby={hint ? `${id}-hint` : undefined}
        className="mt-0.5 size-4 shrink-0 accent-primary outline-none pointer-coarse:size-5" />
      <span className="min-w-0">
        <span className="block text-sm font-medium">{label}</span>
        {hint && <span id={`${id}-hint`} className="mt-0.5 block text-sm text-muted-foreground">{hint}</span>}
      </span>
    </label>
  )
}

// A card to choose: a tick box or a round button, hidden, with a tick in the corner when
// chosen. The whole card is the target.
export function OptionCard({ type, name, checked, disabled, onChange, className, children }: {
  type: 'checkbox' | 'radio'; name?: string; checked: boolean; disabled?: boolean
  onChange: (checked: boolean) => void; className?: string; children: ReactNode
}) {
  return (
    <label className={cn('relative flex h-full cursor-pointer flex-col rounded-2xl border bg-card p-3 transition-colors hover:border-primary/40 has-checked:border-primary has-checked:bg-leaf-soft has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring has-disabled:cursor-not-allowed has-disabled:opacity-50 has-disabled:hover:border-border', className)}>
      <input type={type} name={name} checked={checked} disabled={disabled} onChange={e => onChange(e.target.checked)} className="peer sr-only" />
      {children}
      <span aria-hidden="true" className="absolute top-2 right-2 grid size-6 place-items-center rounded-full border bg-card text-transparent peer-checked:border-primary peer-checked:bg-primary peer-checked:text-primary-foreground">
        <Check className="size-3.5" />
      </span>
    </label>
  )
}

// The mark for each place: Instagram's and Facebook's own, a picture for the profile image.
export function PlaceIcon({ id, className }: { id: PlatformId; className?: string }) {
  if (id === 'profile') {
    return (
      <span aria-hidden="true" className={cn('grid size-9 shrink-0 place-items-center rounded-xl bg-leaf-soft text-leaf-ink', className)}>
        <ImageIcon className="size-5" />
      </span>
    )
  }
  return <PlatformIcon platform={id} className={className} />
}
