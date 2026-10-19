// Linked accounts (FIGG-4): what the server says about the business's Instagram, and the
// words the Connections page uses for it.

export type InstagramStatus = 'not_linked' | 'pending' | 'connected' | 'error' | 'disconnected'

// GET /api/connections/instagram. `handle` has no @. `error` is a sentence for the
// customer, written by the server (why the last try didn't work).
export type Instagram = { status: InstagramStatus; handle: string | null; error: string | null }

export function statusText({ status, handle }: Instagram): string {
  switch (status) {
    case 'connected':
      return handle ? `Linked as @${handle}` : 'Linked'
    case 'pending':
      // Back here without finishing on Instagram (the tab was closed, say).
      return 'Not linked yet: signing in on Instagram didn’t finish.'
    case 'disconnected':
      return handle ? `Disconnected. @${handle} is no longer linked.` : 'Disconnected'
    default:
      return 'Not linked'
  }
}

// After a try that didn't finish, the button offers to try again.
export function linkButtonText(status: InstagramStatus): string {
  return status === 'pending' || status === 'error' ? 'Try again' : 'Link Instagram'
}
