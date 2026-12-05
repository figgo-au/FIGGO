import { REEL_NAME } from '@/lib/listingChoices'
import { SHAPE_WORDS, pieceName, usd, type Prompts } from '@/lib/making'

// The prompts written for each picture and the reel, for the owner to read before anything
// is made: the scene written for their product first, the whole prompt (with FIGGO's rules)
// one tap away.

export function DraftPrompts({ prompts }: { prompts: Prompts }) {
  return (
    <ol className="space-y-3" aria-label="Prompts to check">
      {prompts.pieces.map(p => (
        <li key={p.id} className="space-y-2 rounded-2xl bg-background px-4 py-3">
          <p className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
            <span className="font-medium">{pieceName(p.piece_id, REEL_NAME)}</span>
            <span className="text-sm text-muted-foreground">
              {SHAPE_WORDS[p.aspect_ratio ?? ''] ?? p.aspect_ratio} · about {usd(p.estimate_usd)}
            </span>
          </p>
          {p.scene && <p className="text-sm leading-relaxed break-words">{p.scene}</p>}
          <details className="text-sm">
            <summary className="cursor-pointer text-primary underline-offset-4 hover:underline">
              The whole prompt{p.prompt_by === 'rules' ? ' (written by FIGGO’s rules)' : ''}
            </summary>
            <p className="mt-2 leading-relaxed whitespace-pre-line break-words text-muted-foreground">{p.prompt}</p>
          </details>
        </li>
      ))}
    </ol>
  )
}
