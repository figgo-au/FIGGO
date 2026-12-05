import { Clapperboard, ImageIcon } from 'lucide-react'
import { REEL_NAME } from '@/lib/listingChoices'
import { SHAPE_WORDS, pieceName, type Draft } from '@/lib/making'
import { cn } from '@/lib/utils'
import { ChangeForm } from './ChangeForm'

// The prompts written for each picture and the reel, for the owner to read before anything
// is made. Each can be ticked to make now or left for later, and written again with a
// change: one piece at a time, without touching the others.

export function DraftPrompts({ drafts, chosen, onToggle, onRewrite, busyId, disabled }: {
  drafts: Draft[]
  chosen: Set<string>
  onToggle: (id: string) => void
  onRewrite: (id: string, change: string) => void
  busyId: string | null             // the draft being written again
  disabled: boolean
}) {
  return (
    <ul className="space-y-3" aria-label="Prompts to check">
      {drafts.map(d => {
        const name = pieceName(d.piece_id, REEL_NAME)
        const on = chosen.has(d.id)
        const Icon = d.kind === 'video' ? Clapperboard : ImageIcon
        return (
          <li key={d.id} className={cn('space-y-2.5 rounded-2xl border-2 bg-background px-4 py-3 transition-colors',
            on ? 'border-primary/50' : 'border-transparent')}>
            <div className="flex items-start gap-3">
              <input id={`make-${d.id}`} type="checkbox" checked={on} disabled={disabled || d.stale}
                onChange={() => onToggle(d.id)}
                className="mt-1 size-4.5 shrink-0 accent-primary pointer-coarse:size-5" />
              <label htmlFor={`make-${d.id}`} className="min-w-0 flex-1 cursor-pointer">
                <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                  <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
                  <span className="font-medium">{name}</span>
                  <span className="text-sm text-muted-foreground">
                    {SHAPE_WORDS[d.aspect_ratio ?? ''] ?? d.aspect_ratio}
                    {d.kind === 'video' && d.seconds ? ` · ${d.seconds} seconds` : ''}
                    {' · '}{d.kind === 'video' ? `${d.credits} reel seconds` : '1 picture credit'}
                  </span>
                </span>
                {d.change && <span className="mt-1 block text-sm text-leaf-ink">You asked: “{d.change}”</span>}
              </label>
            </div>
            {d.scene && <p className="text-sm leading-relaxed break-words">{d.scene}</p>}
            <details className="text-sm">
              <summary className="cursor-pointer text-primary underline-offset-4 hover:underline">
                The whole prompt{d.prompt_by === 'rules' ? ' (written by FIGGO’s rules)' : ''}
              </summary>
              <p className="mt-2 leading-relaxed whitespace-pre-line break-words text-muted-foreground">{d.prompt}</p>
            </details>
            {!d.stale && (
              <ChangeForm label="Write it again" busy={busyId === d.id} disabled={disabled}
                onSubmit={change => onRewrite(d.id, change)} />
            )}
          </li>
        )
      })}
    </ul>
  )
}
