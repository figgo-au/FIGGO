import { useCallback, useEffect, useState } from 'react'
import { describeLoadError, type LoadProblem } from '@/lib/insights'

export type LoadState<T> =
  | { kind: 'loading' }
  | { kind: 'ready'; data: T }
  | { kind: 'problem'; problem: LoadProblem }

// Loads when the page opens, again whenever `fetcher` changes (another period: FIGG-29), and
// on "Try again". `fetcher` must keep the same identity between renders (wrap it in
// useCallback with what it depends on), or it would load on every render.
//
// The third value, `updating`, is true while another period's numbers are on their way: the
// page keeps showing the numbers it has, under their own period's label, until the new ones
// arrive, so the label and the numbers never disagree. Switching again before then cancels
// the older request, so a slow answer can't overwrite a newer one.
export function useInsights<T>(fetcher: (signal?: AbortSignal) => Promise<T>): [LoadState<T>, () => void, boolean] {
  // Each state remembers which fetcher it came from.
  const [shown, setShown] = useState<{ state: LoadState<T>; from: typeof fetcher }>(
    () => ({ state: { kind: 'loading' }, from: fetcher }))

  const load = useCallback((signal?: AbortSignal) => {
    fetcher(signal)
      .then(data => setShown({ state: { kind: 'ready', data }, from: fetcher }))
      .catch((error: unknown) => {
        if (signal?.aborted) return          // the page went away or asked for another period
        setShown({ state: { kind: 'problem', problem: describeLoadError(error) }, from: fetcher })
      })
  }, [fetcher])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  const retry = useCallback(() => {
    setShown({ state: { kind: 'loading' }, from: fetcher })
    load()
  }, [fetcher, load])

  return [shown.state, retry, shown.from !== fetcher]
}
