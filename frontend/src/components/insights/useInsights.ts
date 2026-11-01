import { useCallback, useEffect, useState } from 'react'
import { describeLoadError, type LoadProblem } from '@/lib/insights'

export type LoadState<T> =
  | { kind: 'loading' }
  | { kind: 'ready'; data: T }
  | { kind: 'problem'; problem: LoadProblem }

// Loads once when the page opens, and again on "Try again". `fetcher` must keep the same
// identity between renders (wrap it in useCallback), or it would load on every render.
export function useInsights<T>(fetcher: (signal?: AbortSignal) => Promise<T>): [LoadState<T>, () => void] {
  const [state, setState] = useState<LoadState<T>>({ kind: 'loading' })

  // The page starts in 'loading', so only "Try again" needs to put it back there.
  const load = useCallback((signal?: AbortSignal) => {
    fetcher(signal)
      .then(data => setState({ kind: 'ready', data }))
      .catch((error: unknown) => {
        if (signal?.aborted) return          // the page went away; nobody to tell
        setState({ kind: 'problem', problem: describeLoadError(error) })
      })
  }, [fetcher])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  const retry = useCallback(() => {
    setState({ kind: 'loading' })
    load()
  }, [load])

  return [state, retry]
}
