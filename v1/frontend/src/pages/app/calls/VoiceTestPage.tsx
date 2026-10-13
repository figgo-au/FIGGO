import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Bot, CalendarCheck, Loader2, Mic, MicOff, Phone, PhoneOff, Send, Sparkles } from 'lucide-react'
import { ClassificationBadge } from '@/components/crm/common'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api, ApiError } from '@/lib/api'
import { canListen, canSpeak, listenOnce, speak, stopSpeaking } from '@/lib/speech'
import { cn } from '@/lib/utils'
import type { CallRow } from './CallsPage'

// Call your own AI receptionist from the browser: it greets you, listens, answers from your
// business facts, books, and writes the summary when you hang up -- exactly what a caller on
// your phone line gets, minus the phone network.

interface Lang { code: string; label: string; verified: boolean }
type Line = { who: 'ai' | 'caller'; text: string }

export function VoiceTestPage() {
  const langs = useQuery({ queryKey: ['voice-langs'], queryFn: () => api<{ languages: Lang[] }>('/api/voice/languages'), staleTime: Infinity })
  const [lang, setLang] = useState('en-AU')
  const [callId, setCallId] = useState<string | null>(null)
  const [lines, setLines] = useState<Line[]>([])
  const [state, setState] = useState<'idle' | 'speaking' | 'listening' | 'thinking' | 'ended'>('idle')
  const [interim, setInterim] = useState('')
  const [typed, setTyped] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<CallRow | null>(null)
  const [booked, setBooked] = useState(false)
  const stopRef = useRef<() => void>(() => {})
  const bottom = useRef<HTMLDivElement>(null)
  const voice = canListen()
  useEffect(() => { bottom.current?.scrollIntoView({ block: 'end' }) }, [lines.length, interim])
  useEffect(() => () => { stopRef.current(); stopSpeaking() }, [])

  async function say(text: string) {
    setLines(l => [...l, { who: 'ai', text }])
    setState('speaking')
    await speak(text, lang)
  }

  async function start() {
    setError(null); setLines([]); setResult(null); setBooked(false)
    try {
      const r = await api<{ call_id: string; greeting: string }>('/api/voice/sessions', { method: 'POST', json: { language: lang } })
      setCallId(r.call_id)
      await say(r.greeting)
      if (voice) await listen(r.call_id)
      else setState('idle')
    } catch (e) { setError(e instanceof ApiError ? e.message : 'Couldn’t start the call.'); setState('idle') }
  }

  async function listen(id: string) {
    setState('listening'); setInterim('')
    const l = listenOnce(lang, setInterim)
    stopRef.current = l.stop
    try {
      const heard = await l.done
      setInterim('')
      if (heard) await send(id, heard)
      else setState('idle')
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); setState('idle') }
  }

  async function send(id: string, text: string) {
    setLines(l => [...l, { who: 'caller', text }])
    setState('thinking')
    try {
      const r = await api<{ reply: string; events: { type: string }[] }>(`/api/voice/sessions/${id}/turn`, { method: 'POST', json: { text } })
      if (r.events.some(e => e.type === 'booked')) setBooked(true)
      await say(r.reply)
      if (voice) await listen(id)
      else setState('idle')
    } catch (e) { setError(e instanceof ApiError ? e.message : 'The receptionist didn’t answer.'); setState('idle') }
  }

  async function hangUp() {
    stopRef.current(); stopSpeaking()
    if (!callId) return
    setState('thinking')
    try {
      setResult(await api<CallRow>(`/api/voice/sessions/${callId}/end`, { method: 'POST' }))
    } finally { setState('ended'); setCallId(null) }
  }

  const submitTyped = (e: FormEvent) => { e.preventDefault(); if (callId && typed.trim() && state !== 'thinking') { const t = typed.trim(); setTyped(''); void send(callId, t) } }
  const inCall = !!callId
  const chosen = langs.data?.languages.find(l => l.code === lang)

  return (
    <div className="mx-auto max-w-3xl px-4 py-6 sm:px-8 sm:py-10">
      <Link to="/app/calls" className="-my-2 inline-flex items-center gap-1.5 py-2 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" />Calls</Link>
      <h1 className="mt-3 text-2xl font-semibold tracking-tight sm:text-3xl">Talk to your receptionist</h1>
      <p className="mt-1.5 text-sm text-muted-foreground">Exactly what a caller hears. Ask about your hours, try to book, or ask for a person.</p>

      <div className="mt-6 overflow-hidden rounded-2xl border bg-card">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b bg-night px-5 py-4 text-night-ink">
          <div className="flex items-center gap-3">
            <span className={cn('relative grid size-11 place-items-center rounded-full bg-gradient-to-br from-brand-bright to-brand', state === 'speaking' && 'ring-4 ring-brand-bright/40')}>
              <Bot className="size-5 text-white" />
              {state === 'speaking' && <span className="absolute inset-0 animate-ping-soft rounded-full bg-brand-bright/30" />}
            </span>
            <div>
              <p className="font-medium">AI receptionist</p>
              <p className="text-xs text-night-muted">{inCall ? ({ speaking: 'Speaking…', listening: 'Listening…', thinking: 'Thinking…', idle: voice ? 'Tap the mic to speak' : 'Type your reply', ended: '' }[state]) : 'Not on a call'}</p>
            </div>
          </div>
          {!inCall && (
            <select value={lang} onChange={e => setLang(e.target.value)} aria-label="Language" className="h-9 rounded-md border border-white/20 bg-white/10 px-2 text-sm text-night-ink">
              {langs.data?.languages.map(l => <option key={l.code} value={l.code} className="text-foreground">{l.label}</option>)}
            </select>
          )}
        </div>

        <div className="max-h-[50vh] min-h-56 space-y-3 overflow-y-auto bg-subtle p-5">
          {!inCall && lines.length === 0 && !result && (
            <div className="py-8 text-center text-sm text-muted-foreground">
              {!voice && <p className="mb-2">This browser can’t listen, so you’ll type instead. For speech, use Chrome or Edge.</p>}
              {voice && !canSpeak() && <p className="mb-2">This browser can’t speak aloud; replies will show as text.</p>}
              {chosen && !chosen.verified && <p className="mb-2">{chosen.label} is set up but hasn’t been tested on a real phone line yet.</p>}
              <p>Press call to start.</p>
            </div>
          )}
          {lines.map((l, i) => (
            <div key={i} className={cn('flex', l.who === 'caller' ? 'justify-end' : 'justify-start')}>
              <span className={cn('max-w-[85%] rounded-2xl px-3.5 py-2 text-sm', l.who === 'caller' ? 'rounded-br-md bg-brand text-brand-foreground' : 'rounded-bl-md bg-background ring-1 ring-border')}>{l.text}</span>
            </div>
          ))}
          {interim && <div className="flex justify-end"><span className="max-w-[85%] rounded-2xl rounded-br-md bg-brand/50 px-3.5 py-2 text-sm text-brand-foreground italic">{interim}</span></div>}
          {state === 'thinking' && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
          {booked && <p className="flex items-center justify-center gap-1.5 text-xs text-st-published"><CalendarCheck className="size-3.5" />Booked into your calendar</p>}
          <div ref={bottom} />
        </div>

        {error && <p role="alert" className="border-t bg-st-failed-soft px-5 py-2 text-sm text-st-failed">{error}</p>}

        <div className="flex flex-wrap items-center gap-3 border-t p-4">
          {!inCall ? (
            <Button size="lg" onClick={start} className="bg-st-published text-white hover:bg-st-published/90" disabled={state === 'thinking'}><Phone />Call</Button>
          ) : (
            <>
              {voice && <Button size="icon-lg" variant={state === 'listening' ? 'default' : 'outline'} aria-label={state === 'listening' ? 'Stop listening' : 'Speak'}
                onClick={() => state === 'listening' ? stopRef.current() : (stopSpeaking(), void listen(callId!))} disabled={state === 'thinking'}>
                {state === 'listening' ? <MicOff /> : <Mic />}</Button>}
              <form onSubmit={submitTyped} className="flex min-w-48 flex-1 gap-2">
                <Input value={typed} onChange={e => setTyped(e.target.value)} placeholder="Or type what you'd say" aria-label="Type instead" />
                <Button type="submit" size="icon" variant="outline" disabled={!typed.trim() || state === 'thinking'} aria-label="Send"><Send /></Button>
              </form>
              <Button variant="destructive" onClick={hangUp}><PhoneOff />Hang up</Button>
            </>
          )}
        </div>
      </div>

      {result && (
        <div className="mt-6 rounded-xl border bg-card p-5 animate-in fade-in slide-in-from-bottom-2">
          <p className="flex items-center gap-1.5 text-sm font-semibold"><Sparkles className="size-4 text-brand" />What your team sees after the call</p>
          {result.report ? (
            <>
              <p className="mt-2 text-sm">{result.report.summary}</p>
              <p className="mt-1 text-xs"><span className="font-medium">Next: </span>{result.report.recommended_next_action}</p>
              <ClassificationBadge value={result.classification} className="mt-2" />
            </>
          ) : <p className="mt-2 text-sm text-muted-foreground">Nothing was said, so it’s logged as a missed call.</p>}
          <div className="mt-3 flex gap-2">
            <Button size="sm" variant="outline" render={<Link to="/app/calls" />} nativeButton={false}>See it in Calls</Button>
            {result.contact && <Button size="sm" variant="outline" render={<Link to={`/app/contacts/${result.contact.id}`} />} nativeButton={false}>Open contact</Button>}
          </div>
        </div>
      )}
    </div>
  )
}
