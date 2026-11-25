// The login form's rules (FIGG-6), kept apart from the page so they can be tested on their
// own (loginForm.test.ts). The server checks again (backend/app.py, LoginIn). No password
// length rules here: logging in only needs the password the person already has.

import { EMAIL_SHAPE, MESSAGES as SIGNUP_MESSAGES } from './signupForm'

export type LoginValues = { email: string; password: string }
export type LoginField = keyof LoginValues
export type LoginErrors = Partial<Record<LoginField, string>>

export const LOGIN_MESSAGES = {
  emailMissing: SIGNUP_MESSAGES.emailMissing,
  emailInvalid: SIGNUP_MESSAGES.emailInvalid,
  passwordMissing: 'Enter your password.',
} as const

export function validateLogin(values: LoginValues): LoginErrors {
  const errors: LoginErrors = {}
  const email = values.email.trim()
  if (!email) errors.email = LOGIN_MESSAGES.emailMissing
  else if (!EMAIL_SHAPE.test(email)) errors.email = LOGIN_MESSAGES.emailInvalid
  // Never trimmed: a space is a valid character in a password.
  if (!values.password) errors.password = LOGIN_MESSAGES.passwordMissing
  return errors
}

// Where to go after logging in, when the address says (?next=...): only a path on FIGGO's own
// site, never another site. Used when someone's login ran out while they were linking
// Instagram (M3): they log in, then go back to finish it. Anything else gives null, and the
// page goes to its usual place.
export function safeNext(value: string | null | undefined): string | null {
  if (!value || value.length > 500) return null
  // One leading slash: "//evil.example" and "/\evil.example" are other sites to a browser.
  if (!value.startsWith('/') || value.startsWith('//') || value.includes('\\')) return null
  // eslint-disable-next-line no-control-regex -- control characters are what this looks for
  if (/[\u0000-\u001f\u007f]/.test(value)) return null      // e.g. a hidden newline
  try {
    const target = new URL(value, 'https://figgo.invalid')
    return target.origin === 'https://figgo.invalid' ? target.pathname + target.search : null
  } catch {
    return null
  }
}
