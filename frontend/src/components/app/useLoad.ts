import { useCallback, useEffect, useState } from 'react'

export type Loaded<T> =
  | { kind: 'loading' }
  | { kind: 'ready'; data: T }
  | { kind: 'failed'; message: string }

// Loads once when the screen opens, and again on retry. `fetcher` must keep the same
// identity between renders (a module-level function, or useCallback), or it would load on
// every render. Leaving the screen cancels the request, so a late answer is ignored.
export function useLoad<T>(fetcher: (signal?: AbortSignal) => Promise<T>): [Loaded<T>, () => void] {
  const [state, setState] = useState<Loaded<T>>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    fetcher(controller.signal)
      .then(data => setState({ kind: 'ready', data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setState({ kind: 'failed', message: error instanceof Error ? error.message : 'Something went wrong.' })
      })
    return () => controller.abort()
  }, [fetcher, attempt])

  const retry = useCallback(() => { setState({ kind: 'loading' }); setAttempt(a => a + 1) }, [])
  return [state, retry]
}
