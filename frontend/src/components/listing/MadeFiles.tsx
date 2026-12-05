import { Link } from 'react-router-dom'
import { ExternalLink, Send, TriangleAlert } from 'lucide-react'
import { buttonVariants } from '@/components/ui/button-variants'
import { cn } from '@/lib/utils'
import { REEL_NAME } from '@/lib/listingChoices'
import { ASPECT_CLASS, pieceName, type Output } from '@/lib/making'
import { ChangeForm } from './ChangeForm'
import { MakingProgress } from './MakingProgress'

// The pictures and reel made for a product: each one as it's being made, made, or failed.
// A finished (or failed) one can be made again with a change: a new prompt is written for
// the owner to check first, and the first one is kept.

export function MadeFiles({ outputs, productId, onRedo, busyId, disabled }: {
  outputs: Output[]; productId: string
  onRedo?: (outputId: string, change: string) => void
  busyId?: string | null; disabled?: boolean
}) {
  return (
    <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
      {outputs.map(o => <MadeFile key={o.id} output={o} productId={productId} onRedo={onRedo}
        busy={busyId === o.id} disabled={!!disabled} />)}
    </ul>
  )
}

function MadeFile({ output: o, productId, onRedo, busy, disabled }: {
  output: Output; productId: string; onRedo?: (outputId: string, change: string) => void
  busy: boolean; disabled: boolean
}) {
  const name = pieceName(o.piece_id, REEL_NAME)
  const shape = ASPECT_CLASS[o.aspect_ratio ?? ''] ?? 'aspect-square'
  const ready = o.status === 'done' && !!o.url
  return (
    <li className="min-w-0 space-y-1.5">
      {o.status === 'working' && (
        <MakingProgress kind={o.kind} elapsed={o.elapsed_seconds} expected={o.expected_seconds}
          className={cn(shape, 'min-h-48')} />
      )}
      {ready && o.kind === 'image' && (
        <img src={o.url ?? undefined} alt={name} className={cn('w-full rounded-2xl bg-muted object-cover', shape)} />
      )}
      {ready && o.kind === 'video' && (
        <video src={o.url ?? undefined} controls playsInline preload="metadata" aria-label={name}
          className={cn('w-full rounded-2xl bg-muted object-cover', shape)} />
      )}
      {o.status === 'done' && !o.url && (
        <div className={cn('flex items-center justify-center rounded-2xl bg-muted px-3 text-center text-sm text-muted-foreground', shape)}>
          Test run: no file was made
        </div>
      )}
      {o.status === 'failed' && (
        <div role="alert" className={cn('flex flex-col items-center justify-center gap-2 rounded-2xl bg-error-soft px-3 text-center text-sm text-destructive', shape)}>
          <TriangleAlert className="size-5" aria-hidden="true" />
          <span className="break-words">Couldn’t make it: {o.error ?? 'something went wrong'}. Its credits were given back.</span>
        </div>
      )}
      <p className="flex items-center justify-between gap-2 text-sm">
        <span className="truncate font-medium">{name}{o.kind === 'video' && o.seconds ? ` · ${o.seconds}s` : ''}</span>
        {ready && (
          <a href={o.url ?? undefined} target="_blank" rel="noreferrer" aria-label={`Open ${name}`}
            className="inline-flex shrink-0 items-center gap-1 text-primary underline-offset-4 hover:underline">
            Open<ExternalLink className="size-3.5" aria-hidden="true" />
          </a>
        )}
      </p>
      {o.change && <p className="text-xs break-words text-muted-foreground">Made again: “{o.change}”</p>}
      <div className="flex flex-col gap-1.5">
        {ready && (
          <Link to={`/products/${productId}/posts/new?made=${o.id}`} aria-label={`Post ${name}`}
            className={buttonVariants({ variant: 'default', size: 'sm', className: 'w-full' })}>
            <Send aria-hidden="true" />Post it
          </Link>
        )}
        {onRedo && o.status !== 'working' && (
          <ChangeForm label="Make it again" busy={busy} disabled={disabled} onSubmit={change => onRedo(o.id, change)} />
        )}
      </div>
    </li>
  )
}
