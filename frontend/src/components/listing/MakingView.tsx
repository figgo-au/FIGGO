import { useState } from 'react'
import { Check, Clapperboard, Clock, FileText, Image as ImageIcon, LoaderCircle, Sparkles } from 'lucide-react'
import { Loading, Notice, Panel } from '@/components/app/page'
import { Button } from '@/components/ui/button'
import { Pill } from '@/components/ui/pill'
import { creditWords, shortBy } from '@/lib/credits'
import { choicesFromRequest, type ListingChoices, type PlatformId } from '@/lib/listingChoices'
import { draftCredits, type Draft } from '@/lib/making'
import { chooseLook, emptyChoices, piecesOf } from '@/lib/planPieces'
import { cn } from '@/lib/utils'
import { CreditsMeter } from './CreditsMeter'
import { DraftPrompts } from './DraftPrompts'
import { MadeFiles } from './MadeFiles'
import { PlanEditor } from './PlanEditor'
import { TemplateGallery } from './TemplateGallery'
import { useMaking } from './useMaking'

// A listing's Pictures view or Reels view: what was made (and is being made), the plan for
// this kind and its prompts to check and make, and the gallery of looks to choose from.

type Kind = 'picture' | 'reel'

const WORDS = {
  picture: { made: 'Your pictures', none: 'No pictures yet', plan: 'Pictures to make', output: 'image' },
  reel: { made: 'Your reels', none: 'No reels yet', plan: 'Reel to make', output: 'video' },
} as const

const POST_PLACES = [{ id: 'instagram', label: 'Instagram' }, { id: 'facebook', label: 'Facebook' }]

export function MakingView({ productId, kind }: { productId: string; kind: Kind }) {
  const m = useMaking(productId)
  const [gallery, setGallery] = useState<'post' | 'profile'>('post')
  const words = WORDS[kind]

  if (m.load.kind === 'loading') return <Loading label={`Loading your ${kind === 'reel' ? 'reels' : 'pictures'}…`} cards={3} />
  if (m.load.kind === 'failed') return <Notice onRetry={m.retry}>{m.load.message}</Notice>

  const { progress, requests } = m.load
  const { busy, saving, making, actions } = m
  const waiting = requests.find(r => r.status === 'waiting')
  const latest = progress.request
  const choices: ListingChoices = waiting ? choicesFromRequest(waiting.choices) : emptyChoices()
  const mine = (d: Draft) => (d.kind === 'video') === (kind === 'reel')
  const made = progress.outputs.filter(o => o.kind === words.output)
  const rewritingId = busy?.what === 'rewriting' ? busy.id : null

  // The plan for this kind.
  const pieces = piecesOf(choices).filter(p => p.kind === kind)
  const waitingDrafts = waiting ? progress.drafts.filter(d => d.request_id === waiting.id && mine(d)) : []
  const fresh = waitingDrafts.filter(d => !d.stale)
  const ticked = fresh.filter(d => !m.unticked.has(d.id))
  const unwritten = pieces.filter(p => !fresh.some(d => d.piece_id === p.id)).length
  const short = shortBy(draftCredits(ticked), progress.credits)
  const editorBusy = busy?.what === 'writing' || busy?.what === 'rewriting' ? busy.id : null

  // Prompts for plans already made (made again, or not chosen at first), one group per plan.
  const otherPlans = [...new Set(progress.drafts.filter(mine).map(d => d.request_id))].filter(id => id !== waiting?.id)

  // Choosing a look from the gallery adds it to the waiting plan (or starts one).
  const inPlan = new Set(pieces.map(p => p.template).filter((t): t is string => !!t))
  const use = (templateId: string, where: string) => {
    const result = chooseLook(choices, templateId, where as PlatformId | 'reel')
    if ('full' in result) { actions.showError(result.full); return }
    void actions.save(result.choices).catch(() => { /* shown below */ })
  }

  const status = making
    ? <Pill tone="attention"><LoaderCircle className="animate-spin" aria-hidden="true" />Making</Pill>
    : waiting && pieces.length ? <Pill tone="attention"><Clock aria-hidden="true" />Waiting to start</Pill>
      : latest ? <Pill tone="good"><Check aria-hidden="true" />Ready</Pill> : undefined

  return (
    <div className="space-y-6">
      <Panel title={words.made} actions={status}>
        {made.length > 0 ? (
          <MadeFiles outputs={made} productId={productId} onRedo={actions.rewrite} busyId={rewritingId} disabled={busy !== null} />
        ) : (
          <div className="flex items-center gap-3 rounded-lg bg-muted px-4 py-5 text-sm text-muted-foreground">
            {kind === 'reel' ? <Clapperboard className="size-5 shrink-0" aria-hidden="true" /> : <ImageIcon className="size-5 shrink-0" aria-hidden="true" />}
            <span>{words.none}. Choose a look below, check its prompt, then make it from your own photos.</span>
          </div>
        )}
        {otherPlans.map(id => (
          <DraftsToMake key={id} heading="Ready to make" intro="New prompts, and any you haven’t made yet. Tick the ones to make."
            drafts={progress.drafts.filter(d => d.request_id === id && mine(d))} unticked={m.unticked}
            onToggle={actions.toggle} onRewrite={actions.rewrite} rewritingId={rewritingId}
            disabled={busy !== null || making} starting={busy?.what === 'starting' && busy.requestId === id}
            credits={progress.credits} onMake={ids => actions.make(id, ids)} />
        ))}
      </Panel>

      {pieces.length > 0 && waiting && (
        <Panel title={words.plan} description="Check each prompt before anything is made. Edit, remove or write one again with a change.">
          <div className="space-y-5">
            <PlanEditor choices={choices} drafts={waitingDrafts} ticked={new Set(ticked.map(d => d.id))} only={kind}
              busy={editorBusy} saving={saving}
              actions={{ save: actions.save, writeOne: id => actions.write(id), rewrite: actions.rewrite, toggle: actions.toggle, cancel: actions.cancel }} />
            {m.actionError && <Notice>{m.actionError}</Notice>}
            <CreditsMeter credits={progress.credits} />
            <div className="space-y-3 rounded-lg bg-leaf-soft/50 p-4">
              {unwritten > 0 && (
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-4">
                  <Button type="button" onClick={() => actions.write()} disabled={busy !== null || saving}>
                    {busy?.what === 'writing' && busy.id === 'all'
                      ? <><LoaderCircle className="animate-spin" aria-hidden="true" />Writing the prompts…</>
                      : <><FileText aria-hidden="true" />{fresh.length ? `Write the ${unwritten} missing prompt${unwritten === 1 ? '' : 's'}` : 'Write the prompts'}</>}
                  </Button>
                  <p className="text-sm text-muted-foreground">Free. Nothing is made until you choose.</p>
                </div>
              )}
              {fresh.length > 0 && (
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-4">
                  <Button type="button" variant={unwritten ? 'outline' : 'default'} onClick={() => actions.make(waiting.id, ticked.map(d => d.id))}
                    disabled={busy !== null || saving || making || !ticked.length || !!short}>
                    {busy?.what === 'starting'
                      ? <><LoaderCircle className="animate-spin" aria-hidden="true" />Starting…</>
                      : <><Sparkles aria-hidden="true" />{makeLabel(ticked.length, fresh.length)}</>}
                  </Button>
                  <p className="text-sm text-muted-foreground">
                    {short ?? (ticked.length ? `Uses ${creditWords(draftCredits(ticked))}. ${kind === 'reel' ? 'A reel takes a minute or two.' : 'Pictures take under a minute.'}` : 'Tick “Make this one” on the ones to make.')}
                  </p>
                </div>
              )}
            </div>
          </div>
        </Panel>
      )}

      <Panel title={kind === 'reel' ? 'Find a look for your reel' : 'Find a look'}
        description={kind === 'reel'
          ? 'Browse reel styles. Choose one and FIGGO plans a reel in that look, made from your photos.'
          : 'Browse looks. Add one to a place and FIGGO plans a picture in that look, made from your photos.'}
        actions={kind === 'picture' && (
          <div className="flex rounded-md border p-0.5" role="group" aria-label="Looks for">
            {(['post', 'profile'] as const).map(g => (
              <button key={g} type="button" aria-pressed={gallery === g} onClick={() => setGallery(g)}
                className={cn('min-h-9 rounded-md px-3 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-ring pointer-coarse:min-h-11',
                  gallery === g ? 'bg-leaf-soft font-medium text-foreground' : 'text-muted-foreground hover:text-foreground')}>
                {g === 'post' ? 'Posts' : 'Profile image'}
              </button>
            ))}
          </div>
        )}>
        {!(pieces.length > 0 && waiting) && m.actionError && <Notice className="mb-4">{m.actionError}</Notice>}
        <TemplateGallery
          use={kind === 'reel' ? 'reel' : gallery}
          where={kind === 'reel' ? [{ id: 'reel', label: choices.reel.on ? 'Use for the reel' : 'Plan a reel' }]
            : gallery === 'profile' ? [{ id: 'profile', label: 'Profile image' }] : POST_PLACES}
          inPlan={inPlan} onUse={use} disabled={saving || busy !== null || making} />
      </Panel>
    </div>
  )
}

const makeLabel = (ticked: number, all: number) =>
  ticked === 0 ? 'Make' : ticked === 1 ? 'Make it' : ticked === all ? 'Make them all' : `Make these ${ticked}`

function DraftsToMake({ heading, intro, drafts, unticked, onToggle, onRewrite, rewritingId, disabled, starting, credits, onMake }: {
  heading: string; intro: string; drafts: Draft[]; unticked: Set<string>
  onToggle: (id: string) => void; onRewrite: (id: string, change: string) => void
  rewritingId: string | null; disabled: boolean; starting: boolean
  credits: Parameters<typeof shortBy>[1]; onMake: (ids: string[]) => void
}) {
  if (!drafts.length) return null
  const ticked = drafts.filter(d => !d.stale && !unticked.has(d.id))
  const need = draftCredits(ticked)
  const short = shortBy(need, credits)
  return (
    <section className="mt-5 space-y-3 border-t pt-5" aria-label={heading}>
      <div>
        <p className="font-medium">{heading}</p>
        <p className="text-sm text-muted-foreground">{intro}</p>
      </div>
      <DraftPrompts drafts={drafts} chosen={new Set(ticked.map(d => d.id))} onToggle={onToggle} onRewrite={onRewrite}
        busyId={rewritingId} disabled={disabled} />
      {short && <Notice tone="attention" title="Not enough credits">{short} Untick some, or choose a shorter reel.</Notice>}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-4">
        <Button type="button" onClick={() => onMake(ticked.map(d => d.id))} disabled={disabled || !ticked.length || !!short}>
          {starting
            ? <><LoaderCircle className="animate-spin" aria-hidden="true" />Starting…</>
            : <><Sparkles aria-hidden="true" />{makeLabel(ticked.length, drafts.length)}</>}
        </Button>
        <p className="text-sm text-muted-foreground">
          {ticked.length ? `Uses ${creditWords(need)}.` : 'Tick at least one to make.'}
        </p>
      </div>
    </section>
  )
}
