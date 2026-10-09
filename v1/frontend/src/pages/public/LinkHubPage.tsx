import { useEffect } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Loader2, MessageCircle, Phone, Play } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { api } from '@/lib/api'
import { sendEvent } from '@/lib/crm/capture'
import { LeadForm } from './LeadForm'

// The link in the bio: chat, call, the latest reels, and an enquiry form. Every visit and
// enquiry is counted, and every enquiry becomes a contact in the CRM.

interface HubInfo {
  business: string; suburb: string | null; phone: string | null; chat_slug: string; question: string
  reels: { slug: string; title: string | null; has_video: boolean }[]
}

export function LinkHubPage() {
  const { slug = '' } = useParams()
  const q = useQuery({ queryKey: ['pub-hub', slug], queryFn: () => api<HubInfo>(`/pub/pages/${slug}`), retry: false })
  useEffect(() => { if (q.data) sendEvent(slug, 'view') }, [q.data, slug])
  if (q.isPending) return <div className="grid min-h-dvh place-items-center bg-subtle"><Loader2 className="size-5 animate-spin text-muted-foreground" /></div>
  if (q.isError || !q.data) return <div className="grid min-h-dvh place-items-center bg-subtle p-6 text-center"><p>This page isn’t available any more.</p></div>
  const d = q.data
  return (
    <div className="min-h-dvh bg-gradient-to-b from-night to-night-raised px-4 py-10 text-night-ink">
      <main className="mx-auto max-w-md space-y-6">
        <header className="text-center">
          <span className="mx-auto grid size-16 place-items-center rounded-full bg-gradient-to-br from-brand-bright to-pop text-2xl font-semibold text-white shadow-lg">{d.business.slice(0, 1)}</span>
          <h1 className="mt-3 text-xl font-semibold">{d.business}</h1>
          {d.suburb && <p className="text-sm text-night-muted">{d.suburb}</p>}
        </header>
        <div className="grid gap-2">
          <Button className="h-12 bg-pop text-base text-pop-ink hover:bg-pop/90" render={<a href={`/c/${d.chat_slug}`} onClick={() => sendEvent(slug, 'chat_click')} />} nativeButton={false}><MessageCircle />Chat with us</Button>
          {d.phone && <Button variant="outline" className="h-12 border-white/20 bg-white/5 text-base text-night-ink hover:bg-white/10" render={<a href={`tel:${d.phone.replace(/[^\d+]/g, '')}`} onClick={() => sendEvent(slug, 'call_click')} />} nativeButton={false}><Phone />Call {d.phone}</Button>}
        </div>
        {d.reels.length > 0 && (
          <section>
            <h2 className="mb-2 text-sm font-semibold text-night-muted">Latest</h2>
            <div className="grid grid-cols-3 gap-2">
              {d.reels.map(r => (
                <Link key={r.slug} to={`/r/${r.slug}`} className="group relative aspect-[9/16] overflow-hidden rounded-lg bg-white/5">
                  <img src={`/pub/pages/${r.slug}/media/poster.jpg`} alt={r.title ?? ''} loading="lazy" className="size-full object-cover transition-transform group-hover:scale-105" />
                  {r.has_video && <Play className="absolute right-1.5 top-1.5 size-4 fill-white text-white drop-shadow" />}
                  {r.title && <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/80 p-1.5 text-[11px] leading-tight">{r.title}</span>}
                </Link>
              ))}
            </div>
          </section>
        )}
        <section className="rounded-2xl bg-background p-5 text-foreground shadow-xl">
          <LeadForm slug={slug} business={d.business} chatSlug={d.chat_slug} phone={d.phone} question={d.question} />
        </section>
      </main>
    </div>
  )
}
