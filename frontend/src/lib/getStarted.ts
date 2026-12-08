import { APP_HOME } from '@/config/nav'

// Who is logged in, from GET /api/auth/me (401 when nobody is).
export type Me = { email: string; name: string }

// Where the landing page's "Get started" goes (Kalam, 9 Dec 2026):
// - logged in: into the app, its home page (someone with no business yet is sent on to set
//   it up there);
// - not logged in, or still finding out: the log-in form, which links to "Create an account"
//   for someone new. Was the sign-up form until 9 Dec.
// `me` is undefined while the page is still asking the server, null when nobody is logged in.
export function getStartedTo(me: Me | null | undefined): string {
  return me ? APP_HOME : '/login'
}
