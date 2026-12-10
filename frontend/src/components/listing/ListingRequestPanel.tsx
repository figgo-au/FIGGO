import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, Clock, FileText, LoaderCircle, Plus, Sparkles } from 'lucide-react'
import { Loading, Notice, Panel } from '@/components/app/page'
import { Button } from '@/components/ui/button'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { brand } from '@/config/brand'
import { api } from '@/lib/api'
import { creditWords, shortBy } from '@/lib/credits'
import {
  REEL_NAME, choicesFromRequest, clearDraft, requestPayload, type ListingChoices, type ListingRequest,
} from '@/lib/listingChoices'
import { piecesOf } from '@/lib/planPieces'
import {
  ASK_EVERY_MS, draftCredits, getProgress, rewritePrompt, startMaking, writePrompts, type Draft, type Progress,
} from '@/lib/making'
import { CreditsMeter } from './CreditsMeter'
import { DraftPrompts } from './DraftPrompts'
import { MadeFiles } from './MadeFiles'
import { PlanEditor } from './PlanEditor'

// On a product's page: what was made for it (and what is still being made), the choices
// waiting to be made, and the month's credits.
//
// Making is one piece at a time if the owner likes: "Write the prompts" (free) shows the
// prompt for every picture and the reel; each can be written again with a change, and ticked
// or not; "Make" makes only the ticked ones, using credits. A finished picture or reel can be
// made again with a change ("Make it again"): a new prompt to check first, the first kept.

type Load =
  | { kind: 'loading' } | { kind: 'failed'; message: string }
  | { kind: 'ready'; requests: ListingRequest[]; progress: Progress }

type Busy = { what: 'writing'; id: string } | { what: 'rewriting'; id: string } | { what: 'starting'; requestId: string } | null

const TITLE = 'Pictures and reel'

const message = (error: unknown) => error instanceof Error ? error.message : 'Something went wrong.'

export function ListingRequestPanel({ productId }: { productId: string }) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [busy, setBusy] = useState<Busy>(null)
  const [saving, setSaving] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  // Drafts the owner unticked: everything new starts ticked.
  const [unticked, setUnticked] = useState<Set<string>>(new Set())

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      api<{ requests: ListingRequest[] }>(`/api/products/${productId}/listing-requests`, { signal: controller.signal }),
      getProgress(productId, controller.signal, true),
    ])
      .then(([{ requests }, progress]) => setLoad({ kind: 'ready', requests, progress }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: 'failed', message: message(error) })
      })
    return () => controller.abort()
  }, [productId, attempt])

  // While anything is being made, ask again a few seconds after each answer: each ask is
  // what moves the making along. One ask at a time.
  const making = load.kind === 'ready' && load.progress.request?.status === 'making'
  useEffect(() => {
    if (!making) return
    const controller = new AbortController()
    let timer: number | undefined
    const ask = () => {
      timer = window.setTimeout(() => {
        getProgress(productId, controller.signal)
          .then(progress => {
            setLoad(l => l.kind === 'ready' ? { ...l, progress } : l)
            if (progress.request?.status === 'making') ask()
            // Finished: the requests list changed too (the waiting one may now be made).
            else setAttempt(a => a + 1)
          })
          .catch(() => { if (!controller.signal.aborted) ask() })   // a blip: keep asking
      }, ASK_EVERY_MS)
    }
    ask()
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [making, productId])

  const choose = `/listings/${productId}/create`

  if (load.kind === 'loading') return <Panel title={TITLE} id="pictures-and-reel"><Loading label="Loading your pictures and reel…" /></Panel>
  if (load.kind === 'failed') {
    return (
      <Panel title={TITLE} id="pictures-and-reel">
        <Notice onRetry={() => { setLoad({ kind: 'loading' }); setAttempt(a => a + 1) }}>{load.message}</Notice>
      </Panel>
    )
  }

  const { progress } = load
  const waiting = load.requests.find(r => r.status === 'waiting')
  const waitingId = waiting?.id ?? null
  const latest = progress.request

  // Every action answers with the progress; a newly made request changes the list too.
  const run = (next: Busy, action: () => Promise<Progress>) => {
    setBusy(next)
    setActionError(null)
    action()
      .then(progress => setLoad(l => {
        if (l.kind !== 'ready') return l
        // Started making: the plan it came from is being made now, not waiting.
        const started = next?.what === 'starting' ? next.requestId : null
        return { ...l, progress, requests: l.requests.map(r => r.id === started ? { ...r, status: 'making' } : r) }
      }))
      .catch((error: unknown) => setActionError(message(error)))
      .finally(() => setBusy(null))
  }
  // id: a piece's, or "all" for every piece without an up-to-date prompt.
  const write = (id = 'all') => run({ what: 'writing', id }, () => writePrompts(productId, id === 'all' ? {} : { piece_id: id }))
  // Saving the plan (an edit, a removal, an addition): then the prompts are checked again,
  // since only the edited pieces' go out of date.
  // Cancelling the waiting plan (its last picture removed): what was made before stays.
  const cancel = () => {
    setSaving(true)
    setActionError(null)
    api(`/api/products/${productId}/listing-requests/waiting`, { method: 'DELETE' })
      .then(() => { clearDraft(productId); setAttempt(a => a + 1) })
      .catch((error: unknown) => setActionError(message(error)))
      .finally(() => setSaving(false))
  }
  const save = async (next: ListingChoices) => {
    setSaving(true)
    setActionError(null)
    try {
      const saved = await api<ListingRequest>(`/api/products/${productId}/listing-requests/waiting`,
        { method: 'PUT', json: requestPayload(next) })
      clearDraft(productId)
      const progress = await getProgress(productId)
      setLoad(l => l.kind === 'ready'
        ? { ...l, progress, requests: [saved, ...l.requests.filter(r => r.id !== saved.id)] } : l)
    } catch (error) {
      setActionError(message(error))
      throw error
    } finally {
      setSaving(false)
    }
  }
  const rewrite = (id: string, change: string) => run({ what: 'rewriting', id }, () => rewritePrompt(productId, id, change))
  const make = (requestId: string, ids: string[]) => run({ what: 'starting', requestId }, () => startMaking(productId, ids))
  const toggle = (id: string) => setUnticked(s => {
    const next = new Set(s)
    if (next.has(id)) next.delete(id); else next.add(id)
    return next
  })
  const rewritingId = busy?.what === 'rewriting' ? busy.id : null

  // The prompts of one request, to tick and make.
  const draftsFor = (requestId: string, heading: string, intro: string) => {
    const drafts = progress.drafts.filter(d => d.request_id === requestId)
    if (!drafts.length) return null
    const fresh = drafts.filter(d => !d.stale)
    const ticked = fresh.filter(d => !unticked.has(d.id))
    return (
      <DraftsToMake heading={heading} intro={intro} drafts={drafts} ticked={ticked}
        chosen={new Set(ticked.map(d => d.id))} onToggle={toggle} onRewrite={rewrite} rewritingId={rewritingId}
        disabled={busy !== null || making} starting={busy?.what === 'starting' && busy.requestId === requestId}
        short={shortBy(draftCredits(ticked), progress.credits)}
        onMake={() => make(requestId, ticked.map(d => d.id))} />
    )
  }

  // Prompts for plans already made (a picture made again, or one not chosen at first),
  // one group per plan: each group is made on its own.
  const madeAgain = (heading: string, intro: string) => {
    const plans = [...new Set(progress.drafts.map(d => d.request_id))].filter(id => id !== waitingId)
    return plans.map(id => <div key={id}>{draftsFor(id, heading, intro)}</div>)
  }

  const made = progress.outputs.length > 0 && (
    <MadeFiles outputs={progress.outputs} productId={productId} onRedo={rewrite} busyId={rewritingId}
      disabled={busy !== null} />
  )
  const credits = <CreditsMeter credits={progress.credits} />
  const status = making
    ? <Pill tone="attention"><LoaderCircle className="animate-spin" aria-hidden="true" />Making</Pill>
    : waiting ? <Pill tone="attention"><Clock aria-hidden="true" />Waiting to start</Pill>
      : latest ? <Pill tone="good"><Check aria-hidden="true" />Ready</Pill> : undefined

  if (!waiting) {
    return (
      <Panel title={TITLE} id="pictures-and-reel" actions={status}
        description={latest ? undefined : `Choose where you’ll post and the templates you like. ${brand.name} makes the pictures and a ${REEL_NAME.toLowerCase()} from your photo.`}>
        <div className="space-y-5">
          {made}
          {madeAgain('Ready to make', 'New prompts, and any you haven’t made yet. Tick the ones to make.')}
          {actionError && <Notice>{actionError}</Notice>}
          {credits}
          {!making && (latest
            ? (
              <Button type="button" variant="outline" disabled={saving}
                onClick={() => void save(choicesFromRequest(latest.choices)).catch(() => { /* shown above */ })}>
                <Plus aria-hidden="true" />Plan more pictures and reels
              </Button>
            ) : (
              <Link to={choose} className={buttonVariants()}>
                <Sparkles aria-hidden="true" />Choose pictures and reel
              </Link>
            ))}
        </div>
      </Panel>
    )
  }

  const choices = choicesFromRequest(waiting.choices)
  const waitingDrafts = progress.drafts.filter(d => d.request_id === waiting.id)
  const fresh = waitingDrafts.filter(d => !d.stale)
  const ticked = fresh.filter(d => !unticked.has(d.id))
  const unwritten = piecesOf(choices).filter(p => !fresh.some(d => d.piece_id === p.id)).length
  const editorBusy = busy?.what === 'writing' || busy?.what === 'rewriting' ? busy.id : null
  const short = shortBy(draftCredits(ticked), progress.credits)
  return (
    <Panel title={TITLE} id="pictures-and-reel" actions={status}
      description="Your plan. Edit, remove or add pictures here; each one’s prompt is written for you to check before anything is made.">
      <div className="space-y-5">
        {made && (
          <div className="space-y-2">
            <p className="text-sm font-medium">Made before</p>
            {made}
          </div>
        )}
        {madeAgain('Made again: ready to make', 'New prompts for pictures made before.')}

        <PlanEditor choices={choices} drafts={waitingDrafts} ticked={new Set(ticked.map(d => d.id))}
          busy={editorBusy} saving={saving}
          actions={{ save, writeOne: id => write(id), rewrite, toggle, cancel }} />

        {actionError && <Notice>{actionError}</Notice>}
        {credits}

        <div className="space-y-3 rounded-2xl bg-leaf-soft/50 p-4">
          {unwritten > 0 && (
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-4">
              <Button type="button" onClick={() => write()} disabled={busy !== null || saving}>
                {busy?.what === 'writing' && busy.id === 'all'
                  ? <><LoaderCircle className="animate-spin" aria-hidden="true" />Writing the prompts…</>
                  : <><FileText aria-hidden="true" />{fresh.length ? `Write the ${unwritten} missing prompt${unwritten === 1 ? '' : 's'}` : 'Write the prompts'}</>}
              </Button>
              <p className="text-sm text-muted-foreground">Free. Nothing is made until you choose.</p>
            </div>
          )}
          {fresh.length > 0 && (
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-4">
              <Button type="button" variant={unwritten ? 'outline' : 'default'} onClick={() => make(waiting.id, ticked.map(d => d.id))}
                disabled={busy !== null || saving || making || !ticked.length || !!short}>
                {busy?.what === 'starting'
                  ? <><LoaderCircle className="animate-spin" aria-hidden="true" />Starting…</>
                  : <><Sparkles aria-hidden="true" />{makeLabel(ticked.length, fresh.length)}</>}
              </Button>
              <p className="text-sm text-muted-foreground">
                {short ?? (ticked.length ? `Uses ${creditWords(draftCredits(ticked))}. Pictures take under a minute; a reel a minute or two.` : 'Tick “Make this one” on the ones to make.')}
              </p>
            </div>
          )}
        </div>
      </div>
    </Panel>
  )
}

const makeLabel = (ticked: number, all: number) =>
  ticked === 0 ? 'Make' : ticked === 1 ? 'Make it' : ticked === all ? 'Make them all' : `Make these ${ticked}`

function DraftsToMake({ heading, intro, drafts, ticked, chosen, onToggle, onRewrite, rewritingId, disabled, starting, short, onMake }: {
  heading: string; intro: string; drafts: Draft[]; ticked: Draft[]; chosen: Set<string>
  onToggle: (id: string) => void; onRewrite: (id: string, change: string) => void
  rewritingId: string | null; disabled: boolean; starting: boolean; short: string | null; onMake: () => void
}) {
  const need = draftCredits(ticked)
  return (
    <section className="space-y-3" aria-label={heading}>
      <div>
        <p className="font-medium">{heading}</p>
        <p className="text-sm text-muted-foreground">{intro}</p>
      </div>
      <DraftPrompts drafts={drafts} chosen={chosen} onToggle={onToggle} onRewrite={onRewrite}
        busyId={rewritingId} disabled={disabled} />
      {short && <Notice tone="attention" title="Not enough credits">{short} Untick some, or choose a shorter reel.</Notice>}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-4">
        <Button type="button" onClick={onMake} disabled={disabled || !ticked.length || !!short}>
          {starting
            ? <><LoaderCircle className="animate-spin" aria-hidden="true" />Starting…</>
            : <><Sparkles aria-hidden="true" />{makeLabel(ticked.length, drafts.length)}</>}
        </Button>
        <p className="text-sm text-muted-foreground">
          {ticked.length ? `Uses ${creditWords(need)}. Pictures take under a minute; a reel a minute or two.` : 'Tick at least one to make.'}
        </p>
      </div>
    </section>
  )
}
