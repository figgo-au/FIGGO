import { ApiError } from './api'

// The agent endpoints stream server-sent events over a POST, which EventSource can't do,
// so frames are read off the response body by hand: "event: x\ndata: {json}\n\n".

export type StreamEvent = { event: string; data: Record<string, unknown> }

function parseFrame(raw: string): StreamEvent {
  let event = 'message'
  let data = ''
  for (const line of raw.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) data += line.slice(5).trim()
  }
  try { return { event, data: JSON.parse(data || '{}') } } catch { return { event, data: {} } }
}

export async function stream(path: string, body: unknown, onEvent: (e: StreamEvent) => void, signal?: AbortSignal) {
  const res = await fetch(path, {
    method: 'POST',
    credentials: 'same-origin',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  })
  if (!res.ok || !res.body) {
    const b = await res.json().catch(() => null)
    const detail = b?.detail
    throw new ApiError(typeof detail === 'string' ? detail : (detail?.message ?? `Request failed (${res.status})`),
      res.status, detail?.code ?? null)
  }
  const reader = res.body.getReader()
  const dec = new TextDecoder()
  let acc = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    acc += dec.decode(value, { stream: true })
    let i
    while ((i = acc.indexOf('\n\n')) >= 0) {
      onEvent(parseFrame(acc.slice(0, i)))
      acc = acc.slice(i + 2)
    }
  }
}
