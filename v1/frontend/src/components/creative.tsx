import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Camera, Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { api, ApiError } from '@/lib/api'
import { isCarousel, slideUrl } from '@/lib/posts'
import type { Post } from '@/lib/types'
import { ensureRights, pickFiles, uploadFiles } from '@/lib/uploads'

// Two pieces of a post's creative that show up in more than one place: a carousel's slides,
// and a photo the AI asked the owner for (campaigns/creative.py, app.py's /photo and
// /photo-request/skip).

/** The slides after a carousel's cover, small, in order. */
export function CarouselStrip({ post }: { post: Post }) {
  if (!isCarousel(post)) return null
  const slides = post.creative?.slide_media ?? []
  return (
    <div className="space-y-1.5">
      <p className="text-xs text-muted-foreground">
        Carousel · {slides.length + 1} images, swiped on Instagram. Facebook and Google show the first.
      </p>
      <div className="flex gap-1.5 overflow-x-auto pb-1">
        {slides.map((_, i) => (
          <img key={i} src={slideUrl(post, i + 1)} alt={`Slide ${i + 2}`} loading="lazy"
            className="aspect-[4/5] w-16 shrink-0 rounded-md border object-cover" />
        ))}
      </div>
    </div>
  )
}

/** Add the photo the AI asked for (it goes straight onto the post, and is filed where
 *  later posts can use it too), or skip it and let the AI decide what the post does instead. */
export function PhotoRequestActions({ post }: { post: Post }) {
  const qc = useQueryClient()
  const [busy, setBusy] = useState<'add' | 'skip' | null>(null)
  const refresh = () => qc.invalidateQueries({ predicate: q => ['campaigns', 'stats'].includes(q.queryKey[0] as string) })

  const add = async () => {
    try { if (!(await ensureRights())) return } catch { toast.error('Could not reach the server.'); return }
    const files = await pickFiles(false)
    if (!files.length) return
    setBusy('add')
    const ok = await uploadFiles(`/api/posts/${post.id}/photo`, files)
    if (ok) toast.success('Photo added. The post is using it now.')
    await refresh()
    setBusy(null)
  }

  const skip = async () => {
    setBusy('skip')
    try {
      const r = await api<{ reworking: boolean }>(`/api/posts/${post.id}/photo-request/skip`, { method: 'POST' })
      toast(r.reworking ? 'Skipped. The AI is reworking that post without the photo.' : 'Skipped. The post stays as it is.')
      // The rework is an AI turn on the server; look again once it has had time to land.
      if (r.reworking) setTimeout(() => void refresh(), 20_000)
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Could not skip that.')
    }
    await refresh()
    setBusy(null)
  }

  return (
    <div className="flex flex-wrap gap-2">
      <Button size="sm" disabled={!!busy} onClick={add}>
        {busy === 'add' ? <Loader2 className="animate-spin" /> : <Camera />} Add photo
      </Button>
      <Button size="sm" variant="ghost" disabled={!!busy} onClick={skip}>
        {busy === 'skip' && <Loader2 className="animate-spin" />} Skip
      </Button>
    </div>
  )
}
