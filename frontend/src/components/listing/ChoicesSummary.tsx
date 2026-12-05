import { Clapperboard } from 'lucide-react'
import {
  PLACES, REEL_NAME, needsOffer, picturesFor, reelShapeName, reelTemplateWords, sharesInstagram, templateWords,
  type ListingChoices,
} from '@/lib/listingChoices'
import { PlaceIcon } from './parts'

// The owner's choices in words: on the last step, and on the product's page once saved.

export function PicturesSummary({ choices }: { choices: ListingChoices }) {
  const chosen = PLACES.filter(p => choices.pictures[p.id].on)
  if (!chosen.length) return <p className="text-muted-foreground">No pictures this time.</p>
  return (
    <div className="space-y-3">
      <ul className="space-y-3">
        {chosen.map(p => {
          const c = choices.pictures[p.id]
          const shared = p.id === 'facebook' && sharesInstagram(choices)
          const n = picturesFor(choices, p.id)
          return (
            <li key={p.id} className="flex items-start gap-3 rounded-2xl bg-background px-4 py-3">
              <PlaceIcon id={p.id} className="mt-0.5 size-8" />
              <div className="min-w-0 space-y-0.5">
                <p className="font-medium">
                  {p.name}
                  <span className="font-normal text-muted-foreground"> · {shared ? 'same as Instagram' : `${n} ${n === 1 ? 'picture' : 'pictures'}`}</span>
                </p>
                {!shared && <p className="text-sm text-muted-foreground">{templateWords(p.id, c.templates)}</p>}
                {!shared && c.note.trim() && <p className="text-sm break-words">“{c.note.trim()}”</p>}
                {!shared && c.logo && <p className="text-sm text-muted-foreground">With your logo and business name</p>}
              </div>
            </li>
          )
        })}
      </ul>
      {needsOffer(choices) && choices.offer.text.trim() && (
        <p className="text-sm"><span className="font-medium">Offer shown:</span> {choices.offer.text.trim()}</p>
      )}
    </div>
  )
}

export function ReelSummary({ choices }: { choices: ListingChoices }) {
  const reel = choices.reel
  if (!reel.on) return <p className="text-muted-foreground">No reel this time.</p>
  return (
    <div className="flex items-start gap-3 rounded-2xl bg-background px-4 py-3">
      <span aria-hidden="true" className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl bg-leaf-soft text-leaf-ink">
        <Clapperboard className="size-4" />
      </span>
      <div className="min-w-0 space-y-0.5">
        <p className="font-medium">{REEL_NAME}<span className="font-normal text-muted-foreground"> · {reel.seconds} seconds, {reelShapeName(reel.shape).toLowerCase()} ({reel.shape})</span></p>
        <p className="text-sm text-muted-foreground">{reelTemplateWords(reel.template)}</p>
        {reel.note.trim() && <p className="text-sm break-words">“{reel.note.trim()}”</p>}
        {reel.logo && <p className="text-sm text-muted-foreground">Ends with your logo and business name</p>}
      </div>
    </div>
  )
}
