import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ChevronUp, Loader2, MessageCircle, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { api } from '@/lib/api'
import { cn } from '@/lib/utils'
import { sendEvent } from '@/lib/crm/capture'
import { LeadForm } from './LeadForm'

// A reel's own page: the video (or post) plays, and a few seconds in an "Interested?" card
// rises from the bottom. This is the in-content pop-up from the scope, made where it's
// allowed: Instagram doesn't permit forms inside a native Reel, so the reel links here.

interface PageInfo {
  kind: 'reel' | 'link_hub'; business: string; suburb: string | null; phone: string | null; chat_slug: string
  question: string; delay_seconds: number; title: string | null; caption?: string; has_video?: boolean; has_image?: boolean
}

export function ReelLeadPage() {
  const { slug = '' } = useParams()
  const q = useQuery({ queryKey: ['pub-page', slug], queryFn: () => api<PageInfo>(`/pub/pages/${slug}`), retry: false })
  const [open, setOpen] = useState(false)
  const [dismissed, setDismissed] = useState(false)

  useEffect(() => {
    if (!q.data) return
    sendEvent(slug, 'view')
    const t = setTimeout(() => { setOpen(true); sendEvent(slug, 'popup') }, Math.max(2, q.data.delay_seconds) * 1000)
    return () => clearTimeout(t)
  }, [q.data, slug])

  if (q.isPending) return <div className="grid min-h-dvh place-items-center bg-black"><Loader2 className="size-5 animate-spin text-white/60" /></div>
  if (q.isError || !q.data) return <div className="grid min-h-dvh place-items-center bg-subtle p-6 text-center"><p>This page isn’t available any more.</p></div>
  const d = q.data
  const media = `/pub/pages/${slug}/media`

  return (
    <div className="relative min-h-dvh bg-black text-white">
      <div className="mx-auto flex min-h-dvh max-w-md flex-col">
        <header className="flex items-center gap-3 px-4 py-3">
          <span className="grid size-9 place-items-center rounded-full bg-gradient-to-br from-brand to-brand-bright text-sm font-semibold">{d.business.slice(0, 1)}</span>
          <div className="min-w-0"><p className="truncate text-sm font-semibold">{d.business}</p>{d.suburb && <p className="text-xs text-white/60">{d.suburb}</p>}</div>
        </header>
        <div className="relative flex-1">
          {d.has_video ? (
            <video src={`${media}/video.mp4`} poster={`${media}/poster.jpg`} autoPlay muted loop playsInline controls
              className="aspect-[9/16] w-full bg-black object-contain" />
          ) : d.has_image ? (
            <img src={`${media}/image.jpg`} alt={d.title ?? ''} className="w-full object-contain" />
          ) : null}
        </div>
        {d.caption && <p className="whitespace-pre-wrap px-4 py-4 text-sm leading-relaxed text-white/85">{d.caption}</p>}
        <div className="h-24" />
      </div>

      {!open || dismissed ? (
        <button onClick={() => { setOpen(true); setDismissed(false) }}
          className="fixed inset-x-4 bottom-4 mx-auto flex max-w-md items-center justify-center gap-2 rounded-full bg-pop px-5 py-3 font-semibold text-pop-ink shadow-xl animate-in slide-in-from-bottom-4">
          <ChevronUp className="size-4" />Interested? Get in touch
        </button>
      ) : (
        <div className="fixed inset-x-0 bottom-0 z-10 animate-in slide-in-from-bottom-8 duration-500">
          <div className={cn('mx-auto max-w-md rounded-t-3xl bg-background p-5 pb-6 text-foreground shadow-2xl')}>
            <div className="mb-3 flex items-start justify-between gap-3">
              <p className="text-lg font-semibold leading-snug">{d.question}</p>
              <button onClick={() => setDismissed(true)} aria-label="Close" className="rounded-full p-1 text-muted-foreground hover:bg-muted"><X className="size-5" /></button>
            </div>
            <LeadForm slug={slug} business={d.business} chatSlug={d.chat_slug} phone={d.phone} question={d.question} compact />
            <div className="mt-3 text-center">
              <Button variant="link" render={<a href={`/c/${d.chat_slug}`} onClick={() => sendEvent(slug, 'chat_click')} />} nativeButton={false}><MessageCircle />Or chat with us now</Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
