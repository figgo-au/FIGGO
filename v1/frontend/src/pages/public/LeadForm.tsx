import { useState, type FormEvent } from 'react'
import { CheckCircle2, Loader2, MessageCircle, Phone } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { api, ApiError } from '@/lib/api'
import { sendEvent, utmTags, visitorKey } from '@/lib/crm/capture'

// The enquiry form on a reel page and the link-in-bio page: a name, a way to reach them,
// optional words, and an explicit tick for future offers (never pre-ticked). The page's
// visitor key and UTM tags travel with it so the lead knows where it came from.

export function LeadForm({ slug, business, chatSlug, phone, question, compact = false, onChat }: {
  slug: string; business: string; chatSlug: string; phone?: string | null; question: string; compact?: boolean
  /** Inside the website widget the chat is a tab away, not another page. */
  onChat?: () => void
}) {
  const [f, setF] = useState({ name: '', phone: '', email: '', message: '', consent: false })
  const [hp, setHp] = useState('')
  const [more, setMore] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<string | null>(null)
  const set = (k: 'name' | 'phone' | 'email' | 'message') => (e: { target: { value: string } }) => setF(x => ({ ...x, [k]: e.target.value }))

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    if (!f.phone.trim() && !f.email.trim()) { setError('Leave a phone number or an email so we can get back to you.'); return }
    setBusy(true); setError(null)
    try {
      const r = await api<{ message: string }>(`/pub/pages/${slug}/leads`, {
        method: 'POST', json: { ...f, visitor: visitorKey(), utm: utmTags(), website: hp || undefined },
      })
      setDone(r.message)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Couldn’t send. Check your connection and try again.')
    } finally { setBusy(false) }
  }

  if (done) {
    return (
      <div className="space-y-4 text-center">
        <CheckCircle2 className="mx-auto size-10 text-st-published" />
        <p className="font-medium">{done}</p>
        <div className="flex flex-col gap-2 sm:flex-row sm:justify-center">
          {onChat
            ? <Button onClick={() => { sendEvent(slug, 'chat_click'); onChat() }}><MessageCircle />Chat with us now</Button>
            : <Button render={<a href={`/c/${chatSlug}`} onClick={() => sendEvent(slug, 'chat_click')} />} nativeButton={false}><MessageCircle />Chat with us now</Button>}
          {phone && <Button variant="outline" render={<a href={`tel:${phone.replace(/[^\d+]/g, '')}`} onClick={() => sendEvent(slug, 'call_click')} />} nativeButton={false}><Phone />Call {business}</Button>}
        </div>
      </div>
    )
  }
  return (
    <form onSubmit={submit} className="space-y-3">
      {!compact && <p className="font-semibold">{question}</p>}
      {error && <p role="alert" className="rounded-md bg-st-failed-soft px-3 py-2 text-sm text-st-failed">{error}</p>}
      <input type="text" value={hp} onChange={e => setHp(e.target.value)} tabIndex={-1} autoComplete="off" aria-hidden className="absolute -left-[9999px] size-px opacity-0" />
      <div className="space-y-1"><Label htmlFor="lf-name">Name</Label><Input id="lf-name" value={f.name} onChange={set('name')} autoComplete="name" className="h-10 text-base" /></div>
      <div className="space-y-1"><Label htmlFor="lf-phone">Mobile</Label><Input id="lf-phone" type="tel" inputMode="tel" value={f.phone} onChange={set('phone')} autoComplete="tel" className="h-10 text-base" /></div>
      {/* On the reel's pop-up, keep it short: name and mobile, the rest one tap away. */}
      {compact && !more ? (
        <button type="button" onClick={() => setMore(true)} className="text-sm text-brand hover:underline">Add an email or a question</button>
      ) : (<>
        <div className="space-y-1"><Label htmlFor="lf-email">Email</Label><Input id="lf-email" type="email" value={f.email} onChange={set('email')} autoComplete="email" className="h-10 text-base" /></div>
        <div className="space-y-1"><Label htmlFor="lf-msg">Anything you’d like to ask? <span className="font-normal text-muted-foreground">(optional)</span></Label>
          <Textarea id="lf-msg" rows={2} value={f.message} onChange={set('message')} className="text-base" /></div>
      </>)}
      <label className="flex items-start gap-2 text-sm text-muted-foreground">
        <input type="checkbox" checked={f.consent} onChange={e => setF(x => ({ ...x, consent: e.target.checked }))} className="mt-0.5 size-4 accent-[var(--brand)]" />
        Send me news and offers from {business}. You can opt out any time.
      </label>
      <Button type="submit" className="h-11 w-full text-base" disabled={busy}>{busy && <Loader2 className="animate-spin" />}Send</Button>
      <p className="text-center text-[11px] text-muted-foreground">Only {business} sees your details.</p>
    </form>
  )
}
