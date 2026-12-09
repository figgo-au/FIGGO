import { useEffect, useRef, useState, type FormEvent, type Ref } from 'react'
import {
  ArrowUp, CalendarDays, Gift, KeyRound, LoaderCircle, RotateCcw, Sparkles, Ticket, Users,
  type LucideIcon,
} from 'lucide-react'
import { IconTile } from '@/components/app/page'
import { useBusiness } from '@/components/app/useBusiness'
import { Button } from '@/components/ui/button'
import { Pill } from '@/components/ui/pill'
import { brand } from '@/config/brand'
import { CATEGORIES } from '@/lib/businessSetup'
import { PREVIEW_REPLY, campaignIdeas, type CampaignIdea, type IdeaKind } from '@/lib/campaignIdeas'
import { cn } from '@/lib/utils'

// Campaigns (/campaigns, 9 Dec 2026): the owner tells FIGGO what's on their mind, and plans a
// campaign with it in a chat that fills the screen. Four ideas for their kind of business
// (lib/campaignIdeas.ts) fill the message box when tapped.
//
// A PREVIEW, front end only, to show the team the screen: nothing is sent to the server.
// Whatever the owner writes, the assistant says it's a preview and what the finished screen
// will do (PREVIEW_REPLY). The planning itself is the next piece of work.

type Message = { role: 'user' | 'assistant'; text: string }

const MAX_TEXT = 2000
// How long the preview "thinks" before it answers, so the working state can be seen.
const THINK_MS = 900

const ICON: Record<IdeaKind, LucideIcon> = {
  new: Sparkles, rent: KeyRound, season: Gift, offer: Ticket, busy: CalendarDays, story: Users,
}

export function CampaignsPage() {
  const business = useBusiness()
  const ideas = campaignIdeas(business.category)
  const kind = CATEGORIES.find(c => c.value === business.category)?.label ?? 'your business'
  const [messages, setMessages] = useState<Message[]>([])
  const [text, setText] = useState('')
  const [thinking, setThinking] = useState(false)
  const box = useRef<HTMLTextAreaElement>(null)
  const end = useRef<HTMLDivElement>(null)

  // The preview's answer, a moment after each message. Leaving the screen cancels it.
  useEffect(() => {
    if (!thinking) return
    const timer = window.setTimeout(() => {
      setMessages(said => [...said, { role: 'assistant', text: PREVIEW_REPLY }])
      setThinking(false)
    }, THINK_MS)
    return () => window.clearTimeout(timer)
  }, [thinking])

  // Keep the newest message and the message box in view.
  useEffect(() => { if (messages.length) end.current?.scrollIntoView({ block: 'nearest' }) }, [messages.length, thinking])

  const send = (event?: FormEvent) => {
    event?.preventDefault()
    const said = text.trim()
    if (!said || thinking) return
    setMessages(m => [...m, { role: 'user', text: said }])
    setText('')
    setThinking(true)
  }

  const choose = (idea: CampaignIdea) => {
    setText(idea.prompt)
    box.current?.focus()
  }

  const startAgain = () => {
    setMessages([])
    setThinking(false)
    setText('')
  }

  const started = messages.length > 0
  const composer = (
    <Composer value={text} onChange={setText} onSend={send} busy={thinking} inputRef={box}
      placeholder={started ? 'Reply to FIGGO…' : 'Tell FIGGO what you want to promote…'} />
  )

  return (
    // Fills the screen below the frame's bars, so the message box sits at the bottom.
    <div className="mx-auto flex min-h-[calc(100dvh-13rem)] max-w-3xl flex-col lg:min-h-[calc(100dvh-5rem)]">
      <div className="flex min-h-9 items-center justify-between gap-3">
        <p className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
          Campaigns<Pill tone="attention">Preview</Pill>
        </p>
        {started && (
          <Button type="button" variant="ghost" size="sm" onClick={startAgain}>
            <RotateCcw aria-hidden="true" />New campaign
          </Button>
        )}
      </div>

      {!started ? (
        <div className="flex flex-1 flex-col justify-center py-8">
          <div className="text-center">
            <IconTile icon={Sparkles} className="mx-auto size-12 [&_svg]:size-6" />
            <h1 className="mt-5 text-2xl leading-tight font-bold text-balance sm:text-[32px]">
              What’s on your mind <span className="text-leaf-ink">today</span>?
            </h1>
            <p className="mx-auto mt-2 max-w-xl leading-relaxed text-muted-foreground">
              Tell {brand.name} what you want to promote for {business.name}. You’ll plan the campaign
              together: the posts, their pictures and when each one goes out.
            </p>
          </div>

          <div className="mt-8">{composer}</div>

          <section aria-labelledby="ideas-heading" className="mt-8">
            <h2 id="ideas-heading" className="text-sm font-medium text-muted-foreground">Ideas for {kind}</h2>
            <ul className="mt-3 grid gap-3 sm:grid-cols-2">
              {ideas.map(idea => (
                <li key={idea.title}>
                  <IdeaCard idea={idea} onChoose={() => choose(idea)} />
                </li>
              ))}
            </ul>
          </section>
        </div>
      ) : (
        <>
          <h1 className="sr-only">Campaign with {brand.name}</h1>
          <ol aria-label="Conversation" className="flex-1 space-y-5 py-6">
            {messages.map((m, i) => (
              <li key={i} className={cn('flex items-start gap-3', m.role === 'user' && 'justify-end')}>
                {m.role === 'assistant' && <IconTile icon={Sparkles} className="size-8 [&_svg]:size-4" />}
                <p className={cn('max-w-[85%] rounded-lg px-4 py-2.5 leading-relaxed whitespace-pre-line break-words',
                  m.role === 'user' ? 'bg-leaf-soft' : 'border bg-card')}>
                  <span className="sr-only">{m.role === 'user' ? 'You: ' : `${brand.name}: `}</span>{m.text}
                </p>
              </li>
            ))}
            {thinking && (
              <li className="flex items-start gap-3">
                <IconTile icon={Sparkles} className="size-8 [&_svg]:size-4" />
                <p role="status" className="flex items-center gap-2 rounded-lg border bg-card px-4 py-2.5 text-muted-foreground">
                  <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />Thinking…
                </p>
              </li>
            )}
          </ol>
          {/* Stays in reach while a long conversation scrolls: above the tab bar on phones
              and tablets, at the bottom of the window on desktops. */}
          <div className="sticky bottom-[calc(5.5rem+env(safe-area-inset-bottom))] bg-background pt-2 pb-2 lg:bottom-0 lg:pb-6">
            {composer}
            <p className="mt-2 text-center text-xs text-muted-foreground">
              {brand.name} shows you every post before it goes out.
            </p>
          </div>
        </>
      )}
      <div ref={end} />
    </div>
  )
}

// The message box: a card holding the text and the send button. Enter sends; Shift + Enter
// starts a new line.
function Composer({ value, onChange, onSend, busy, inputRef, placeholder }: {
  value: string; onChange: (text: string) => void; onSend: (event?: FormEvent) => void
  busy: boolean; inputRef: Ref<HTMLTextAreaElement>; placeholder: string
}) {
  return (
    <form onSubmit={onSend}
      className="rounded-lg border border-input bg-card p-2 transition-colors focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/20">
      <label htmlFor="campaign-message" className="sr-only">Your message</label>
      <textarea id="campaign-message" ref={inputRef} rows={3} maxLength={MAX_TEXT} value={value}
        onChange={e => onChange(e.target.value)}
        onKeyDown={e => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); onSend() }
        }}
        placeholder={placeholder}
        className="block max-h-60 min-h-20 w-full resize-none bg-transparent px-2 py-1.5 text-base leading-relaxed outline-none placeholder:text-muted-foreground sm:text-sm" />
      <div className="flex items-center justify-between gap-3 px-1 pt-1">
        <p className="hidden text-xs text-muted-foreground sm:block">Enter to send, Shift + Enter for a new line</p>
        <Button type="submit" size="sm" className="ml-auto" disabled={busy || !value.trim()}>
          {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <ArrowUp aria-hidden="true" />}Send
        </Button>
      </div>
    </form>
  )
}

// One idea: its icon, a short title and the words it puts in the message box.
function IdeaCard({ idea, onChoose }: { idea: CampaignIdea; onChoose: () => void }) {
  return (
    <button type="button" onClick={onChoose}
      className="flex h-full w-full items-start gap-3 rounded-lg border bg-card p-4 text-left transition-colors hover:border-primary/40 hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
      <IconTile icon={ICON[idea.kind]} className="size-9 [&_svg]:size-4" />
      <span className="min-w-0">
        <span className="block text-sm font-semibold">{idea.title}</span>
        <span className="mt-0.5 block text-sm leading-relaxed text-muted-foreground">{idea.prompt}</span>
      </span>
    </button>
  )
}
