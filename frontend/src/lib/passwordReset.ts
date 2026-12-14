// A forgotten password (FIGG-6): reading the emailed link, kept apart from the page so it
// can be tested on its own (passwordReset.test.ts).
//
// The link in the email goes to Supabase, which checks it and sends the person on to our
// /reset-password page. A good link arrives with a short-lived sign-in for the account
// after the # in the address: #access_token=…&type=recovery&… (the part after # never
// reaches any server, ours included, unless the page sends it). An expired or used link
// arrives with error=…&error_code=otp_expired instead, after the # or the ?.

export type ResetLink =
  | { kind: 'ready'; token: string }     // choose a new password with this sign-in
  | { kind: 'expired' }                  // Supabase said the link is dead
  | { kind: 'missing' }                  // the page was opened some other way

export function readResetLink(hash: string, search: string): ResetLink {
  const afterHash = new URLSearchParams(hash.replace(/^#/, ''))
  const afterQuestion = new URLSearchParams(search)
  if ([afterHash, afterQuestion].some(p => p.has('error') || p.has('error_code'))) {
    return { kind: 'expired' }
  }
  const token = afterHash.get('access_token')
  // Only a password-reset sign-in, not one from any other kind of link.
  if (token && afterHash.get('type') === 'recovery') return { kind: 'ready', token }
  return { kind: 'missing' }
}
