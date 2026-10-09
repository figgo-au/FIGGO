import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft, Bot, CalendarPlus, CheckCircle2, FlaskConical, Hand, Inbox, Loader2, MessagesSquare, RotateCcw, Search, Send, Sparkles, UserRound,
} from 'lucide-react'
import { BookingDialog } from '@/components/crm/BookingDialog'
import { ChannelBadge, ClassificationBadge, ContactAvatar, EmptyState, StageBadge } from '@/components/crm/common'
import { SimulatorSheet } from '@/components/crm/SimulatorSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useConversation, useConversations, useCrmMutation } from '@/lib/crm/api'
import { localTime } from '@/lib/crm/dates'
import { ago, fullTime } from '@/lib/crm/format'
import type { Conversation, ConversationDetail, ConversationStatus, Message } from '@/lib/crm/types'
import { useBusiness } from '@/lib/queries'
import { cn } from '@/lib/utils'

// Every conversation from every channel, with the ones that need a person first. The AI
// answers on its own; this is where you see what it said, step in, and hand back.

type Filter = 'needs_human' | 'ai_active' | 'human_active' | 'closed' | 'open'
const FILTERS: [Filter, string][] = [['open', 'Open'], ['needs_human', 'Needs you'], ['ai_active', 'AI handling'], ['human_active', 'You’re handling'], ['closed', 'Closed']]

const STATUS_META: Record<ConversationStatus, { label: string; cls: string }> = {
  needs_human: { label: 'Needs you', cls: 'bg-pop-soft text-pop-ink' },
  ai_active: { label: 'AI handling', cls: 'bg-brand-soft text-brand dark:bg-brand/20 dark:text-brand-bright' },
  human_active: { label: 'You’re handling', cls: 'bg-st-scheduled-soft text-st-scheduled' },
  closed: { label: 'Closed', cls: 'bg-muted text-muted-foreground' },
}

export function InboxPage() {
  const { id } = useParams()
  const [filter, setFilter] = useState<Filter>('open')
  const [q, setQ] = useState('')
  const [simOpen, setSimOpen] = useState(false)
  const list = useConversations({ status: filter, q })
  const counts = list.data?.counts
  const rows = list.data?.conversations ?? []
  const navigate = useNavigate()

  return (
    <div className="flex h-[calc(100dvh-3.5rem)] min-h-0 flex-col lg:h-dvh">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b bg-background px-4 py-3 sm:px-6">
        <div>
          <p className="text-xs text-muted-foreground">Customers</p>
          <h1 className="text-xl font-semibold tracking-tight">Inbox</h1>
        </div>
        <Button variant="outline" onClick={() => setSimOpen(true)}><FlaskConical />Test as a customer</Button>
      </header>
      <div className="flex min-h-0 flex-1">
        {/* The list: the whole screen on phones until a thread is opened. */}
        <aside className={cn('flex min-h-0 w-full flex-col border-r bg-card md:w-80 lg:w-96', id && 'hidden md:flex')}>
          <div className="space-y-2 border-b p-3">
            <label className="relative block">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input value={q} onChange={e => setQ(e.target.value)} placeholder="Search name or message" className="h-9 pl-9" aria-label="Search conversations" />
            </label>
            <div role="group" aria-label="Filter" className="flex gap-1 overflow-x-auto">
              {FILTERS.map(([v, label]) => {
                const n = v === 'open' ? (counts ? counts.ai_active + counts.needs_human + counts.human_active : undefined) : counts?.[v]
                return (
                  <button key={v} aria-pressed={filter === v} onClick={() => setFilter(v)}
                    className={cn('inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-xs transition-colors',
                      filter === v ? 'bg-foreground text-background' : 'text-muted-foreground hover:bg-subtle hover:text-foreground')}>
                    {label}{n !== undefined && n > 0 && <span className={cn('tabular-nums', v === 'needs_human' && filter !== v && 'rounded-full bg-pop px-1.5 text-pop-ink')}>{n}</span>}
                  </button>
                )
              })}
            </div>
          </div>
          <ul className="min-h-0 flex-1 overflow-y-auto">
            {list.isPending ? <li className="p-3"><Skeleton className="h-60" /></li> : rows.length === 0 ? (
              <li className="p-6 text-center text-sm text-muted-foreground">
                {filter === 'needs_human' ? 'Nothing needs you right now.' : 'No conversations here yet.'}
                <button onClick={() => setSimOpen(true)} className="mt-2 block w-full text-brand hover:underline">Try your front desk as a customer</button>
              </li>
            ) : rows.map(c => <Row key={c.id} c={c} active={c.id === id} />)}
          </ul>
        </aside>
        <section className={cn('min-h-0 min-w-0 flex-1 bg-subtle', !id && 'hidden md:block')}>
          {id ? <Thread id={id} /> : (
            <div className="grid h-full place-items-center p-6">
              <EmptyState icon={Inbox} title="Pick a conversation" className="max-w-md border-none bg-transparent">
                Messages from your website chat, Instagram, Facebook and WhatsApp land here. The AI answers straight away; anything it hands over shows as <span className="font-medium text-foreground">Needs you</span>.
              </EmptyState>
            </div>
          )}
        </section>
      </div>
      <SimulatorSheet open={simOpen} onOpenChange={setSimOpen} onOpenThread={cid => { setSimOpen(false); navigate(`/app/inbox/${cid}`) }} />
    </div>
  )
}

function Row({ c, active }: { c: Conversation; active: boolean }) {
  const last = c.last_message
  return (
    <li>
      <Link to={`/app/inbox/${c.id}`}
        className={cn('flex gap-3 border-b px-3 py-3 transition-colors hover:bg-subtle', active && 'bg-brand-soft/60 dark:bg-brand/10')}>
        <ContactAvatar name={c.contact.name} id={c.contact.id} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <p className="truncate text-sm font-medium">{c.contact.name || c.contact.phone_display || 'Visitor'}</p>
            <span className="shrink-0 text-[11px] text-muted-foreground">{ago(last?.at ?? c.updated_at)}</span>
          </div>
          <p className="mt-0.5 line-clamp-1 text-xs text-muted-foreground">
            {last?.author === 'ai' && <Bot className="mr-1 inline size-3" aria-label="AI" />}{last?.author === 'staff' && 'You: '}{last?.body ?? ''}
          </p>
          <div className="mt-1.5 flex items-center gap-2">
            <ChannelBadge channel={c.channel} />
            <span className={cn('rounded-full px-1.5 py-px text-[10px] font-medium', STATUS_META[c.status].cls)}>{STATUS_META[c.status].label}</span>
            {c.is_test && <span className="rounded-full border px-1.5 py-px text-[10px] text-muted-foreground">Test</span>}
          </div>
        </div>
      </Link>
    </li>
  )
}

function Thread({ id }: { id: string }) {
  const q = useConversation(id)
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'
  const bottom = useRef<HTMLDivElement>(null)
  const count = q.data?.messages.length ?? 0
  useEffect(() => { bottom.current?.scrollIntoView({ block: 'end' }) }, [count])
  if (q.isPending) return <div className="p-6"><Skeleton className="h-96" /></div>
  if (!q.data) return <div className="p-6"><EmptyState icon={MessagesSquare} title="Conversation not found" /></div>
  const c = q.data
  return (
    <div className="flex h-full min-h-0">
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <ThreadHeader c={c} />
        <div className="min-h-0 flex-1 overflow-y-auto px-3 py-4 sm:px-6">
          {c.status === 'needs_human' && c.escalation_reason && (
            <div className="mx-auto mb-4 flex max-w-2xl items-start gap-2 rounded-lg border border-pop/40 bg-pop-soft px-3 py-2 text-sm text-pop-ink">
              <Hand className="mt-0.5 size-4 shrink-0" />
              <span><span className="font-medium">The AI handed this over.</span> {c.summary ?? ''}</span>
            </div>
          )}
          <ol className="mx-auto max-w-2xl space-y-3">
            {c.messages.map((m, i) => <Bubble key={m.id} m={m} tz={tz} prev={c.messages[i - 1]} />)}
          </ol>
          <div ref={bottom} />
        </div>
        <Composer c={c} />
      </div>
      <SidePanel c={c} />
    </div>
  )
}

function ThreadHeader({ c }: { c: ConversationDetail }) {
  const act = useCrmMutation((path: string) => api(path, { method: 'POST' }))
  return (
    <div className="flex flex-wrap items-center gap-3 border-b bg-background px-3 py-2.5 sm:px-5">
      <Link to="/app/inbox" className="inline-flex size-8 items-center justify-center rounded-md hover:bg-subtle md:hidden" aria-label="Back to inbox"><ArrowLeft className="size-4" /></Link>
      <ContactAvatar name={c.contact.name} id={c.contact.id} className="size-8" />
      <div className="min-w-0 flex-1">
        <Link to={`/app/contacts/${c.contact.id}`} className="block truncate text-sm font-semibold hover:underline">{c.contact.name || c.contact.phone_display || 'Visitor'}</Link>
        <div className="flex items-center gap-2"><ChannelBadge channel={c.channel} /><span className={cn('rounded-full px-1.5 py-px text-[10px] font-medium', STATUS_META[c.status].cls)}>{STATUS_META[c.status].label}</span></div>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {c.status === 'human_active' ? (
          <Button size="sm" variant="outline" onClick={() => act.mutate(`/api/conversations/${c.id}/handback`)}><Bot />Hand back to AI</Button>
        ) : c.status !== 'closed' && (
          <Button size="sm" variant="outline" onClick={() => act.mutate(`/api/conversations/${c.id}/takeover`)}><Hand />Take over</Button>
        )}
        {c.status !== 'closed'
          ? <Button size="sm" variant="ghost" onClick={() => act.mutate(`/api/conversations/${c.id}/close`)}><CheckCircle2 />Close</Button>
          : <Button size="sm" variant="ghost" onClick={() => act.mutate(`/api/conversations/${c.id}/handback`)}><RotateCcw />Reopen</Button>}
      </div>
    </div>
  )
}

const DELIVERY_NOTE: Partial<Record<NonNullable<Message['delivery']>, string>> = {
  dryrun: 'Test mode: not actually sent',
  not_permitted: 'Not sent: the platform’s 24-hour reply window had closed',
  failed: 'Couldn’t be sent',
}

function Bubble({ m, tz, prev }: { m: Message; tz: string; prev?: Message }) {
  const mine = m.direction === 'out'
  const showWho = !prev || prev.author !== m.author
  if (m.author === 'system') {
    return <li className="text-center text-xs text-muted-foreground">{m.body}</li>
  }
  return (
    <li className={cn('flex flex-col', mine ? 'items-end' : 'items-start')}>
      {showWho && (
        <span className="mb-1 flex items-center gap-1 px-1 text-[11px] text-muted-foreground">
          {m.author === 'ai' ? <><Bot className="size-3" />AI assistant</> : m.author === 'staff' ? <><UserRound className="size-3" />You</> : 'Customer'}
        </span>
      )}
      <div title={fullTime(m.at, tz)}
        className={cn('max-w-[85%] whitespace-pre-wrap rounded-2xl px-3.5 py-2 text-sm shadow-xs sm:max-w-[75%]',
          !mine && 'rounded-bl-md bg-background ring-1 ring-border',
          m.author === 'ai' && 'rounded-br-md bg-brand-soft text-foreground dark:bg-brand/20',
          m.author === 'staff' && 'rounded-br-md bg-brand text-brand-foreground')}>
        {m.body}
      </div>
      <span className="mt-0.5 px-1 text-[10px] text-muted-foreground">
        {localTime(m.at, tz)}{m.delivery && DELIVERY_NOTE[m.delivery] ? ` · ${DELIVERY_NOTE[m.delivery]}` : ''}
      </span>
    </li>
  )
}

function Composer({ c }: { c: ConversationDetail }) {
  const [text, setText] = useState('')
  const send = useCrmMutation((body: string) => api(`/api/conversations/${c.id}/reply`, { method: 'POST', json: { text: body } }),
    { onSuccess: () => setText('') })
  const submit = (e: FormEvent) => { e.preventDefault(); if (text.trim()) send.mutate(text.trim()) }
  return (
    <form onSubmit={submit} className="border-t bg-background p-3 sm:px-5">
      {!c.can_reply_free && (
        <p className="mb-2 rounded-md bg-st-awaiting-soft px-3 py-1.5 text-xs text-st-awaiting">
          The platform only allows replies within 24 hours of the customer’s last message. Call or text them instead{c.contact.phone_display ? ` on ${c.contact.phone_display}` : ''}.
        </p>
      )}
      <div className="flex items-end gap-2">
        <Textarea value={text} onChange={e => setText(e.target.value)} rows={2} className="min-h-0 resize-none"
          placeholder={c.status === 'human_active' ? 'Write a reply…' : 'Write a reply (the AI will stop replying while you handle it)…'}
          aria-label="Reply" onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) submit(e) }} />
        <Button type="submit" size="icon-lg" disabled={!text.trim() || send.isPending} aria-label="Send reply">
          {send.isPending ? <Loader2 className="animate-spin" /> : <Send />}
        </Button>
      </div>
    </form>
  )
}

function SidePanel({ c }: { c: ConversationDetail }) {
  const [booking, setBooking] = useState(false)
  const summarise = useCrmMutation(() => api(`/api/conversations/${c.id}/summarise`, { method: 'POST' }), { success: 'Summary updated' })
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'
  const r = c.report
  return (
    <aside className="hidden w-80 shrink-0 space-y-4 overflow-y-auto border-l bg-background p-4 xl:block">
      <div>
        <p className="text-xs font-medium text-muted-foreground">Customer</p>
        <Link to={`/app/contacts/${c.contact.id}`} className="mt-1 block font-medium hover:underline">{c.contact.name || 'Visitor'}</Link>
        {c.contact.phone_display && <p className="text-sm text-muted-foreground">{c.contact.phone_display}</p>}
        <div className="mt-2 flex flex-wrap items-center gap-2"><StageBadge stage={c.contact.stage} /><ClassificationBadge value={c.contact.classification} /></div>
      </div>
      <div className="rounded-lg border p-3">
        <div className="flex items-center justify-between">
          <p className="flex items-center gap-1.5 text-xs font-semibold"><Sparkles className="size-3.5 text-brand" />AI summary</p>
          <Button size="xs" variant="ghost" onClick={() => summarise.mutate()} disabled={summarise.isPending}>{summarise.isPending ? <Loader2 className="animate-spin" /> : 'Refresh'}</Button>
        </div>
        {r ? (
          <div className="mt-2 space-y-2 text-sm">
            <p>{r.summary}</p>
            {r.key_details.length > 0 && <ul className="list-disc space-y-0.5 pl-4 text-xs text-muted-foreground">{r.key_details.map(d => <li key={d}>{d}</li>)}</ul>}
            <p className="text-xs"><span className="font-medium">Next: </span>{r.recommended_next_action}</p>
          </div>
        ) : <p className="mt-2 text-xs text-muted-foreground">Written automatically when the AI books someone or hands over.</p>}
      </div>
      <div>
        <div className="flex items-center justify-between"><p className="text-xs font-medium text-muted-foreground">Upcoming bookings</p>
          <Button size="xs" variant="outline" onClick={() => setBooking(true)}><CalendarPlus />Book</Button></div>
        {c.upcoming_bookings.length === 0 ? <p className="mt-1 text-sm text-muted-foreground">None</p> : (
          <ul className="mt-1 space-y-1 text-sm">{c.upcoming_bookings.map(b => <li key={b.id}>{fullTime(b.starts_at, tz)}</li>)}</ul>
        )}
      </div>
      {c.cost_usd > 0 && <p className="text-[11px] text-muted-foreground">AI cost for this conversation: US${c.cost_usd.toFixed(3)}</p>}
      <BookingDialog open={booking} onOpenChange={setBooking} contact={{ id: c.contact.id, name: c.contact.name, phone_display: c.contact.phone_display }} />
    </aside>
  )
}
