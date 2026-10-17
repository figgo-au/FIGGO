// Asks the backend whether it is up. Used by the home page; a deploy's health check calls
// the same endpoint.

export type Health = { status: string; app: string }

// A server that accepts the connection but never answers would otherwise leave the page
// on "checking" forever.
const TIMEOUT_MS = 5000

export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS)
  const res = await fetch('/api/health', {
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  })
  if (!res.ok) throw new Error(`The server answered ${res.status}.`)
  const body: unknown = await res.json()
  // Check the shape rather than trusting it: a proxy or a wrong server can answer 200 too.
  if (!body || typeof body !== 'object' || (body as Health).status !== 'ok') {
    throw new Error('The server answered, but not as expected.')
  }
  return body as Health
}
