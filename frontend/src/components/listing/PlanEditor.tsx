import { useState } from 'react'
import { Clapperboard, FileText, LoaderCircle, Pencil, Plus, Sparkles, X } from 'lucide-react'
import { Notice } from '@/components/app/page'
import { textareaClass } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import { Pill } from '@/components/ui/pill'
import { fieldClass } from '@/components/ui/field-class'
import {
  LIMITS, REEL_SECONDS, REEL_SHAPES, reelTemplates, needsOffer, place, reelShapeName, validateChoices,
  type ListingChoices,
} from '@/lib/listingChoices'
import { SHAPE_WORDS, type Draft } from '@/lib/making'
import {
  addPiece, addables, canLetFiggoChoose, pieceTitle, piecesOf, removePiece, setAlsoFacebook, setStyle, stylesFor,
  type PlanPiece,
} from '@/lib/planPieces'
import { cn } from '@/lib/utils'
import { ChangeForm } from './ChangeForm'
import { PlaceIcon } from './parts'
import { TemplateSketch } from './TemplateSketch'

// The waiting plan on the product's page, one card per picture and the reel. Each card says
// what it is, and has its prompt once written: tick it to make it, or write it again with a
// change. Each can be edited in place (style, wishes, logo; the reel's length and shape) or
// removed, and pictures or the reel added, without leaving the page. Editing one picture
// only dates that picture's prompt.

export type PlanActions = {
  save: (choices: ListingChoices) => Promise<void>   // the whole plan, as the steps save it
  writeOne: (pieceId: string) => void
  rewrite: (draftId: string, change: string) => void
  toggle: (draftId: string) => void
  cancel: () => void                                  // the whole waiting plan
}

export function PlanEditor({ choices, drafts, ticked, busy, saving, actions, only }: {
  choices: ListingChoices
  drafts: Draft[]                   // the waiting request's prompts
  ticked: Set<string>
  busy: string | null               // a piece or draft id being written, or "all"
  saving: boolean
  actions: PlanActions
  only?: 'picture' | 'reel'         // the Pictures or Reels view: just those
}) {
  const [editing, setEditing] = useState<string | null>(null)
  const all = piecesOf(choices)
  const pieces = all.filter(p => !only || p.kind === only)
  const add = addables(choices).filter(a => !only || (a.what === 'reel') === (only === 'reel'))
  return (
    <div className="space-y-3">
      <ul className="space-y-3" aria-label="What will be made">
        {pieces.map(piece => (
          <li key={piece.id}>
            <PieceCard piece={piece} choices={choices} draft={drafts.find(d => d.piece_id === piece.id) ?? null}
              ticked={ticked} busy={busy} saving={saving} onlyOne={all.length === 1}
              editing={editing === piece.id} onEdit={open => setEditing(open ? piece.id : null)} actions={actions} />
          </li>
        ))}
      </ul>
      {add.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm text-muted-foreground">Add:</span>
          {add.map(a => (
            <Button key={a.label} type="button" variant="outline" size="sm" disabled={saving || editing !== null}
              onClick={() => void actions.save(addPiece(choices, a)).catch(() => { /* shown in the panel */ })}>
              <Plus aria-hidden="true" />{a.label}
            </Button>
          ))}
        </div>
      )}
    </div>
  )
}

function PieceCard({ piece, choices, draft, ticked, busy, saving, onlyOne, editing, onEdit, actions }: {
  piece: PlanPiece; choices: ListingChoices; draft: Draft | null; ticked: Set<string>; busy: string | null
  saving: boolean; onlyOne: boolean; editing: boolean; onEdit: (open: boolean) => void; actions: PlanActions
}) {
  const title = pieceTitle(piece, choices)
  const isReel = piece.kind === 'reel'
  const where = isReel ? choices.reel : choices.pictures[piece.place]
  const templates = isReel ? reelTemplates() : place(piece.place).templates
  const style = templates.find(t => t.id === piece.template)
  const shape = isReel ? `${choices.reel.seconds} seconds, ${reelShapeName(choices.reel.shape).toLowerCase()}` : SHAPE_WORDS[place(piece.place).ratio === 'square' ? '1:1' : '4:5']
  const fresh = draft && !draft.stale
  const writing = busy === piece.id || busy === 'all' || (draft !== null && busy === draft.id)
  const sale = !isReel && piece.template && place(piece.place).templates.find(t => t.id === piece.template)?.needsOffer

  return (
    <article className={cn('rounded-2xl border-2 bg-background p-3 transition-colors sm:p-4',
      fresh && ticked.has(draft.id) ? 'border-primary/50' : 'border-transparent')}>
      <div className="flex gap-3">
        {/* The style's drawing, or the reel's mark. */}
        <div className={cn('shrink-0 overflow-hidden rounded-xl bg-muted', isReel ? 'grid size-16 place-items-center sm:size-20' : 'h-20 w-16 sm:h-24 sm:w-20')}>
          {isReel
            ? <Clapperboard className="size-7 text-leaf-ink" aria-hidden="true" />
            : style && 'sketch' in style ? <TemplateSketch sketch={style.sketch} />
              : <span className="grid size-full place-items-center bg-leaf-soft text-leaf-ink"><Sparkles className="size-6" aria-hidden="true" /></span>}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1 font-medium">
                {!isReel && <PlaceIcon id={piece.place} className="size-5 rounded-md" />}{title}
                {!isReel && piece.alsoFacebook && <Pill tone="neutral">Also on Facebook</Pill>}
              </p>
              <p className="mt-0.5 text-sm text-muted-foreground">
                {style?.name ?? 'FIGGO picks the style'} · {shape} · {isReel ? `${choices.reel.seconds} reel seconds` : '1 picture credit'}
              </p>
            </div>
            <div className="flex shrink-0 gap-1">
              <Button type="button" variant="ghost" size="icon-sm" aria-label={`Edit ${title}`} aria-expanded={editing}
                onClick={() => onEdit(!editing)} disabled={saving}>
                <Pencil aria-hidden="true" />
              </Button>
              <Button type="button" variant="ghost" size="icon-sm"
                aria-label={onlyOne ? `Remove ${title} and cancel this plan` : `Remove ${title}`}
                disabled={saving || editing} title={onlyOne ? 'Cancel this plan' : `Remove ${title}`}
                onClick={() => {
                  if (!onlyOne) { void actions.save(removePiece(choices, piece)).catch(() => { /* shown in the panel */ }); return }
                  if (window.confirm('This is the only thing in your plan. Cancel the plan? What was made before stays.')) actions.cancel()
                }}>
                <X aria-hidden="true" />
              </Button>
            </div>
          </div>
          {where.note.trim() && <p className="mt-1.5 text-sm break-words">“{where.note.trim()}”</p>}
          {(where.logo || sale) && (
            <p className="mt-1 text-sm text-muted-foreground">
              {[where.logo && 'With your logo and name', sale && `Offer: ${choices.offer.text.trim() || 'not written yet'}`].filter(Boolean).join(' · ')}
            </p>
          )}
        </div>
      </div>

      {editing && <PieceEditor piece={piece} choices={choices} saving={saving} onClose={() => onEdit(false)} save={actions.save} />}

      {/* Its prompt. */}
      {!editing && (
        <div className="mt-3 border-t pt-3">
          {writing ? (
            <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
              <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />Writing its prompt…
            </p>
          ) : fresh ? (
            <div className="space-y-2">
              <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
                <input type="checkbox" checked={ticked.has(draft.id)} onChange={() => actions.toggle(draft.id)}
                  disabled={busy !== null || saving} className="size-4 accent-primary pointer-coarse:size-5" />
                Make this one
              </label>
              {draft.change && <p className="text-sm text-leaf-ink">You asked: “{draft.change}”</p>}
              {draft.scene && <p className="text-sm leading-relaxed break-words">{draft.scene}</p>}
              <details className="text-sm">
                <summary className="cursor-pointer text-primary underline-offset-4 hover:underline">The whole prompt</summary>
                <p className="mt-2 leading-relaxed whitespace-pre-line break-words text-muted-foreground">{draft.prompt}</p>
              </details>
              <ChangeForm label="Write it again" busy={false} disabled={busy !== null || saving}
                onSubmit={change => actions.rewrite(draft.id, change)} />
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-muted-foreground">
                {draft?.stale ? 'You changed this, so its prompt needs writing again.' : 'Its prompt isn’t written yet.'}
              </p>
              <Button type="button" variant="outline" size="sm" disabled={busy !== null || saving} onClick={() => actions.writeOne(piece.id)}>
                <FileText aria-hidden="true" />Write its prompt
              </Button>
            </div>
          )}
        </div>
      )}
    </article>
  )
}

// Editing one piece, in place: its style, the wishes and logo for its place, Facebook reuse,
// the offer for a sale post, and the reel's length and shape. Saved as the whole plan.
function PieceEditor({ piece, choices, saving, onClose, save }: {
  piece: PlanPiece; choices: ListingChoices; saving: boolean; onClose: () => void
  save: (choices: ListingChoices) => Promise<void>
}) {
  const [c, setC] = useState(choices)
  const [error, setError] = useState<string | null>(null)
  const isReel = piece.kind === 'reel'
  const current = piecesOf(c).find(p => p.id === piece.id) ?? piece
  const where = isReel ? c.reel : c.pictures[piece.place]
  const several = !isReel && piecesOf(c).filter(p => p.kind === 'picture' && p.place === piece.place).length > 1
  const placeName = isReel ? 'reel' : piece.place === 'profile' ? 'profile image' : `${place(piece.place).name} pictures`
  const styles = current.kind === 'reel' ? reelTemplates() : stylesFor(current, c)
  const setWhere = (change: { note?: string; logo?: boolean }) => setC(prev => {
    const next = structuredClone(prev)
    if (isReel) Object.assign(next.reel, change); else Object.assign(next.pictures[piece.place], change)
    return next
  })

  const submit = async () => {
    const problems = Object.values(validateChoices(c))
    if (problems.length) { setError(problems[0]); return }
    setError(null)
    try {
      await save(c)
      onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That couldn’t be saved.')
    }
  }

  const chip = (on: boolean) => cn('rounded-xl border bg-card px-3 py-2 text-sm transition-colors hover:border-primary/40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
    on && 'border-primary bg-leaf-soft font-medium hover:border-primary')

  return (
    <div className="mt-3 space-y-5 border-t pt-4">
      <fieldset>
        <legend className="text-sm font-medium">Style</legend>
        <div className="mt-2 grid grid-cols-3 gap-2 sm:grid-cols-5">
          {canLetFiggoChoose(current, c) && (
            <button type="button" aria-pressed={current.template === null} onClick={() => setC(setStyle(c, current, null))}
              className={cn(chip(current.template === null), 'flex flex-col items-center gap-1.5 p-2 text-center')}>
              <span className="grid aspect-[4/5] w-full place-items-center rounded-lg bg-leaf-soft text-leaf-ink"><Sparkles className="size-5" aria-hidden="true" /></span>
              <span className="text-xs leading-tight">FIGGO picks</span>
            </button>
          )}
          {styles.map(t => (
            <button key={t.id} type="button" aria-pressed={current.template === t.id} onClick={() => setC(setStyle(c, current, t.id))}
              className={cn(chip(current.template === t.id), 'flex flex-col items-center gap-1.5 p-2 text-center')}>
              {'sketch' in t
                ? <span className="block aspect-[4/5] w-full overflow-hidden rounded-lg"><TemplateSketch sketch={t.sketch} /></span>
                : <span className="grid aspect-[4/5] w-full place-items-center rounded-lg bg-muted"><Clapperboard className="size-5 text-muted-foreground" aria-hidden="true" /></span>}
              <span className="text-xs leading-tight">{t.name}</span>
            </button>
          ))}
        </div>
      </fieldset>

      {isReel && (
        <div className="grid gap-4 sm:grid-cols-2">
          <fieldset>
            <legend className="text-sm font-medium">Length</legend>
            <div className="mt-2 flex flex-wrap gap-2">
              {REEL_SECONDS.map(s => (
                <button key={s} type="button" aria-pressed={c.reel.seconds === s} className={chip(c.reel.seconds === s)}
                  onClick={() => setC({ ...c, reel: { ...c.reel, seconds: s } })}>{s}s</button>
              ))}
            </div>
          </fieldset>
          <fieldset>
            <legend className="text-sm font-medium">Shape</legend>
            <div className="mt-2 flex flex-wrap gap-2">
              {REEL_SHAPES.map(s => (
                <button key={s.id} type="button" aria-pressed={c.reel.shape === s.id} className={chip(c.reel.shape === s.id)}
                  onClick={() => setC({ ...c, reel: { ...c.reel, shape: s.id } })}>{s.name} <span className="text-muted-foreground">{s.id}</span></button>
              ))}
            </div>
          </fieldset>
        </div>
      )}

      <div>
        <label htmlFor={`note-${piece.id}`} className="text-sm font-medium">
          Your wishes {several ? `for all your ${placeName}` : `for the ${placeName}`} <span className="font-normal text-muted-foreground">(optional)</span>
        </label>
        <textarea id={`note-${piece.id}`} value={where.note} maxLength={LIMITS.note} rows={2}
          onChange={e => setWhere({ note: e.target.value })}
          placeholder="For example: Christmas feel, warm light, a sprig of pine."
          className={cn(textareaClass, 'mt-1.5 min-h-16 bg-card')} />
      </div>

      <label className="flex cursor-pointer items-center gap-2 text-sm">
        <input type="checkbox" checked={where.logo} onChange={e => setWhere({ logo: e.target.checked })} className="size-4 accent-primary pointer-coarse:size-5" />
        Add my logo and business name{several ? ` (all ${placeName})` : ''}
      </label>

      {!isReel && piece.place === 'instagram' && (
        <label className="flex cursor-pointer items-center gap-2 text-sm">
          <input type="checkbox" checked={c.pictures.facebook.sameAsInstagram && c.pictures.facebook.on}
            onChange={e => setC(setAlsoFacebook(c, e.target.checked))} className="size-4 accent-primary pointer-coarse:size-5" />
          Use the Instagram pictures on Facebook too (nothing extra is made)
        </label>
      )}

      {needsOffer(c) && !isReel && current.template && place(piece.place).templates.find(t => t.id === current.template)?.needsOffer && (
        <div className="space-y-2 rounded-xl bg-muted/60 p-3">
          <label htmlFor={`offer-${piece.id}`} className="text-sm font-medium">Your offer, exactly as it should appear</label>
          <input id={`offer-${piece.id}`} value={c.offer.text} maxLength={LIMITS.offer}
            onChange={e => setC({ ...c, offer: { ...c.offer, text: e.target.value } })}
            placeholder="For example: 20% off until Sunday" className={cn(fieldClass, 'h-10 pointer-coarse:h-11')} />
          <label className="flex cursor-pointer items-start gap-2 text-sm">
            <input type="checkbox" checked={c.offer.confirmed} onChange={e => setC({ ...c, offer: { ...c.offer, confirmed: e.target.checked } })}
              className="mt-0.5 size-4 accent-primary pointer-coarse:size-5" />
            This is a real offer, and any “was” price is one it really sold at.
          </label>
        </div>
      )}

      {error && <Notice>{error}</Notice>}
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" onClick={() => void submit()} disabled={saving}>
          {saving && <LoaderCircle className="animate-spin" aria-hidden="true" />}{saving ? 'Saving…' : 'Save'}
        </Button>
        <Button type="button" variant="ghost" size="sm" onClick={onClose} disabled={saving}>Cancel</Button>
      </div>
    </div>
  )
}
