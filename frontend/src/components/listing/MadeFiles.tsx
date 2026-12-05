import { Link } from 'react-router-dom'
import { ExternalLink, LoaderCircle, Send, TriangleAlert } from 'lucide-react'
import { buttonVariants } from '@/components/ui/button-variants'
import { cn } from '@/lib/utils'
import { REEL_NAME } from '@/lib/listingChoices'
import { ASPECT_CLASS, pieceName, type Output } from '@/lib/making'

// The pictures and reel made for a product: each one as it's being made, made, or failed.

export function MadeFiles({ outputs, productId }: { outputs: Output[]; productId: string }) {
  return (
    <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
      {outputs.map(o => <MadeFile key={o.id} output={o} productId={productId} />)}
    </ul>
  )
}

function MadeFile({ output: o, productId }: { output: Output; productId: string }) {
  const name = pieceName(o.piece_id, REEL_NAME)
  const shape = ASPECT_CLASS[o.aspect_ratio ?? ''] ?? 'aspect-square'
  return (
    <li className="min-w-0 space-y-1.5">
      {o.status === 'working' && (
        <div role="status" className={cn('flex flex-col items-center justify-center gap-2 rounded-2xl bg-muted px-3 text-center text-sm text-muted-foreground', shape)}>
          <LoaderCircle className="size-5 animate-spin" aria-hidden="true" />
          {o.kind === 'video' ? 'Making it: about a minute' : 'Making it…'}
        </div>
      )}
      {o.status === 'done' && o.url && o.kind === 'image' && (
        <img src={o.url} alt={name} className={cn('w-full rounded-2xl bg-muted object-cover', shape)} />
      )}
      {o.status === 'done' && o.url && o.kind === 'video' && (
        <video src={o.url} controls playsInline preload="metadata" aria-label={name}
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
          <span className="break-words">Couldn’t make it: {o.error ?? 'something went wrong'}.</span>
        </div>
      )}
      <p className="flex items-center justify-between gap-2 text-sm">
        <span className="truncate font-medium">{name}</span>
        {o.status === 'done' && o.url && (
          <a href={o.url} target="_blank" rel="noreferrer" aria-label={`Open ${name}`}
            className="inline-flex shrink-0 items-center gap-1 text-primary underline-offset-4 hover:underline">
            Open<ExternalLink className="size-3.5" aria-hidden="true" />
          </a>
        )}
      </p>
      {o.status === 'done' && o.url && (
        <Link to={`/products/${productId}/posts/new?made=${o.id}`} aria-label={`Post ${name}`}
          className={buttonVariants({ variant: 'outline', size: 'sm', className: 'w-full' })}>
          <Send aria-hidden="true" />Post it
        </Link>
      )}
    </li>
  )
}
