import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { clearDraft, requestPayload, type ListingChoices, type ListingRequest } from '@/lib/listingChoices'
import { ASK_EVERY_MS, getProgress, rewritePrompt, startMaking, writePrompts, type Progress } from '@/lib/making'

// Everything a listing's Pictures and Reels views share: what was made and is being made,
// the waiting plan and its prompts, the month's credits, and the actions on them.
//
// Making is one piece at a time if the owner likes: "Write the prompts" (free) shows the
// prompt for every picture and the reel; each can be written again with a change, and ticked
// or not; "Make" makes only the ticked ones, using credits. A finished picture or reel can be
// made again with a change ("Make it again"): a new prompt to check first, the first kept.
// While anything is being made the page asks every few seconds: each ask moves it along.

export type MakingLoad =
  | { kind: 'loading' } | { kind: 'failed'; message: string }
  | { kind: 'ready'; requests: ListingRequest[]; progress: Progress }

export type Busy = { what: 'writing'; id: string } | { what: 'rewriting'; id: string } | { what: 'starting'; requestId: string } | null

const message = (error: unknown) => error instanceof Error ? error.message : 'Something went wrong.'

export function useMaking(productId: string) {
  const [load, setLoad] = useState<MakingLoad>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [busy, setBusy] = useState<Busy>(null)
  const [saving, setSaving] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  // Drafts the owner unticked: everything new starts ticked.
  const [unticked, setUnticked] = useState<Set<string>>(new Set())

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      api<{ requests: ListingRequest[] }>(`/api/products/${productId}/listing-requests`, { signal: controller.signal }),
      getProgress(productId, controller.signal, true),
    ])
      .then(([{ requests }, progress]) => setLoad({ kind: 'ready', requests, progress }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: 'failed', message: message(error) })
      })
    return () => controller.abort()
  }, [productId, attempt])

  const making = load.kind === 'ready' && load.progress.request?.status === 'making'
  useEffect(() => {
    if (!making) return
    const controller = new AbortController()
    let timer: number | undefined
    const ask = () => {
      timer = window.setTimeout(() => {
        getProgress(productId, controller.signal)
          .then(progress => {
            setLoad(l => l.kind === 'ready' ? { ...l, progress } : l)
            if (progress.request?.status === 'making') ask()
            else setAttempt(a => a + 1)            // finished: the requests list changed too
          })
          .catch(() => { if (!controller.signal.aborted) ask() })   // a blip: keep asking
      }, ASK_EVERY_MS)
    }
    ask()
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [making, productId])

  const retry = () => { setLoad({ kind: 'loading' }); setAttempt(a => a + 1) }

  // Every action answers with the progress; starting to make changes the request's status.
  const run = (next: Busy, action: () => Promise<Progress>) => {
    setBusy(next)
    setActionError(null)
    action()
      .then(progress => setLoad(l => {
        if (l.kind !== 'ready') return l
        const started = next?.what === 'starting' ? next.requestId : null
        return { ...l, progress, requests: l.requests.map(r => r.id === started ? { ...r, status: 'making' } : r) }
      }))
      .catch((error: unknown) => setActionError(message(error)))
      .finally(() => setBusy(null))
  }

  const actions = {
    // id: a piece's, or "all" for every piece without an up-to-date prompt.
    write: (id = 'all') => run({ what: 'writing', id }, () => writePrompts(productId, id === 'all' ? {} : { piece_id: id })),
    rewrite: (id: string, change: string) => run({ what: 'rewriting', id }, () => rewritePrompt(productId, id, change)),
    make: (requestId: string, ids: string[]) => run({ what: 'starting', requestId }, () => startMaking(productId, ids)),
    toggle: (id: string) => setUnticked(s => {
      const next = new Set(s)
      if (next.has(id)) next.delete(id); else next.add(id)
      return next
    }),
    // The whole waiting plan, saved (an edit, a removal, an addition, a look chosen).
    save: async (next: ListingChoices) => {
      setSaving(true)
      setActionError(null)
      try {
        const saved = await api<ListingRequest>(`/api/products/${productId}/listing-requests/waiting`,
          { method: 'PUT', json: requestPayload(next) })
        clearDraft(productId)
        const progress = await getProgress(productId, undefined, true)
        setLoad(l => l.kind === 'ready'
          ? { ...l, progress, requests: [saved, ...l.requests.filter(r => r.id !== saved.id)] } : l)
      } catch (error) {
        setActionError(message(error))
        throw error
      } finally {
        setSaving(false)
      }
    },
    // The waiting plan cancelled (its last piece removed): what was made before stays.
    cancel: () => {
      setSaving(true)
      setActionError(null)
      api(`/api/products/${productId}/listing-requests/waiting`, { method: 'DELETE' })
        .then(() => { clearDraft(productId); setAttempt(a => a + 1) })
        .catch((error: unknown) => setActionError(message(error)))
        .finally(() => setSaving(false))
    },
    showError: (text: string | null) => setActionError(text),
  }

  return { load, retry, making, busy, saving, actionError, unticked, actions }
}

export type Making = ReturnType<typeof useMaking>
