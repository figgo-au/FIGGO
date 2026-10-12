import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useParams } from 'react-router-dom'
import { Bot, Loader2, Send, ShieldCheck, UserRound, X } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api, ApiError } from '@/lib/api'
import { sendEvent } from '@/lib/crm/capture'
import { cn } from '@/lib/utils'
import { LeadForm } from './LeadForm'

// The business's own chat page: a link in their Instagram bio or Google profile opens a
// conversation with their AI front desk. No app, no account. The conversation is kept on
// this device (a random key in local storage), and a reply from the team shows up here too.
//
// The same page runs inside the website widget (web/widget.js) with ?embed=1: a compact
// header with a close button, and, when the widget's page is given (?w=), a second tab to
// leave details instead of chatting. Chats started there are filed as from the website.

interface Info { business: string; greeting: string; assistant_name: string | null; enabled: boolean; suburb: string | null }
interface Msg { id: string; from: 'you' | 'assistant' | 'team'; body: string; at: string }
interface PageInfo { business: string; phone: string | null; question: string; chat_slug: string }

const storageKey = (slug: string) => `ct-chat-${slug}`
function readToken(slug: string) { try { return localStorage.getItem(storageKey(slug)) } catch { return null } }
function writeToken(slug: string, t: string | null) {
  try { if (t) localStorage.setItem(storageKey(slug), t); else localStorage.removeItem(storageKey(slug)) } catch { /* private mode: lasts for this visit */ }
}

function attribution(): Record<string, string> {
  const p = new URLSearchParams(window.location.search)
  const out: Record<string, string> = {}
  p.forEach((v, k) => { if (k.startsWith('utm_') || k === 'gclid' || k === 'fbclid' || k === 'ref') out[k] = v.slice(0, 200) })
  return out
}

function embedParams() {
  const p = new URLSearchParams(window.location.search)
  const embed = p.get('embed') === '1'
  // The owner's preview in Settings: looks the same, sends nothing and counts nothing.
  const preview = embed && p.get('preview') === '1'
  return { embed, preview, widgetPage: embed && !preview ? p.get('w') : null }
}

/** Ask the website widget around this frame to close it. Carries no data, so any parent may hear it. */
function closeWidget() {
  if (window.parent !== window) window.parent.postMessage({ type: 'caretide:close' }, '*')
}

export function HostedChatPage() {
  const { slug = '' } = useParams()
  const [{ embed, preview, widgetPage }] = useState(embedParams)
  const [tab, setTab] = useState<'chat' | 'details'>('chat')
  const info = useQuery({ queryKey: ['pub-chat', slug], queryFn: () => api<Info>(`/pub/chat/${slug}`), retry: false })
  const page = useQuery({ queryKey: ['pub-page', widgetPage], queryFn: () => api<PageInfo>(`/pub/pages/${widgetPage}`), enabled: !!widgetPage, retry: false })
  const [token, setToken] = useState<string | null>(() => readToken(slug))
  const [messages, setMessages] = useState<Msg[]>([])
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [hp, setHp] = useState('')
  const bottom = useRef<HTMLDivElement>(null)

  // Opening the widget counts as a view of the website's enquiry page.
  useEffect(() => { if (widgetPage) sendEvent(widgetPage, 'view') }, [widgetPage])

  const thread = useQuery({
    queryKey: ['pub-chat-thread', slug, token], enabled: !!token, retry: false,
    refetchInterval: q => (q.state.error ? false : 6000),
    queryFn: () => api<{ messages: Msg[] }>(`/pub/chat/${slug}/messages?token=${encodeURIComponent(token!)}`),
  })
  // A thread that no longer exists (cleared, or from another device) starts afresh.
  const expired = thread.error instanceof ApiError && thread.error.status === 404
  const liveToken = expired ? null : token
  const shown = !expired && thread.data?.messages.length && thread.data.messages.length >= messages.length ? thread.data.messages : messages
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [shown.length, sending, tab])

  async function send(e: FormEvent) {
    e.preventDefault()
    const body = text.trim()
    if (!body || sending || preview) return
    setSending(true); setError(null); setText('')
    setMessages(m => [...(shown.length ? shown : m), { id: `local-${Date.now()}`, from: 'you', body, at: new Date().toISOString() }])
    try {
      const r = await api<{ token: string; messages: Msg[] }>(`/pub/chat/${slug}/messages`, {
        method: 'POST',
        json: { text: body, token: liveToken, utm: liveToken ? undefined : attribution(), via: embed ? 'widget' : undefined, website: hp || undefined },
      })
      setMessages(r.messages)
      // A new thread's key changes with the token, which fetches it; an existing one refreshes.
      if (r.token !== liveToken) { setToken(r.token); writeToken(slug, r.token) } else void thread.refetch()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Couldn’t send. Check your connection and try again.')
      setText(body)
    } finally {
      setSending(false)
    }
  }

  const frame = embed ? 'flex h-dvh flex-col bg-subtle' : 'flex min-h-dvh flex-col bg-subtle'
  if (info.isPending) return <div className={cn(frame, 'items-center justify-center')}><Loader2 className="size-5 animate-spin text-muted-foreground" /></div>
  if (info.isError || !info.data) {
    return (
      <div className={cn(frame, 'items-center justify-center p-6 text-center')}>
        <p className="font-medium">This chat isn’t active.</p>
        <p className="mt-1 text-sm text-muted-foreground">{embed ? 'Please contact the business directly.' : 'Check the link, or contact the business directly.'}</p>
        {embed && <Button variant="outline" size="sm" className="mt-4" onClick={closeWidget}>Close</Button>}
      </div>
    )
  }
  const d = info.data
  const greeting: Msg = { id: 'greeting', from: 'assistant', body: d.greeting, at: '' }
  const list = shown.length ? shown : [greeting]
  const showTabs = embed && !!page.data

  return (
    <div className={frame}>
      <header className={cn('z-10 border-b bg-background/90 backdrop-blur', !embed && 'sticky top-0')}>
        <div className={cn('mx-auto flex max-w-2xl items-center gap-3 px-4', embed ? 'py-2.5' : 'py-3')}>
          <span className={cn('grid shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand to-brand-bright font-semibold text-white', embed ? 'size-9 text-sm' : 'size-10 text-sm')}>{d.business.slice(0, 1)}</span>
          <div className="min-w-0 flex-1">
            <h1 className="truncate font-semibold">{d.business}</h1>
            <p className="flex items-center gap-1 text-xs text-muted-foreground"><span className="size-1.5 rounded-full bg-st-published" />Replies straight away{d.suburb ? ` · ${d.suburb}` : ''}</p>
          </div>
          {embed && !preview && <Button variant="ghost" size="icon" onClick={closeWidget} aria-label="Close chat"><X /></Button>}
        </div>
        {showTabs && (
          <div role="tablist" aria-label="How to reach us" className="mx-auto flex max-w-2xl gap-1 px-4 pb-2">
            {([['chat', 'Chat'], ['details', 'Leave your details']] as const).map(([k, label]) => (
              <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                className={cn('rounded-full px-3 py-1 text-sm transition-colors', tab === k ? 'bg-foreground text-background' : 'text-muted-foreground hover:text-foreground')}>{label}</button>
            ))}
          </div>
        )}
      </header>

      {showTabs && tab === 'details' ? (
        <main className="mx-auto w-full max-w-2xl flex-1 overflow-y-auto px-4 py-5">
          <LeadForm slug={widgetPage!} business={page.data!.business} chatSlug={page.data!.chat_slug} phone={page.data!.phone}
            question={page.data!.question} onChat={() => setTab('chat')} />
        </main>
      ) : (<>
        <main className={cn('mx-auto w-full max-w-2xl flex-1 space-y-3 px-4 py-5', embed && 'overflow-y-auto')}>
          <p className="mx-auto flex max-w-sm items-center justify-center gap-1.5 text-center text-xs text-muted-foreground">
            <ShieldCheck className="size-3.5 shrink-0" />You’re chatting with an AI assistant. A person from the team can step in at any time.
          </p>
          {list.map(m => (
            <div key={m.id} className={cn('flex flex-col', m.from === 'you' ? 'items-end' : 'items-start')}>
              {m.from !== 'you' && <span className="mb-0.5 flex items-center gap-1 px-1 text-[11px] text-muted-foreground">{m.from === 'team' ? <><UserRound className="size-3" />{d.business}</> : <><Bot className="size-3" />{d.assistant_name || 'Assistant'}</>}</span>}
              <div className={cn('max-w-[85%] whitespace-pre-wrap rounded-2xl px-3.5 py-2 text-[15px] leading-relaxed shadow-xs',
                m.from === 'you' ? 'rounded-br-md bg-brand text-brand-foreground' : 'rounded-bl-md bg-background ring-1 ring-border')}>{m.body}</div>
            </div>
          ))}
          {sending && <div className="flex"><div className="rounded-2xl rounded-bl-md bg-background px-4 py-3 ring-1 ring-border"><span className="flex gap-1" aria-label="Typing"><span className="size-1.5 animate-bounce rounded-full bg-muted-foreground" /><span className="size-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:150ms]" /><span className="size-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:300ms]" /></span></div></div>}
          <div ref={bottom} />
        </main>
        <form onSubmit={send} className={cn('border-t bg-background/95 backdrop-blur', !embed && 'sticky bottom-0')}>
          <div className="mx-auto max-w-2xl px-4 py-3">
            {error && <p role="alert" className="mb-2 text-sm text-destructive">{error}</p>}
            {/* Honeypot: hidden from people, filled in by bots. */}
            <input type="text" name="website" value={hp} onChange={e => setHp(e.target.value)} tabIndex={-1} autoComplete="off" aria-hidden className="absolute -left-[9999px] size-px opacity-0" />
            <div className="flex gap-2">
              <Input value={text} onChange={e => setText(e.target.value)} disabled={preview} aria-label="Your message" maxLength={1000} className="h-11 text-base"
                placeholder={preview ? 'Preview: sending is off' : d.enabled ? 'Type your message' : 'Leave a message for the team'} />
              <Button type="submit" size="icon-lg" className="size-11" disabled={!text.trim() || sending || preview} aria-label="Send">{sending ? <Loader2 className="animate-spin" /> : <Send />}</Button>
            </div>
            <p className="mt-2 text-center text-[11px] text-muted-foreground">Your details are only shared with {d.business}.</p>
          </div>
        </form>
      </>)}
    </div>
  )
}
