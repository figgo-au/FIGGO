import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowUp, CalendarDays, Check, CheckCheck, Loader2, RotateCcw, Sparkles } from 'lucide-react'
import { useOpenDay } from '@/components/DayDrawer'
import { PostImage, StatusBadge } from '@/components/posts'
import { Button } from '@/components/ui/button'
import { api } from '@/lib/api'
import { resetChat, sendMessage, useChat, type ChatMessage, type Step } from '@/lib/chat'
import { Markdown } from '@/lib/markdown'
import { dayKey, fmt, timeOf } from '@/lib/posts'
import { useBusiness, useCampaigns, usePostRequest } from '@/lib/queries'

// Ask for a campaign in plain words. The agent streams its reply and its working steps;
// when it saves a campaign, the campaign appears beside the chat (desktop) or under the
// reply (phones), every post one tap from its editor.

interface Starter { id: string; title: string; why: string; brief: string }

export function CampaignPage() {
  const chat = useChat()
  const qc = useQueryClient()
  const business = useBusiness()
  const name = business.data?.profile.name
  const endRef = useRef<HTMLDivElement>(null)
  const lastText = chat.messages.at(-1)?.text.length ?? 0

  useEffect(() => { endRef.current?.scrollIntoView({ block: 'end' }) }, [chat.messages.length, lastText, chat.steps.length])

  const send = (text: string) => void sendMessage(text, qc)
  const latestCampaignMsg = [...chat.messages].reverse().find(m => m.campaignId)?.id

  return (
    <div className="grid h-[calc(100dvh-3.5rem)] lg:h-dvh lg:grid-cols-[1fr_400px]">
      <section className="flex min-h-0 flex-col" aria-label="Conversation">
        <header className="flex items-center justify-between gap-4 border-b bg-background/80 px-4 py-3 backdrop-blur sm:px-8">
          <div>
            <h1 className="font-semibold tracking-tight">New campaign</h1>
            <p className="text-xs text-muted-foreground">Say what you want to promote. Nothing is posted until you approve it.</p>
          </div>
          {chat.messages.length > 0 && (
            <Button variant="ghost" size="sm" disabled={chat.sending} onClick={resetChat}><RotateCcw /> New conversation</Button>
          )}
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-3xl px-4 py-6 sm:px-8">
            {chat.messages.length === 0 ? <Starters name={name} onPick={send} /> : (
              <ol className="space-y-5" aria-live="polite">
                {chat.messages.map(m => (
                  <li key={m.id}>
                    <Bubble m={m} sending={chat.sending && m === chat.messages.at(-1)} steps={chat.steps} />
                    {m.campaignId && (
                      <div className="mt-3 lg:hidden">
                        {m.id === latestCampaignMsg ? <CampaignCard id={m.campaignId} /> : <CampaignChip id={m.campaignId} />}
                      </div>
                    )}
                  </li>
                ))}
              </ol>
            )}
            <div ref={endRef} />
          </div>
        </div>

        <Composer disabled={chat.sending} onSend={send} />
      </section>

      <aside className="hidden min-h-0 overflow-y-auto border-l bg-subtle p-5 lg:block" aria-label="Campaign">
        {chat.campaignId ? <CampaignCard id={chat.campaignId} /> : (
          <div className="grid h-full place-items-center text-center">
            <div className="max-w-xs">
              <span className="mx-auto grid size-12 place-items-center rounded-2xl bg-brand-soft text-brand"><CalendarDays className="size-5" /></span>
              <p className="mt-4 font-medium">Your campaign will appear here</p>
              <p className="mt-1 text-sm text-muted-foreground">Every post, with its day, time and picture. Open any of them to edit before you approve.</p>
            </div>
          </div>
        )}
      </aside>
    </div>
  )
}

function Starters({ name, onPick }: { name?: string; onPick: (brief: string) => void }) {
  const starters = useQuery({ queryKey: ['starters'], queryFn: () => api<Starter[]>('/api/starters'), staleTime: 5 * 60_000 })
  return (
    <div className="py-6 sm:py-10">
      <div className="text-center">
        <span className="mx-auto grid size-12 place-items-center rounded-2xl bg-gradient-to-br from-brand to-brand-bright text-brand-foreground shadow-lg"><Sparkles className="size-5" /></span>
        <h2 className="mt-5 text-2xl font-semibold tracking-[-0.02em]">What should we promote{name ? ` for ${name}` : ''}?</h2>
        <p className="mx-auto mt-2 max-w-md text-sm text-muted-foreground">
          Type it in your own words below, like you would tell a staff member. Or start from one of these ideas.
        </p>
      </div>
      <div className="mt-8 grid gap-3 sm:grid-cols-2">
        {starters.isPending && [0, 1, 2, 3].map(i => <div key={i} className="h-28 animate-pulse rounded-xl border bg-card" />)}
        {starters.data?.map((s, i) => (
          <button key={s.id} onClick={() => onPick(s.brief)} style={{ animationDelay: `${i * 70}ms` }}
            className="group rounded-xl border bg-card p-4 text-left transition-all animate-in fade-in slide-in-from-bottom-2 fill-mode-both duration-500 hover:-translate-y-0.5 hover:border-brand/40 hover:shadow-[0_10px_30px_-12px_oklch(0.3_0.1_264/0.25)]">
            <p className="font-medium group-hover:text-brand">{s.title}</p>
            <p className="mt-1 text-sm text-muted-foreground">{s.why}</p>
          </button>
        ))}
      </div>
    </div>
  )
}

function Bubble({ m, sending, steps }: { m: ChatMessage; sending: boolean; steps: Step[] }) {
  if (m.role === 'you') {
    return (
      <div className="flex justify-end animate-in fade-in slide-in-from-bottom-1 duration-300">
        <p className="max-w-[85%] whitespace-pre-line rounded-2xl rounded-br-sm bg-brand px-4 py-2.5 text-sm text-brand-foreground">{m.text}</p>
      </div>
    )
  }
  if (m.role === 'error') {
    return <p role="alert" className="max-w-[85%] rounded-2xl rounded-bl-sm bg-st-failed-soft px-4 py-2.5 text-sm text-st-failed">{m.text}</p>
  }
  return (
    <div className="flex gap-3 animate-in fade-in duration-300">
      <span aria-hidden className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand to-brand-bright text-brand-foreground"><Sparkles className="size-3.5" /></span>
      <div className="min-w-0 flex-1 text-sm leading-relaxed">
        {sending && steps.length > 0 && (
          <ul className="mb-3 space-y-1.5">
            {steps.map(s => (
              <li key={s.label} className="flex items-center gap-2 text-muted-foreground animate-in fade-in slide-in-from-left-1 duration-300">
                {s.done ? <Check className="size-3.5 text-st-published" /> : <Loader2 className="size-3.5 animate-spin" />}{s.label}
              </li>
            ))}
          </ul>
        )}
        {m.text ? <Markdown text={m.text} /> : sending && !steps.length && (
          <span className="inline-flex gap-1 py-2" aria-label="Thinking">
            {[0, 1, 2].map(i => <span key={i} className="size-1.5 animate-bounce rounded-full bg-muted-foreground/60" style={{ animationDelay: `${i * 150}ms` }} />)}
          </span>
        )}
        {sending && m.text && <span aria-hidden className="ml-0.5 inline-block h-4 w-0.5 animate-pulse bg-foreground/60 align-middle" />}
        {import.meta.env.DEV && m.meta && <p className="mt-2 text-xs text-muted-foreground">{m.meta}</p>}
      </div>
    </div>
  )
}

function Composer({ disabled, onSend }: { disabled: boolean; onSend: (t: string) => void }) {
  const [text, setText] = useState('')
  const ref = useRef<HTMLTextAreaElement>(null)
  const submit = () => {
    if (!text.trim() || disabled) return
    onSend(text)
    setText('')
  }
  // Grow with the text, up to a point.
  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`
  }, [text])

  return (
    <div className="border-t bg-background/80 px-4 py-3 backdrop-blur sm:px-8">
      <form className="mx-auto flex max-w-3xl items-end gap-2 rounded-2xl border bg-card p-2 shadow-sm transition-shadow focus-within:border-brand/50 focus-within:shadow-[0_0_0_4px_color-mix(in_oklch,var(--brand)_12%,transparent)]"
        onSubmit={e => { e.preventDefault(); submit() }}>
        <label htmlFor="ask" className="sr-only">Describe what you want to promote</label>
        <textarea id="ask" ref={ref} rows={1} value={text} onChange={e => setText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit() } }}
          placeholder="e.g. Promote our open home this Saturday at 14 Darling St"
          className="max-h-[200px] min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-base outline-none sm:text-sm placeholder:text-muted-foreground" />
        <Button type="submit" size="icon-lg" disabled={disabled || !text.trim()} aria-label="Send" className="rounded-xl">
          {disabled ? <Loader2 className="animate-spin" /> : <ArrowUp />}
        </Button>
      </form>
      <p className="mx-auto mt-1.5 max-w-3xl px-1 text-[11px] text-muted-foreground">Enter to send, Shift+Enter for a new line.</p>
    </div>
  )
}

/** The campaign a reply saved: every post, approve all, open any day. */
function CampaignCard({ id }: { id: string }) {
  const campaigns = useCampaigns()
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'
  const openDay = useOpenDay()
  const c = campaigns.data?.find(x => x.id === id)
  const approveAll = usePostRequest(() => ({ path: `/api/campaigns/${id}/approve` }),
    'Approved. Each post will go out at its time.')

  if (!c) return campaigns.isPending ? <div className="h-64 animate-pulse rounded-xl border bg-card" /> : null
  const waiting = c.posts.filter(p => p.status === 'awaiting_approval').length

  return (
    <div className="overflow-hidden rounded-xl border bg-card shadow-sm animate-in fade-in slide-in-from-bottom-2 duration-500">
      <div className="border-b p-4">
        <p className="text-xs font-medium text-brand">{c.source === 'baseline' ? 'Written for you' : 'Campaign'} · {c.posts.length} posts</p>
        <h2 className="mt-1 font-semibold tracking-tight">{c.title}</h2>
        {(c.goal || c.summary) && <p className="mt-1 text-sm text-muted-foreground">{c.goal || c.summary}</p>}
      </div>
      <ul className="divide-y">
        {c.posts.map(p => (
          <li key={p.id}>
            <button onClick={() => openDay(dayKey(p.scheduled_at, tz))}
              className="flex w-full items-center gap-3 px-4 py-2.5 text-left transition-colors hover:bg-subtle focus-visible:bg-subtle focus-visible:outline-none">
              <PostImage post={p} className="size-11 shrink-0 rounded-md border" />
              <span className="min-w-0 flex-1">
                <span className="block text-xs text-muted-foreground">{fmt(p.scheduled_at, tz, { weekday: 'short', day: 'numeric', month: 'short' })} · {timeOf(p.scheduled_at, tz)}</span>
                <span className="block truncate text-sm font-medium">{p.angle}</span>
              </span>
              <StatusBadge status={p.status} className="hidden sm:inline-flex" />
            </button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2 border-t p-4">
        {waiting > 0 && (
          <Button disabled={approveAll.isPending} onClick={() => approveAll.mutate(undefined)}>
            {approveAll.isPending ? <Loader2 className="animate-spin" /> : <CheckCheck />} Approve all {waiting}
          </Button>
        )}
        <Button variant="outline" render={<Link to="/app/calendar" />} nativeButton={false}><CalendarDays /> Calendar</Button>
      </div>
    </div>
  )
}

/** An earlier campaign in the conversation, small, so cards don't stack up on phones. */
function CampaignChip({ id }: { id: string }) {
  const c = useCampaigns().data?.find(x => x.id === id)
  if (!c) return null
  return (
    <Link to="/app/calendar" className="inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1.5 text-xs">
      <CalendarDays className="size-3.5 text-brand" />{c.title} · {c.posts.length} posts
    </Link>
  )
}
