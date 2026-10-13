// One door to the backend. Same-origin, so the httpOnly session cookie rides along on
// every call and this code never sees or stores a token.

export class ApiError extends Error {
  status: number
  code: string | null
  constructor(message: string, status: number, code: string | null) {
    super(message)
    this.status = status
    this.code = code
  }
}

// FastAPI answers errors as {detail: "text"}, {detail: {code, message}} or, for
// validation, {detail: [{loc, msg}, ...]}. Turn all three into one readable sentence.
export function errorText(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { loc?: unknown[]; msg?: string }
    const field = first.loc?.[first.loc.length - 1]
    const msg = (first.msg ?? 'is not valid').replace(/^Value error, /, '')
    return field ? `${String(field).replace(/_/g, ' ')}: ${msg}` : msg
  }
  if (detail && typeof detail === 'object' && 'message' in detail) return String(detail.message)
  if (status >= 500) return 'Something went wrong on our side. Please try again.'
  return `Request failed (${status})`
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init
  const res = await fetch(path, {
    ...rest,
    credentials: 'same-origin',
    headers: json === undefined ? headers : { 'Content-Type': 'application/json', ...headers },
    body: json === undefined ? rest.body : JSON.stringify(json),
  })
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    const code = (body?.detail && typeof body.detail === 'object' && 'code' in body.detail)
      ? String(body.detail.code) : null
    throw new ApiError(errorText(body, res.status), res.status, code)
  }
  return body as T
}
