import { useState } from 'react'
import { ExternalLink, GalleryHorizontalEnd, Image as ImageIcon, Play } from 'lucide-react'
import { PLATFORM_LABEL, postView, type Platform, type Post } from '@/lib/insights'
import { cn } from '@/lib/utils'

// A post's picture, so the owner can see which post the numbers are about (Kalam, 9 Nov).
// The picture comes from the platform: links from Instagram and Facebook expire after 2-3
// days, so when one won't load a plain tile with the kind of post takes its place. The
// browser isn't told which FIGGO page asked for it (no-referrer).
export function PostPicture({ post, platform, className }: { post: Post; platform: Platform; className?: string }) {
  const view = postView(platform, post)
  // Keyed by address: a new picture gets a fresh chance to load.
  return <Picture key={view.picture ?? 'none'} src={view.picture} alt={view.alt} mediaType={post.media_type} className={className} />
}

function Picture({ src, alt, mediaType, className }: { src: string | null; alt: string; mediaType: string | null; className?: string }) {
  const [broken, setBroken] = useState(false)
  const video = mediaType === 'video' || mediaType === 'reel'
  return (
    <div className={cn('relative shrink-0 overflow-hidden rounded-md bg-muted', className)}>
      {src && !broken ? (
        <img src={src} alt={alt} loading="lazy" decoding="async" referrerPolicy="no-referrer"
          onError={() => setBroken(true)} className="size-full object-cover" />
      ) : (
        <div role="img" aria-label={alt} className="grid size-full place-items-center text-muted-foreground">
          <ImageIcon className="size-6" aria-hidden="true" />
        </div>
      )}
      {mediaType === 'carousel' && (
        <span className="absolute top-1 right-1 grid size-5 place-items-center rounded-md bg-black/55 text-white">
          <GalleryHorizontalEnd className="size-3" aria-hidden="true" />
        </span>
      )}
      {video && (
        <span className="absolute top-1 right-1 grid size-5 place-items-center rounded-md bg-black/55 text-white">
          <Play className="size-3" aria-hidden="true" />
        </span>
      )}
    </div>
  )
}

// A small preview of one post: its picture, when and what it was, and the start of its
// caption, with a link to it on the platform. Used under a "What's working" finding.
export function PostPreview({ post, platform }: { post: Post; platform: Platform }) {
  const view = postView(platform, post)
  return (
    <div className="mt-2 flex items-start gap-3 rounded-md border bg-card p-2.5">
      <PostPicture post={post} platform={platform} className="size-14" />
      <div className="min-w-0 text-sm">
        <p className="font-medium">{view.when} · {view.kind}</p>
        <p className={cn('mt-0.5 line-clamp-2 text-muted-foreground', !post.caption && 'italic')}>{view.caption}</p>
        {view.url && (
          <a href={view.url} target="_blank" rel="noopener noreferrer"
            className="mt-1 inline-flex items-center gap-1 rounded-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
            View on {PLATFORM_LABEL[platform]} <ExternalLink className="size-3" aria-hidden="true" />
            <span className="sr-only">(opens in a new tab)</span>
          </a>
        )}
      </div>
    </div>
  )
}
