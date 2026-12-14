// The sign-up form's rules, kept apart from the page so they can be tested on their own
// (signupForm.test.ts). The server checks the same rules again (backend/app.py, SignupIn):
// these are here so people get a clear message straight away, not for security.

export type SignupValues = {
  name: string
  email: string
  password: string
  confirmPassword: string
}

export type SignupField = keyof SignupValues
export type SignupErrors = Partial<Record<SignupField, string>>

export const NAME_MAX = 100
export const PASSWORD_MIN = 8
// Supabase stores passwords with bcrypt, which reads only the first 72 bytes. Counted in
// bytes because some characters (emoji, many non-English letters) take more than one.
export const PASSWORD_MAX_BYTES = 72

// Deliberately simple: something@something.something with no spaces. The server's check
// is stricter; anything it refuses comes back as a message against the email field.
export const EMAIL_SHAPE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export const MESSAGES = {
  nameMissing: 'Enter your name.',
  nameTooLong: `Your name must be ${NAME_MAX} characters or fewer.`,
  emailMissing: 'Enter your email address.',
  emailInvalid: 'Enter a valid email address, like name@example.com.',
  passwordMissing: 'Enter a password.',
  passwordTooShort: `Use at least ${PASSWORD_MIN} characters.`,
  passwordTooLong: 'That password is too long. Use up to 72 letters and numbers.',
  confirmMissing: 'Enter your password again.',
  confirmMismatch: "The passwords don't match.",
} as const

const byteLength = (text: string) => new TextEncoder().encode(text).length

export function validateSignup(values: SignupValues): SignupErrors {
  const errors: SignupErrors = {}
  const name = values.name.trim()

  if (!name) errors.name = MESSAGES.nameMissing
  else if (name.length > NAME_MAX) errors.name = MESSAGES.nameTooLong

  const email = emailError(values.email)
  if (email) errors.email = email

  return { ...errors, ...validatePasswords(values) }
}

// The email rule on its own, for the other account pages (log in, forgotten password).
export function emailError(value: string): string | undefined {
  const email = value.trim()
  if (!email) return MESSAGES.emailMissing
  if (!EMAIL_SHAPE.test(email)) return MESSAGES.emailInvalid
  return undefined
}

// The rules for choosing a password, typed twice: at sign-up, and when choosing a new one
// after forgetting it (passwordReset.ts).
export type PasswordValues = { password: string; confirmPassword: string }
export type PasswordErrors = Partial<Record<keyof PasswordValues, string>>

export function validatePasswords(values: PasswordValues): PasswordErrors {
  const errors: PasswordErrors = {}
  // Passwords are never trimmed: a space is a valid character in a password.
  if (!values.password) errors.password = MESSAGES.passwordMissing
  else if (values.password.length < PASSWORD_MIN) errors.password = MESSAGES.passwordTooShort
  else if (byteLength(values.password) > PASSWORD_MAX_BYTES) errors.password = MESSAGES.passwordTooLong

  if (!values.confirmPassword) errors.confirmPassword = MESSAGES.confirmMissing
  else if (values.confirmPassword !== values.password) errors.confirmPassword = MESSAGES.confirmMismatch

  return errors
}

// What the server sends back when it refuses a field, turned into the same messages the
// page uses. `detail` is FastAPI's: a list of {loc, msg} for validation (422), or
// {field, message} when Supabase refused the password or the email already has an account.
export function serverFieldErrors(detail: unknown): SignupErrors {
  const errors: SignupErrors = {}
  if (Array.isArray(detail)) {
    for (const item of detail) {
      const loc = (item as { loc?: unknown[] })?.loc
      const field = Array.isArray(loc) ? loc[loc.length - 1] : undefined
      if (field === 'name') errors.name = MESSAGES.nameMissing
      if (field === 'email') errors.email = MESSAGES.emailInvalid
      if (field === 'password') errors.password = MESSAGES.passwordTooShort
    }
  } else if (detail && typeof detail === 'object') {
    const { field, message } = detail as { field?: unknown; message?: unknown }
    if ((field === 'password' || field === 'email') && typeof message === 'string') {
      errors[field] = message
    }
  }
  return errors
}
