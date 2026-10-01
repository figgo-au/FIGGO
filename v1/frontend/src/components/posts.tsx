import { useState } from 'react'
import { ImageOff } from 'lucide-react'
import { mediaUrl, STATUS } from '@/lib/posts'
import { PLATFORM_LABEL, type Post, type PostStatus } from '@/lib/types'
import { cn } from '@/lib/utils'

export function StatusBadge({ status, className }: { status: PostStatus; className?: string }) {
  const s = STATUS[status]
  return (
    <span className={cn('inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium', s.cls, className)}>
      <span aria-hidden className="size-1.5 rounded-full bg-current" />{s.label}
    </span>
  )
}

export function PlatformTags({ post }: { post: Post }) {
  return (
    <span className="flex flex-wrap gap-1">
      {post.platforms.map(p => (
        <span key={p} className="rounded border px-1.5 py-px text-[11px] text-muted-foreground">{PLATFORM_LABEL[p] ?? p}</span>
      ))}
    </span>
  )
}

/** The post's picture, or a calm placeholder while there isn't one yet. */
export function PostImage({ post, className }: { post: Post; className?: string }) {
  const [broken, setBroken] = useState(false)
  if (!post.media_path || broken) {
    return (
      <div className={cn('grid place-items-center bg-muted text-muted-foreground', className)}>
        <ImageOff className="size-5" aria-hidden />
        <span className="sr-only">No picture yet</span>
      </div>
    )
  }
  return <img src={mediaUrl(post)} alt={post.image_headline || ''} loading="lazy"
    onError={() => setBroken(true)} className={cn('object-cover', className)} />
}
