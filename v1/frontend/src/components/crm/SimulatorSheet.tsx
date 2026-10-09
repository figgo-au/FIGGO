import { useState, type FormEvent } from 'react'
import { Bot, Loader2, Send } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { api } from '@/lib/api'
import { useCrmMutation } from '@/lib/crm/api'
import type { Channel, ConversationDetail } from '@/lib/crm/types'
import { cn } from '@/lib/utils'
import { ChannelBadge } from './common'

// "Test as a customer": message your own AI front desk the way a customer would on
// Instagram, WhatsApp or your website, and watch it answer, book and hand over. The thread
// is marked as a test and nothing is ever sent outside the app.

const CHANNELS: [Channel, string][] = [['instagram_dm', 'Instagram'], ['whatsapp', 'WhatsApp'], ['facebook_dm', 'Facebook'], ['web_chat', 'Website chat']]

export function SimulatorSheet({ open, onOpenChange, onOpenThread }: { open: boolean; onOpenChange: (v: boolean) => void; onOpenThread: (id: string) => void }) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="flex w-full flex-col gap-0 p-0 data-[side=right]:sm:max-w-md">
        <SheetHeader className="border-b p-4">
          <SheetTitle>Test as a customer</SheetTitle>
          <SheetDescription>Message your front desk like a customer would. It’s marked as a test, and nothing is sent anywhere.</SheetDescription>
        </SheetHeader>
        <Simulator onOpenThread={onOpenThread} />
      </SheetContent>
    </Sheet>
  )
}

function Simulator({ onOpenThread }: { onOpenThread: (id: string) => void }) {
  const [channel, setChannel] = useState<Channel>('instagram_dm')
  const [name, setName] = useState('Jess')
  const [text, setText] = useState('')
  const [thread, setThread] = useState<ConversationDetail | null>(null)
  const send = useCrmMutation((body: { text: string }) => api<ConversationDetail>('/api/simulator/messages', {
    method: 'POST', json: { text: body.text, channel, name, conversation_id: thread?.id ?? null },
  }), { onSuccess: t => { setThread(t); setText('') } })
  const submit = (e: FormEvent) => { e.preventDefault(); if (text.trim() && !send.isPending) send.mutate({ text: text.trim() }) }
  const ideas = ['Hi, are you open Saturday?', 'How much do you charge?', 'Can I book something for next week?', 'I want to talk to a real person']

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {!thread && (
        <div className="space-y-3 border-b p-4">
          <div role="radiogroup" aria-label="Channel" className="grid grid-cols-2 gap-1.5">
            {CHANNELS.map(([c, label]) => (
              <button key={c} role="radio" aria-checked={channel === c} onClick={() => setChannel(c)}
                className={cn('rounded-lg border px-3 py-2 text-left text-sm transition-colors', channel === c ? 'border-brand bg-brand-soft dark:bg-brand/15' : 'hover:bg-subtle')}>
                <ChannelBadge channel={c} className="text-sm" /><span className="sr-only">{label}</span>
              </button>
            ))}
          </div>
          <label className="block space-y-1 text-xs text-muted-foreground">You’re writing as
            <Input value={name} onChange={e => setName(e.target.value)} className="h-8" />
          </label>
        </div>
      )}
      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto bg-subtle p-4">
        {!thread && (
          <div className="space-y-2">
            <p className="text-xs text-muted-foreground">Try one of these, or write your own:</p>
            {ideas.map(i => <button key={i} onClick={() => setText(i)} className="block w-full rounded-lg border bg-background px-3 py-2 text-left text-sm hover:border-brand/50">{i}</button>)}
          </div>
        )}
        {thread?.messages.map(m => (
          <div key={m.id} className={cn('flex', m.direction === 'in' ? 'justify-end' : 'justify-start')}>
            <div className={cn('max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-sm', m.direction === 'in' ? 'rounded-br-md bg-brand text-brand-foreground' : 'rounded-bl-md bg-background ring-1 ring-border')}>
              {m.direction === 'out' && <span className="mb-0.5 flex items-center gap-1 text-[10px] text-muted-foreground"><Bot className="size-3" />{m.author === 'staff' ? 'Team' : 'AI assistant'}</span>}
              {m.body}
            </div>
          </div>
        ))}
        {send.isPending && <div className="flex justify-start"><div className="rounded-2xl bg-background px-3 py-2 ring-1 ring-border"><Loader2 className="size-4 animate-spin text-muted-foreground" aria-label="The AI is replying" /></div></div>}
      </div>
      <form onSubmit={submit} className="space-y-2 border-t p-3">
        <div className="flex gap-2">
          <Input value={text} onChange={e => setText(e.target.value)} placeholder="Message as the customer" aria-label="Message as the customer" />
          <Button type="submit" size="icon" disabled={!text.trim() || send.isPending} aria-label="Send"><Send /></Button>
        </div>
        {thread && (
          <div className="flex justify-between text-xs">
            <button type="button" onClick={() => setThread(null)} className="text-muted-foreground hover:text-foreground">Start a new test</button>
            <button type="button" onClick={() => onOpenThread(thread.id)} className="text-brand hover:underline">Open in inbox →</button>
          </div>
        )}
      </form>
    </div>
  )
}
