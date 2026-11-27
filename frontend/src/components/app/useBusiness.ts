import { useOutletContext } from 'react-router-dom'
import type { Business } from '@/lib/businessSetup'

// The logged-in person's business, for any page inside the app frame (AppLayout). The frame
// fetches it once, when the person enters the app, and shows the page only once it has it,
// so a page never sees "no business yet" and never has to ask the server itself.
export function useBusiness(): Business {
  const business = useOutletContext<Business | undefined>()
  // Only possible if a page is routed outside the frame in App.tsx: a mistake to catch
  // while building, not a state to show a person.
  if (!business) throw new Error('useBusiness() is for pages inside AppLayout (see App.tsx).')
  return business
}
