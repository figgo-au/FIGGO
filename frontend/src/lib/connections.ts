// Linked accounts (FIGG-4; Facebook Pages since M4): what the server says about the
// business's accounts, and the words the Connections page uses for them.

export type Platform = 'instagram' | 'facebook'
export const PLATFORMS: Platform[] = ['instagram', 'facebook']
export const PLATFORM_NAME: Record<Platform, string> = { instagram: 'Instagram', facebook: 'Facebook' }

// choose_page: back from Facebook's sign-in; the owner picks which Page to link here, on
// FIGGO's own list (GET /pages, POST /page), not on Zernio's.
export type ConnectionStatus = 'not_linked' | 'pending' | 'choose_page' | 'connected' | 'error' | 'disconnected'

// A Facebook Page the owner can link, from GET /api/connections/facebook/pages.
export type FacebookPage = { id: string; name: string; username: string; category: string }

// What a Page's row says under its name: "@wrenrealty · Real estate agent", or "" if
// Facebook gave neither.
export function pageDetail({ username, category }: FacebookPage): string {
  return [username && `@${username}`, category].filter(Boolean).join(' · ')
}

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
    case 'choose_page':
      return 'Signed in on Facebook. Now choose the Page to link.'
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
  facebook: 'Needs a Facebook Page you manage. After signing in on Facebook, you choose which Page to link.',
}
