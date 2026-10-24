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
