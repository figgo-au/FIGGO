import { useEffect, useRef, useState, type FormEvent } from 'react'
import { LoaderCircle, MessageCircle, RotateCcw, Send } from 'lucide-react'
import { Loading, Notice, Panel } from '@/components/app/page'
import { textareaClass } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import { brand } from '@/config/brand'
import { api } from '@/lib/api'
import { cn } from '@/lib/utils'

// On a product's page: a conversation with FIGGO's assistant about this product. It asks
// what the owner wants, then saves the pictures and reel to make as the product's plan (the
// same choices as the Add product steps), shown in the "Pictures and reel" panel above.
// It never makes or posts anything itself: the owner does, with "Make them".
//   GET  /api/products/{id}/agent             the latest conversation
//   POST /api/products/{id}/agent/messages    a message, and the reply

type Message = { role: 'user' | 'assistant'; text: string }
type Chat = { session_id: string | null; messages: Message[]; configured: boolean }
type Load = { kind: 'loading' } | { kind: 'failed'; message: string } | { kind: 'ready'; chat: Chat }

const MAX_TEXT = 2000
const message = (error: unknown) => error instanceof Error ? error.message : 'Something went wrong.'

export function AgentChatPanel({ productId, onPlanChanged }: { productId: string; onPlanChanged: () => void }) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    api<Chat>(`/api/products/${productId}/agent`, { signal: controller.signal })
      .then(chat => setLoad({ kind: 'ready', chat }))
      .catch((e: unknown) => { if (!controller.signal.aborted) setLoad({ kind: 'failed', message: message(e) }) })
    return () => controller.abort()
  }, [productId, attempt])

  const count = load.kind === 'ready' ? load.chat.messages.length : 0
  useEffect(() => { if (count) end.current?.scrollIntoView({ block: 'nearest' }) }, [count, sending])

  const title = `Plan with ${brand.name}`
  if (load.kind === 'loading') return <Panel title={title} id="assistant"><Loading label="Loading your conversation…" /></Panel>
  if (load.kind === 'failed') {
    return (
      <Panel title={title} id="assistant">
        <Notice onRetry={() => { setLoad({ kind: 'loading' }); setAttempt(a => a + 1) }}>{load.message}</Notice>
      </Panel>
    )
  }
  const { chat } = load
  if (!chat.configured) return null              // not set up on this server: no panel

  const send = (event: FormEvent) => {
    event.preventDefault()
    const said = text.trim()
    if (!said || sending) return
    setSending(true)
    setError(null)
    // The owner's message shows at once; it's taken back if the turn fails, so they can resend.
    setLoad({ kind: 'ready', chat: { ...chat, messages: [...chat.messages, { role: 'user', text: said }] } })
    setText('')
    api<{ session_id: string; reply: string; plan_changed: boolean }>(`/api/products/${productId}/agent/messages`,
      { method: 'POST', json: { text: said, session_id: chat.session_id } })
      .then(answer => {
        setLoad({ kind: 'ready', chat: { ...chat, session_id: answer.session_id,
          messages: [...chat.messages, { role: 'user', text: said }, { role: 'assistant', text: answer.reply }] } })
        if (answer.plan_changed) onPlanChanged()
      })
      .catch((e: unknown) => {
        setLoad({ kind: 'ready', chat })
        setText(said)
        setError(message(e))
      })
      .finally(() => setSending(false))
  }

  const startAgain = () => {
    setLoad({ kind: 'ready', chat: { ...chat, session_id: null, messages: [] } })
    setError(null)
  }

  return (
    <Panel title={title} id="assistant"
      description="Tell the assistant what you want this product’s pictures and reel for. It plans them with you and saves the plan above. Nothing is made until you press “Make them”."
      actions={chat.messages.length > 0 && (
        <Button type="button" variant="ghost" size="sm" onClick={startAgain} disabled={sending}>
          <RotateCcw aria-hidden="true" />Start again
        </Button>
      )}>
      <div className="space-y-4">
        {chat.messages.length > 0 && (
          <ol aria-label="Conversation" className="max-h-[28rem] space-y-3 overflow-y-auto rounded-2xl bg-background p-3 sm:p-4">
            {chat.messages.map((m, i) => (
              <li key={i} className={cn('flex', m.role === 'user' ? 'justify-end' : 'justify-start')}>
                <p className={cn('max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-line break-words',
                  m.role === 'user' ? 'bg-leaf-soft' : 'bg-card shadow-soft')}>
                  <span className="sr-only">{m.role === 'user' ? 'You: ' : 'Assistant: '}</span>{m.text}
                </p>
              </li>
            ))}
            {sending && (
              <li className="flex justify-start">
                <p role="status" className="flex items-center gap-2 rounded-2xl bg-card px-4 py-2.5 text-sm text-muted-foreground shadow-soft">
                  <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />Thinking…
                </p>
              </li>
            )}
            <div ref={end} />
          </ol>
        )}
        {chat.messages.length === 0 && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <MessageCircle className="size-4" aria-hidden="true" />For example: “I want to push this for Christmas on Instagram.”
          </p>
        )}
        {error && <Notice>{error}</Notice>}
        <form onSubmit={send} className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <label htmlFor="assistant-message" className="sr-only">Your message</label>
          <textarea id="assistant-message" value={text} maxLength={MAX_TEXT} rows={2}
            onChange={e => setText(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) send(e) }}
            placeholder="Write to the assistant…" className={cn(textareaClass, 'min-h-16 flex-1')} />
          <Button type="submit" disabled={sending || !text.trim()}>
            {sending ? <><LoaderCircle className="animate-spin" aria-hidden="true" />Sending…</> : <><Send aria-hidden="true" />Send</>}
          </Button>
        </form>
      </div>
    </Panel>
  )
}
