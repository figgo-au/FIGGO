import { Link } from 'react-router-dom'
import { Pill } from '@/components/ui/pill'
import { postStatus, shortDate, type Post } from '@/lib/posts'

// One post in a list (the Posts screen, a product's Posts panel): its picture, what it is
// about, the start of its caption and its status. The whole row is the link.
export function PostRow({ post, productName }: { post: Post; productName?: string }) {
  const status = postStatus(post)
  return (
    <Link to={`/posts/${post.id}`}
      className="flex items-start gap-4 rounded-2xl border bg-card p-3 transition-colors hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring sm:p-4">
      <PostPicture post={post} className="size-18 shrink-0 rounded-xl sm:size-20" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <Pill tone={status.tone}>{status.label}</Pill>
          <span className="text-xs text-muted-foreground">{shortDate(post.created_at)}</span>
        </div>
        {productName && <p className="mt-1.5 font-display font-semibold">{productName}</p>}
        <p className="mt-1 line-clamp-2 text-sm leading-relaxed text-muted-foreground">{post.caption}</p>
      </div>
    </Link>
  )
}

// The post's own picture (or clip), served only to its business. Decoration in a list: the
// words beside it say what the post is.
export function PostPicture({ post, className, alt = '' }: { post: Post; className?: string; alt?: string }) {
  if (post.media.type === 'video') {
    return <video src={post.media.url} muted playsInline preload="metadata" aria-label={alt || undefined}
      className={`bg-muted object-cover ${className ?? ''}`} />
  }
  return <img src={post.media.url} alt={alt} className={`bg-muted object-cover ${className ?? ''}`} />
}
