import { ChartColumn, House, Link2, Megaphone, Rocket, Store, Tag, type LucideIcon } from 'lucide-react'

// The app's menu (the desktop sidebar, and the bottom tab bar on phones and tablets, which
// shows the entries without their groups). A new screen that belongs in the menu
// adds one line here and nothing else (DESIGN.md, "Adding a screen"). Only screens that
// work are listed: no "coming soon" entries.
//
// Groups follow how an owner thinks about the week (the old branch's menu; the design lab's
// FIGGO Pro menu, 9 Dec 2026): what they sell and post, how it's doing, then settings. A
// group with no title sits at the top.

export type NavItem = { to: string; label: string; icon: LucideIcon }
export type NavGroup = { title?: string; items: NavItem[] }

export const NAV: NavGroup[] = [
  { items: [
    { to: '/home', label: 'Home', icon: House },
  ] },
  { title: 'Content', items: [
    // Plan a campaign in a chat with FIGGO (11 Dec 2026).
    { to: '/campaigns', label: 'Campaigns', icon: Rocket },
    { to: '/listings', label: 'Listings', icon: Tag },
    { to: '/posts', label: 'Posts', icon: Megaphone },
  ] },
  { title: 'Results', items: [
    { to: '/insights', label: 'Insights', icon: ChartColumn },
  ] },
  { title: 'Settings', items: [
    { to: '/settings/about', label: 'About', icon: Store },
    { to: '/settings/connections', label: 'Connections', icon: Link2 },
  ] },
]

// Where logging in and setting up land, and the landing page's way back into the app: Home
// (Kalam, 9 Dec 2026; Listings before).
export const APP_HOME = '/home'

// The logo inside the app goes to the landing page (Kalam, 28 Nov), like the logo on every
// other page. Logged in, the landing page's header offers the way back into the app.
export const LOGO_LINK = '/'
