import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import type { Me } from '@/lib/getStarted'

// Who is logged in, asked once when the page opens: undefined while asking, null when
// nobody is (the server answers 401) or it can't be reached. The landing page asks once and
// hands the answer to its header and its buttons, so they all agree.
export function useMe(): [Me | null | undefined, (me: Me | null) => void] {
  const [me, setMe] = useState<Me | null | undefined>(undefined)

  useEffect(() => {
    const controller = new AbortController()
    api<Me>('/api/auth/me', { signal: controller.signal })
      .then(setMe)
      .catch(() => { if (!controller.signal.aborted) setMe(null) })
    return () => controller.abort()
  }, [])

  return [me, setMe]
}
