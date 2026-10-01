import { useSyncExternalStore } from 'react'
import type { QueryClient } from '@tanstack/react-query'
import { ApiError } from './api'
import { stream } from './sse'
import type { Campaign } from './types'

// The campaign conversation. Kept outside React so it survives leaving the screen, even
// mid-reply: the stream keeps writing here and the screen picks it up when it comes back.
// Saved to sessionStorage, so a refresh keeps it too; a new tab starts fresh, which is
// also what the server's session does.

export interface ChatMessage {
  id: string
  role: 'you' | 'ai' | 'error'
  text: string
  campaignId?: string      // set on the reply that saved or changed a campaign
  meta?: string            // model calls, time and cost; shown in dev builds only
}
export interface Step { label: string; done: boolean }
interface ChatState {
  sessionId: string | null
  messages: ChatMessage[]
  sending: boolean
  steps: Step[]
  campaignId: string | null  // the campaign this conversation is working on
}

const KEY = 'ct-chat'
const empty: ChatState = { sessionId: null, messages: [], sending: false, steps: [], campaignId: null }

function load(): ChatState {
  try {
    const raw = sessionStorage.getItem(KEY)
    if (raw) return { ...empty, ...JSON.parse(raw), sending: false, steps: [] }
  } catch { /* storage blocked or corrupt: start fresh */ }
  return empty
}

let state = load()
const listeners = new Set<() => void>()
function set(patch: Partial<ChatState> | ((s: ChatState) => Partial<ChatState>)) {
  state = { ...state, ...(typeof patch === 'function' ? patch(state) : patch) }
  try {
    const { sessionId, messages, campaignId } = state
    sessionStorage.setItem(KEY, JSON.stringify({ sessionId, messages, campaignId }))
  } catch { /* won't survive a refresh, still works */ }
  listeners.forEach(l => l())
}

export const useChat = () => useSyncExternalStore(
  fn => { listeners.add(fn); return () => listeners.delete(fn) },
  () => state,
)

export function resetChat() {
  if (state.sending) return
  set({ ...empty })
}

const uid = () => Math.random().toString(36).slice(2)

export async function sendMessage(text: string, qc: QueryClient) {
  text = text.trim()
  if (!text || state.sending) return
  const replyId = uid()
  set(s => ({
    sending: true, steps: [],
    messages: [...s.messages, { id: uid(), role: 'you', text }, { id: replyId, role: 'ai', text: '' }],
  }))
  const patchReply = (fn: (m: ChatMessage) => ChatMessage) =>
    set(s => ({ messages: s.messages.map(m => (m.id === replyId ? fn(m) : m)) }))

  try {
    await stream('/api/chat/stream', { message: text, session_id: state.sessionId }, ({ event, data }) => {
      if (event === 'status' && typeof data.label === 'string') {
        const label = data.label, done = !!data.done
        set(s => {
          const i = s.steps.findIndex(x => x.label === label)
          // A new step means the previous ones are finished.
          const steps = i >= 0 ? s.steps.map((x, k) => (k === i ? { ...x, done } : x))
            : [...s.steps.map(x => ({ ...x, done: true })), { label, done }]
          return { steps }
        })
      } else if (event === 'delta') {
        patchReply(m => ({ ...m, text: m.text + String(data.text ?? '') }))
      } else if (event === 'error') {
        patchReply(m => ({ ...m, role: 'error', text: String(data.message ?? 'Something went wrong.') }))
      } else if (event === 'result') {
        const campaign = data.campaign as Campaign | undefined
        const campaignId = campaign?.id ?? (data.campaign_id as string | undefined)
        const usage = data.usage as { requests: number; cost_usd: number } | undefined
        set({ sessionId: (data.session_id as string) ?? state.sessionId, ...(campaignId ? { campaignId } : {}) })
        patchReply(m => ({
          ...m,
          text: String(data.reply ?? '') || m.text || '(no reply)',
          campaignId,
          meta: usage ? `${data.seconds}s · ${usage.requests} model calls · ~$${usage.cost_usd.toFixed(3)}` : undefined,
        }))
        if (campaignId) void qc.invalidateQueries()
      }
    })
  } catch (e) {
    const msg = e instanceof ApiError
      ? (e.status === 429 ? `${e.message}` : e.message)
      : 'Could not reach the server. Check your connection and try again.'
    patchReply(m => ({ ...m, role: 'error', text: msg }))
  } finally {
    set(s => ({
      sending: false, steps: [],
      // A reply that never got any words (dropped stream) should not sit there empty.
      messages: s.messages.map(m => (m.id === replyId && m.role === 'ai' && !m.text
        ? { ...m, role: 'error', text: 'The reply was cut off. Try sending that again.' } : m)),
    }))
  }
}
