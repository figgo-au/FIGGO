import { api } from '@/lib/api'

// Visitor key, ad/UTM tags and page events for the public lead-capture pages.

export function visitorKey(): string {
  try {
    const k = localStorage.getItem('ct-visitor')
    if (k) return k
    const fresh = crypto.randomUUID?.() ?? `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`
    localStorage.setItem('ct-visitor', fresh)
    return fresh
  } catch { return 'anon' }
}

export function utmTags(): Record<string, string> {
  const out: Record<string, string> = {}
  new URLSearchParams(window.location.search).forEach((v, k) => {
    if (k.startsWith('utm_') || k === 'gclid' || k === 'fbclid' || k === 'ref') out[k] = v.slice(0, 200)
  })
  return out
}

export function sendEvent(slug: string, kind: 'view' | 'popup' | 'chat_click' | 'call_click') {
  void api(`/pub/pages/${slug}/events`, { method: 'POST', json: { kind, visitor: visitorKey(), utm: utmTags() } }).catch(() => {})
}
