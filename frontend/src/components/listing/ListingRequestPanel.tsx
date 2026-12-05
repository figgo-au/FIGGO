import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, Clock, FileText, LoaderCircle, Pencil, Sparkles } from 'lucide-react'
import { Loading, Notice, Panel } from '@/components/app/page'
import { Button } from '@/components/ui/button'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { brand } from '@/config/brand'
import { api } from '@/lib/api'
import { MAKING_IS_ON, REEL_NAME, choicesFromRequest, type ListingRequest } from '@/lib/listingChoices'
import { ASK_EVERY_MS, getProgress, startMaking, usd, writePrompts, type Progress } from '@/lib/making'
import { PicturesSummary, ReelSummary } from './ChoicesSummary'
import { DraftPrompts } from './DraftPrompts'
import { MadeFiles } from './MadeFiles'

// On a product's page: what was made for it (and what is still being made), the choices
// waiting to be made, or the way to choose them. Making is two steps: "Write the prompts"
// (free) shows the prompt for every picture and the reel; "Make them" makes exactly those,
// and only then is anything charged.

type Load =
  | { kind: 'loading' } | { kind: 'failed'; message: string }
  | { kind: 'ready'; requests: ListingRequest[]; progress: Progress }

const TITLE = 'Pictures and reel'

const message = (error: unknown) => error instanceof Error ? error.message : 'Something went wrong.'

export function ListingRequestPanel({ productId }: { productId: string }) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [busy, setBusy] = useState<'writing' | 'starting' | null>(null)
  const [startError, setStartError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      api<{ requests: ListingRequest[] }>(`/api/products/${productId}/listing-requests`, { signal: controller.signal }),
      getProgress(productId, controller.signal),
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
            // Finished: the requests list changed too (the waiting one is now made).
            else setAttempt(a => a + 1)
          })
          .catch(() => { if (!controller.signal.aborted) ask() })   // a blip: keep asking
      }, ASK_EVERY_MS)
    }
    ask()
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [making, productId])

  const choose = `/products/${productId}/create`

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

  const write = () => {
    setBusy('writing')
    setStartError(null)
    writePrompts(productId)
      .then(progress => setLoad(l => l.kind === 'ready' ? { ...l, progress } : l))
      .catch((error: unknown) => setStartError(message(error)))
      .finally(() => setBusy(null))
  }

  const make = () => {
    if (!progress.prompts) return
    setBusy('starting')
    setStartError(null)
    startMaking(productId, progress.prompts)
      .then(progress => setLoad(l => l.kind === 'ready'
        ? { ...l, progress, requests: l.requests.map(r => r.id === progress.request?.id ? { ...r, status: 'making' } : r) }
        : l))
      .catch((error: unknown) => setStartError(message(error)))
      .finally(() => setBusy(null))
  }

  const made = progress.request && (
    <div className="space-y-3">
      <MadeFiles outputs={progress.outputs} productId={productId} />
      {progress.request.status === 'made' && progress.spent_usd > 0 && (
        <p className="text-sm text-muted-foreground">These cost {usd(progress.spent_usd)} to make.</p>
      )}
    </div>
  )

  if (!waiting) {
    return (
      <Panel title={TITLE} id="pictures-and-reel"
        description={progress.request ? undefined : `Choose where you’ll post and the templates you like. ${brand.name} makes the pictures and a ${REEL_NAME.toLowerCase()} from your photo.`}
        actions={progress.request && (progress.request.status === 'making'
          ? <Pill tone="attention"><LoaderCircle className="animate-spin" aria-hidden="true" />Making them</Pill>
          : <Pill tone="good"><Check aria-hidden="true" />Ready</Pill>)}>
        <div className="space-y-5">
          {made}
          {progress.request?.status !== 'making' && (
            <Link to={choose} className={buttonVariants({ variant: progress.request ? 'outline' : 'default' })}>
              <Sparkles aria-hidden="true" />{progress.request ? 'Make new pictures and reel' : 'Choose pictures and reel'}
            </Link>
          )}
        </div>
      </Panel>
    )
  }

  const choices = choicesFromRequest(waiting.choices)
  const saved = new Date(waiting.updated_at).toLocaleDateString('en-AU', { day: 'numeric', month: 'long' })
  const prompts = progress.prompts?.request_id === waiting.id ? progress.prompts : null
  const ready = prompts && !prompts.stale
  return (
    <Panel title={TITLE} id="pictures-and-reel"
      description={`Your choices, saved ${saved}.`}
      actions={<Pill tone="attention"><Clock aria-hidden="true" />{ready ? 'Check the prompts' : 'Waiting to start'}</Pill>}>
      <div className="space-y-5">
        {made && (
          <div className="space-y-2">
            <p className="text-sm font-medium">Made before</p>
            {made}
          </div>
        )}
        <PicturesSummary choices={choices} />
        <ReelSummary choices={choices} />
        {!MAKING_IS_ON && (
          <p className="text-sm leading-relaxed text-muted-foreground">
            {brand.name} can’t make pictures and reels yet: that’s coming next. Your choices are kept, so you won’t need to choose again.
          </p>
        )}

        {MAKING_IS_ON && !prompts && (
          <p className="text-sm leading-relaxed text-muted-foreground">
            First, {brand.name} writes the prompt for each picture and the {REEL_NAME.toLowerCase()}, so you can check them.
            Writing them is free; nothing is made until you say so.
          </p>
        )}
        {MAKING_IS_ON && prompts?.stale && (
          <Notice tone="attention" title="Your choices changed">
            These prompts were written for your earlier choices. Write them again to check the new ones.
          </Notice>
        )}
        {MAKING_IS_ON && ready && (
          <div className="space-y-3">
            <p className="font-medium">The prompts</p>
            <DraftPrompts prompts={prompts} />
            <p className="text-sm leading-relaxed text-muted-foreground">
              Making them costs about {usd(prompts.estimated_cost_usd)}. Pictures take under a minute; the {REEL_NAME.toLowerCase()} a few minutes.
              Nothing is posted: you choose what to use.
            </p>
          </div>
        )}

        {startError && <Notice>{startError}</Notice>}
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
          {MAKING_IS_ON && ready && (
            <Button type="button" onClick={make} disabled={busy !== null}>
              {busy === 'starting'
                ? <><LoaderCircle className="animate-spin" aria-hidden="true" />Starting…</>
                : <><Sparkles aria-hidden="true" />Make them</>}
            </Button>
          )}
          {MAKING_IS_ON && (
            <Button type="button" variant={ready ? 'outline' : 'default'} onClick={write} disabled={busy !== null}>
              {busy === 'writing'
                ? <><LoaderCircle className="animate-spin" aria-hidden="true" />Writing the prompts…</>
                : <><FileText aria-hidden="true" />{prompts ? 'Write them again' : 'Write the prompts'}</>}
            </Button>
          )}
          <Link to={`${choose}?step=pictures`} className={buttonVariants({ variant: 'outline' })}>
            <Pencil aria-hidden="true" />Change choices
          </Link>
        </div>
      </div>
    </Panel>
  )
}
