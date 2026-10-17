// One door to the backend. Same address as the page, so when sign-in arrives the httpOnly
// session cookie rides along on every call and this code never sees or stores a token.
// Carried over from the old branch, with `detail` kept on the error so a form can put a
// message against the right field.

export class ApiError extends Error {
  status: number
  detail: unknown
  constructor(message: string, status: number, detail: unknown) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

// FastAPI answers errors as {detail: "text"}, {detail: {message, ...}} or, for validation,
// {detail: [{loc, msg}, ...]}. Turn all three into one readable sentence.
export function errorText(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object' && !Array.isArray(detail) && 'message' in detail) {
    return String((detail as { message: unknown }).message)
  }
  if (status === 422) return 'Some details need fixing. Check the form and try again.'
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
  const body: unknown = await res.json().catch(() => null)
  if (!res.ok) {
    throw new ApiError(errorText(body, res.status), res.status,
      (body as { detail?: unknown } | null)?.detail)
  }
  return body as T
}
