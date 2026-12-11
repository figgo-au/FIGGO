import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode, type Ref } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowUp, CalendarDays, ChevronRight, Gift, KeyRound, LoaderCircle, Megaphone, Plus, Sparkles,
  Tag, Ticket, Users, type LucideIcon,
} from 'lucide-react'
import { IconTile, Loading, Notice } from '@/components/app/page'
import { useBusiness } from '@/components/app/useBusiness'
import { ChoicePicker, type PickItem } from '@/components/campaign/ChoicePicker'
import { PlanView } from '@/components/campaign/PlanView'
import { QuestionCard } from '@/components/campaign/QuestionCard'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { Button } from '@/components/ui/button'
import { Pill } from '@/components/ui/pill'
import { brand } from '@/config/brand'
import { ApiError, api } from '@/lib/api'
import { CATEGORIES } from '@/lib/businessSetup'
import { campaignIdeas, type CampaignIdea, type IdeaKind } from '@/lib/campaignIdeas'
import {
  MAX_MESSAGE, PLATFORMS, PLATFORM_NAMES, dayLabel, getCampaign, listCampaigns, listingsLabel,
  platformsLabel, sendMessage, setChoices, startCampaign, summaryLine, uploadCampaignPhoto,
  type CampaignListed, type CampaignView, type ChatMessage, type Platform,
} from '@/lib/campaigns'
import type { Connection } from '@/lib/connections'
import { photoUrl, type Product } from '@/lib/products'
import { cn } from '@/lib/utils'

// Campaigns (/campaigns and /campaigns/:id, 11 Dec 2026): the owner says what's on their
// mind and plans a campaign with FIGGO in a chat that fills the screen.
//   - Above the message box, two dropdowns: where to post (the linked accounts, ticked by
//     default) and which listings FIGGO may use (all, by default).
//   - FIGGO's questions arrive as cards answered with a tap (QuestionCard), not as text.
//   - While FIGGO works, the screen shows what it's doing ("Planning your campaign…") and
//     its words as they're written (the answer streams: lib/campaigns.ts, sendMessage).
//   - The saved plan shows day by day in the chat (PlanView). Nothing is made or posted
//     here yet: making the pictures and reels, and scheduling, are the next steps.

const ICON: Record<IdeaKind, LucideIcon> = {
  new: Sparkles, rent: KeyRound, season: Gift, offer: Ticket, busy: CalendarDays, story: Users,
}

const failed = (e: unknown) => e instanceof ApiError ? e.message
  : `Couldn’t reach ${brand.name}. Check your internet connection and try again.`

// A first message typed on /campaigns is sent once the new campaign's page opens. Kept by
// the navigation's key, so it's sent exactly once (React runs effects twice in development).
const firstSent = new Set<string>()

type Live = { status: string; text: string }

export function CampaignsPage() {
  const { id } = useParams()
  const business = useBusiness()
  const navigate = useNavigate()
  const location = useLocation()
  const [listings, setListings] = useState<Product[] | null>(null)
  const [linked, setLinked] = useState<Record<Platform, Connection> | null>(null)
  const [view, setView] = useState<CampaignView | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [platforms, setPlatforms] = useState<Platform[] | null>(null)
  const [productIds, setProductIds] = useState<string[] | null>(null)
  const [text, setText] = useState('')
  const [live, setLive] = useState<Live | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)
  const box = useRef<HTMLTextAreaElement>(null)
  const end = useRef<HTMLDivElement>(null)
  // A first message typed on /campaigns, before this campaign existed: sent once it loads.
  const first = useRef({ text: (location.state as { first?: string } | null)?.first ?? '', key: location.key })

  // The listings and linked accounts, for the two dropdowns.
  useEffect(() => {
    const controller = new AbortController()
    api<{ products: Product[] }>('/api/products', { signal: controller.signal })
      .then(r => setListings(r.products)).catch(() => { if (!controller.signal.aborted) setListings([]) })
    Promise.all(PLATFORMS.map(p => api<Connection>(`/api/connections/${p}`, { signal: controller.signal })))
      .then(found => setLinked({ instagram: found[0], facebook: found[1] }))
      .catch(() => undefined)
    return () => controller.abort()
  }, [])


  // A new campaign: the linked accounts are ticked; with none linked yet, both (FIGGO can
  // plan before they're linked).
  const linkedPlatforms = linked ? PLATFORMS.filter(p => linked[p].status === 'connected') : null
  const chosenPlatforms = platforms ?? (linkedPlatforms?.length ? linkedPlatforms : PLATFORMS)

  const run = useCallback((campaignId: string, said: string) => {
    setMessages(m => [...m, { role: 'user', text: said }])
    setLive({ status: 'Reading your message…', text: '' })
    setError(null)
    let finished = false
    sendMessage(campaignId, said, event => {
      if (event.type === 'status') setLive(l => l && { ...l, status: event.text })
      else if (event.type === 'text') setLive(l => l && { ...l, text: l.text + event.text })
      else if (event.type === 'done') {
        finished = true
        setView({ campaign: event.campaign, messages: event.messages, configured: event.configured })
        setMessages(event.messages)
        setLive(null)
      } else if (event.type === 'error') {
        finished = true
        setError(event.message)
        setMessages(m => m.slice(0, -1))
        setText(t => t || said)
        setLive(null)
      }
    }).catch((e: unknown) => {
      finished = true
      setError(failed(e))
      setMessages(m => m.slice(0, -1))
      setText(t => t || said)
      setLive(null)
    }).finally(() => {
      // The connection dropped before the end: load what was saved.
      if (!finished) { setLive(null); setAttempt(a => a + 1) }
    })
  }, [])

  // The campaign itself, when one is open.
  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    getCampaign(id, controller.signal)
      .then(found => {
        setView(found)
        setMessages(found.messages)
        setPlatforms(found.campaign.platforms)
        setProductIds(found.campaign.product_ids)
        setLoadError(null)
        const { text: firstText, key } = first.current
        if (firstText && !firstSent.has(key) && !found.messages.length) {
          firstSent.add(key)
          run(id, firstText)
        }
      })
      .catch((e: unknown) => { if (!controller.signal.aborted) setLoadError(failed(e)) })
    return () => controller.abort()
  }, [id, attempt, run])

  useEffect(() => { if (messages.length) end.current?.scrollIntoView({ block: 'end' }) }, [messages.length, live?.status])

  async function send(said: string) {
    const clean = said.trim()
    if (!clean || live || starting) return
    if (!id) {
      setStarting(true)
      setError(null)
      try {
        const created = await startCampaign(chosenPlatforms, productIds)
        navigate(`/campaigns/${created.campaign.id}`, { state: { first: clean } })
      } catch (e) {
        setError(failed(e))
        setStarting(false)
      }
      return
    }
    setText('')
    run(id, clean)
  }

  function choosePlatforms(next: string[]) {
    const chosen = PLATFORMS.filter(p => next.includes(p))
    setPlatforms(chosen)
    if (id) setChoices(id, chosen, productIds).catch((e: unknown) => setError(failed(e)))
  }

  function chooseListings(next: string[]) {
    const all = listings ?? []
    const chosen = next.length >= all.length ? null : all.filter(l => next.includes(l.id)).map(l => l.id)
    setProductIds(chosen)
    if (id) setChoices(id, chosenPlatforms, chosen).catch((e: unknown) => setError(failed(e)))
  }

  const working = live !== null || starting
  const configured = view?.configured ?? true
  const listingNames = Object.fromEntries((listings ?? []).map(l => [l.id, l.name]))
  const chosenListings = (listings ?? []).filter(l => productIds === null || productIds.includes(l.id))

  const platformItems: PickItem[] = PLATFORMS.map(p => ({
    id: p, label: PLATFORM_NAMES[p],
    detail: linked ? (linked[p].status === 'connected' ? `Linked${linked[p].handle ? `: ${linked[p].handle}` : ''}` : 'Not linked yet') : undefined,
    media: <PlatformIcon platform={p} className="size-6" />,
  }))
  const listingItems: PickItem[] = (listings ?? []).map(l => ({
    id: l.id, label: l.name, detail: l.price_text || l.category,
    media: l.photos?.[0]
      ? <img src={photoUrl(l.id, l.photos[0].id)} alt="" className="size-8 shrink-0 rounded-md object-cover" />
      : <span className="grid size-8 shrink-0 place-items-center rounded-md bg-muted"><Tag className="size-3.5 text-muted-foreground" aria-hidden="true" /></span>,
  }))

  const pickers = (
    <>
      <ChoicePicker icon={Megaphone} title="Post to" label={platformsLabel(chosenPlatforms)} items={platformItems}
        chosen={chosenPlatforms} onChange={choosePlatforms} disabled={working}
        footer={linkedPlatforms && linkedPlatforms.length < PLATFORMS.length
          ? <>FIGGO can plan before you link. <Link to="/settings/connections" className="font-medium text-primary underline-offset-4 hover:underline">Link an account</Link></> : undefined} />
      <ChoicePicker icon={Tag} title="Listings FIGGO may use" label={listingsLabel(productIds, listings?.length ?? 0)}
        items={listingItems} chosen={productIds ?? (listings ?? []).map(l => l.id)} onChange={chooseListings} disabled={working}
        empty={<>No listings yet. <Link to="/listings/new" className="font-medium text-primary underline-offset-4 hover:underline">Add one</Link> so FIGGO can show it.</>}
        footer={listings?.length ? 'FIGGO picks the ones that fit from these.' : undefined} />
    </>
  )

  const composer = (
    <Composer value={text} onChange={setText} onSend={e => { e?.preventDefault(); void send(text) }} busy={working}
      disabled={!configured} inputRef={box} pickers={pickers}
      placeholder={messages.length ? `Reply to ${brand.name}…` : `Tell ${brand.name} what you want to promote…`} />
  )

  // --- A new campaign: the welcome screen ---------------------------------------------------
  if (!id) {
    return (
      <Frame>
        <div className="flex flex-1 flex-col justify-center py-8">
          <div className="text-center">
            <IconTile icon={Sparkles} className="mx-auto size-12 [&_svg]:size-6" />
            <h1 className="mt-5 text-2xl leading-tight font-bold text-balance sm:text-[32px]">
              What’s on your mind <span className="text-leaf-ink">today</span>?
            </h1>
            <p className="mx-auto mt-2 max-w-xl leading-relaxed text-muted-foreground">
              Tell {brand.name} what you want to promote for {business.name}. It asks what it needs, then plans
              the days, the pictures and reels, and every caption, for you to check.
            </p>
          </div>
          {error && <Notice className="mt-6">{error}</Notice>}
          <div className="mt-8">{composer}</div>
          <Ideas category={business.category} onChoose={idea => { setText(idea.prompt); box.current?.focus() }} />
          <RecentCampaigns />
        </div>
      </Frame>
    )
  }

  // --- An open campaign ----------------------------------------------------------------------
  if (loadError && !view) {
    return <Frame><Notice className="mt-6" onRetry={() => { setLoadError(null); setAttempt(a => a + 1) }}>{loadError}</Notice></Frame>
  }
  if (!view) return <Frame><Loading className="mt-6" label="Opening your campaign…" /></Frame>

  const lastPlan = messages.map(m => m.role).lastIndexOf('plan')
  const campaign = view.campaign
  return (
    <Frame title={campaign.title || 'New campaign'} summary={campaign.summary ? summaryLine(campaign.summary) : undefined}>
      <h1 className="sr-only">{campaign.title || 'New campaign'}</h1>
      <ol aria-label="Conversation" className="flex-1 space-y-5 py-6">
        {messages.map((m, i) => (
          <li key={i}>
            {m.role === 'user' && (
              <div className="flex justify-end">
                <p className="max-w-[85%] rounded-lg bg-leaf-soft px-4 py-2.5 leading-relaxed whitespace-pre-line break-words">
                  <span className="sr-only">You: </span>{m.text}
                </p>
              </div>
            )}
            {m.role === 'assistant' && <FromFiggo><p className="rounded-lg border bg-card px-4 py-2.5 leading-relaxed whitespace-pre-line break-words"><span className="sr-only">{brand.name}: </span>{m.text}</p></FromFiggo>}
            {m.role === 'questions' && (
              <FromFiggo wide>
                <QuestionCard intro={m.intro} questions={m.questions} answered={m.answered} disabled={working}
                  listings={chosenListings.map(l => ({ id: l.id, name: l.name }))}
                  onSend={answer => void send(answer)}
                  onPhoto={async (file, question) => { await uploadCampaignPhoto(campaign.id, file, question) }} />
              </FromFiggo>
            )}
            {m.role === 'plan' && (i === lastPlan && campaign.plan && campaign.summary
              ? <FromFiggo wide><PlanView plan={campaign.plan} summary={campaign.summary} listingNames={listingNames} /></FromFiggo>
              : <p className="text-center text-xs text-muted-foreground">An earlier version of the plan: the latest is below.</p>)}
          </li>
        ))}
        {live && (
          <li>
            <FromFiggo>
              <div className="rounded-lg border bg-card px-4 py-2.5">
                <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
                  <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />{live.status}
                </p>
                {live.text && <p className="mt-2 leading-relaxed whitespace-pre-line break-words">{live.text}</p>}
              </div>
            </FromFiggo>
          </li>
        )}
        {!messages.length && !live && (
          <li className="text-center text-sm text-muted-foreground">Say what you’d like to promote, and {brand.name} takes it from there.</li>
        )}
      </ol>
      {/* In reach while a long conversation scrolls: above the tab bar on phones and tablets,
          at the bottom of the window on desktops. */}
      <div className="sticky bottom-[calc(5.5rem+env(safe-area-inset-bottom))] z-10 bg-background pt-2 pb-2 lg:bottom-0 lg:pb-6">
        {error && <Notice className="mb-3">{error}</Notice>}
        {!configured && <Notice tone="attention" className="mb-3">The planner isn’t set up on this server yet.</Notice>}
        {composer}
        <p className="mt-2 text-center text-xs text-muted-foreground">{brand.name} shows you every post before anything is made or posted.</p>
      </div>
      <div ref={end} />
    </Frame>
  )
}

// The screen's column, full height below the frame's bars, with its top line.
function Frame({ title, summary, children }: { title?: string; summary?: string; children: ReactNode }) {
  return (
    <div className="mx-auto flex min-h-[calc(100dvh-13rem)] max-w-3xl flex-col lg:min-h-[calc(100dvh-5rem)]">
      <div className="flex min-h-9 flex-wrap items-center justify-between gap-3">
        <p className="flex min-w-0 items-center gap-1.5 text-sm font-medium text-muted-foreground">
          <Link to="/campaigns" className="rounded-sm hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">Campaigns</Link>
          {title && <><ChevronRight className="size-3.5 shrink-0" aria-hidden="true" /><span className="truncate text-foreground">{title}</span></>}
          {summary && <Pill className="ml-1">{summary}</Pill>}
        </p>
        {title && (
          <Link to="/campaigns" className="inline-flex h-8 items-center gap-1.5 rounded-md px-2.5 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring">
            <Plus className="size-4" aria-hidden="true" />New campaign
          </Link>
        )}
      </div>
      {children}
    </div>
  )
}

function FromFiggo({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  return (
    <div className="flex items-start gap-3">
      <IconTile icon={Sparkles} className="size-8 [&_svg]:size-4" />
      <div className={cn('min-w-0', wide ? 'flex-1' : 'max-w-[85%]')}>{children}</div>
    </div>
  )
}

// The message box: the text, the two dropdowns and the send button. Enter sends; Shift +
// Enter starts a new line.
function Composer({ value, onChange, onSend, busy, disabled, inputRef, placeholder, pickers }: {
  value: string; onChange: (text: string) => void; onSend: (event?: FormEvent) => void
  busy: boolean; disabled: boolean; inputRef: Ref<HTMLTextAreaElement>; placeholder: string; pickers: ReactNode
}) {
  return (
    <form onSubmit={onSend}
      className="rounded-lg border border-input bg-card p-2 transition-colors focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/20">
      <label htmlFor="campaign-message" className="sr-only">Your message</label>
      <textarea id="campaign-message" ref={inputRef} rows={3} maxLength={MAX_MESSAGE} value={value} disabled={disabled}
        onChange={e => onChange(e.target.value)}
        onKeyDown={e => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); onSend() }
        }}
        placeholder={placeholder}
        className="block max-h-60 min-h-20 w-full resize-none bg-transparent px-2 py-1.5 text-base leading-relaxed outline-none placeholder:text-muted-foreground disabled:opacity-60 sm:text-sm" />
      <div className="flex flex-wrap items-center gap-2 px-1 pt-1">
        {pickers}
        <Button type="submit" size="sm" className="ml-auto" disabled={busy || disabled || !value.trim()}>
          {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <ArrowUp aria-hidden="true" />}Send
        </Button>
      </div>
    </form>
  )
}

function Ideas({ category, onChoose }: { category: string; onChoose: (idea: CampaignIdea) => void }) {
  const kind = CATEGORIES.find(c => c.value === category)
  const ideas = campaignIdeas(kind?.value ?? 'other')
  return (
    <section aria-labelledby="ideas-heading" className="mt-8">
      <h2 id="ideas-heading" className="text-sm font-medium text-muted-foreground">Ideas for {kind?.label ?? 'your business'}</h2>
      <ul className="mt-3 grid gap-3 sm:grid-cols-2">
        {ideas.map(idea => {
          const Icon = ICON[idea.kind]
          return (
            <li key={idea.title}>
              <button type="button" onClick={() => onChoose(idea)}
                className="flex h-full w-full items-start gap-3 rounded-lg border bg-card p-4 text-left transition-colors hover:border-primary/40 hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
                <IconTile icon={Icon} className="size-9 [&_svg]:size-4" />
                <span className="min-w-0">
                  <span className="block text-sm font-semibold">{idea.title}</span>
                  <span className="mt-0.5 block text-sm leading-relaxed text-muted-foreground">{idea.prompt}</span>
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function RecentCampaigns() {
  const [found, setFound] = useState<CampaignListed[] | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    listCampaigns(controller.signal).then(r => setFound(r.campaigns)).catch(() => setFound([]))
    return () => controller.abort()
  }, [])
  const shown = (found ?? []).filter(c => c.title || c.status !== 'planning').slice(0, 6)
  if (!shown.length) return null
  return (
    <section aria-labelledby="recent-heading" className="mt-8">
      <h2 id="recent-heading" className="text-sm font-medium text-muted-foreground">Your campaigns</h2>
      <ul className="mt-3 divide-y rounded-lg border bg-card">
        {shown.map(c => (
          <li key={c.id}>
            <Link to={`/campaigns/${c.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ring">
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-semibold">{c.title || 'Untitled campaign'}</span>
                <span className="block text-xs text-muted-foreground">
                  {c.start_date ? `${dayLabel(c.start_date)} · ${c.days} ${c.days === 1 ? 'day' : 'days'}` : 'Still planning'}
                </span>
              </span>
              <Pill tone={c.status === 'planned' ? 'good' : 'neutral'}>{c.status === 'planned' ? 'Planned' : 'Planning'}</Pill>
              <ChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
