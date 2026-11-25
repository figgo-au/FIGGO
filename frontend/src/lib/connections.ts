// Linked accounts (FIGG-4; Facebook Pages since M4): what the server says about the
// business's accounts, and the words the Connections page uses for them.

export type Platform = 'instagram' | 'facebook'
export const PLATFORMS: Platform[] = ['instagram', 'facebook']
export const PLATFORM_NAME: Record<Platform, string> = { instagram: 'Instagram', facebook: 'Facebook' }

export type ConnectionStatus = 'not_linked' | 'pending' | 'connected' | 'error' | 'disconnected'

// GET /api/connections/{platform}. `handle`: an Instagram handle (no @), or a Facebook Page's
// name. `error` is a sentence for the customer, written by the server (why the last try
// didn't work).
export type Connection = { status: ConnectionStatus; handle: string | null; error: string | null }

// The earlier names, still used by the Instagram tests.
export type InstagramStatus = ConnectionStatus
export type Instagram = Connection

// "@wren.realty" for Instagram; a Page by its name ("Wren Realty").
function shownAs(platform: Platform, handle: string): string {
  return platform === 'instagram' ? `@${handle}` : handle
}

export function statusText({ status, handle }: Connection, platform: Platform = 'instagram'): string {
  const name = PLATFORM_NAME[platform]
  switch (status) {
    case 'connected':
      if (!handle) return 'Linked'
      return platform === 'instagram' ? `Linked as ${shownAs(platform, handle)}` : `Linked: ${handle}`
    case 'pending':
      // Back here without finishing on the platform (the tab was closed, say).
      return `Not linked yet: signing in on ${name} didn’t finish.`
    case 'disconnected':
      return handle ? `Disconnected. ${shownAs(platform, handle)} is no longer linked.` : 'Disconnected'
    default:
      return 'Not linked'
  }
}

// After a try that didn't finish, the button offers to try again.
export function linkButtonText(status: ConnectionStatus, platform: Platform = 'instagram'): string {
  return status === 'pending' || status === 'error' ? 'Try again' : `Link ${PLATFORM_NAME[platform]}`
}

// What each platform needs, under its button.
export const PLATFORM_HINT: Record<Platform, string> = {
  instagram: 'Needs an Instagram professional account (Business or Creator). You can switch for free in Instagram’s settings.',
  facebook: 'Needs a Facebook Page you manage. Facebook asks which Page to link.',
}
