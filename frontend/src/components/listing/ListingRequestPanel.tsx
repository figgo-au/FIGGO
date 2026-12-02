import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Clock, Pencil, Sparkles } from 'lucide-react'
import { Loading, Notice, Panel } from '@/components/app/page'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { brand } from '@/config/brand'
import { api } from '@/lib/api'
import { MAKING_IS_ON, REEL_NAME, choicesFromRequest, type ListingRequest } from '@/lib/listingChoices'
import { PicturesSummary, ReelSummary } from './ChoicesSummary'

// On a product's page: the pictures and reel the owner asked for (the waiting request), or
// the way to choose them.

type Load = { kind: 'loading' } | { kind: 'failed'; message: string } | { kind: 'ready'; requests: ListingRequest[] }

const TITLE = 'Pictures and reel'

export function ListingRequestPanel({ productId }: { productId: string }) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    api<{ requests: ListingRequest[] }>(`/api/products/${productId}/listing-requests`, { signal: controller.signal })
      .then(({ requests }) => setLoad({ kind: 'ready', requests }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: 'failed', message: error instanceof Error ? error.message : 'Something went wrong.' })
      })
    return () => controller.abort()
  }, [productId, attempt])

  const choose = `/products/${productId}/create`

  if (load.kind === 'loading') return <Panel title={TITLE} id="pictures-and-reel"><Loading label="Loading your choices…" /></Panel>
  if (load.kind === 'failed') {
    return (
      <Panel title={TITLE} id="pictures-and-reel">
        <Notice onRetry={() => { setLoad({ kind: 'loading' }); setAttempt(a => a + 1) }}>{load.message}</Notice>
      </Panel>
    )
  }

  const waiting = load.requests.find(r => r.status === 'waiting')
  if (!waiting) {
    return (
      <Panel title={TITLE} id="pictures-and-reel"
        description={`Choose where you’ll post and the templates you like. ${brand.name} makes the pictures and a ${REEL_NAME.toLowerCase()} from your photo.`}>
        <Link to={choose} className={buttonVariants()}><Sparkles aria-hidden="true" />Choose pictures and reel</Link>
      </Panel>
    )
  }

  const choices = choicesFromRequest(waiting.choices)
  const saved = new Date(waiting.updated_at).toLocaleDateString('en-AU', { day: 'numeric', month: 'long' })
  return (
    <Panel title={TITLE} id="pictures-and-reel"
      description={`Your choices, saved ${saved}.`}
      actions={<Pill tone="attention"><Clock aria-hidden="true" />Waiting to start</Pill>}>
      <div className="space-y-5">
        <PicturesSummary choices={choices} />
        <ReelSummary choices={choices} />
        {!MAKING_IS_ON && (
          <p className="text-sm leading-relaxed text-muted-foreground">
            {brand.name} can’t make pictures and reels yet: that’s coming next. Your choices are kept, so you won’t need to choose again.
          </p>
        )}
        <Link to={`${choose}?step=pictures`} className={buttonVariants({ variant: 'outline' })}>
          <Pencil aria-hidden="true" />Change choices
        </Link>
      </div>
    </Panel>
  )
}
