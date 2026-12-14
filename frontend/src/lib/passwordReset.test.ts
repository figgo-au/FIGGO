import { describe, expect, it } from 'vitest'
import { emailFromState } from './loginForm'
import { readResetLink } from './passwordReset'
import { MESSAGES, serverFieldErrors, validatePasswords } from './signupForm'

describe('readResetLink: what the emailed link brought', () => {
  it('takes the sign-in from a good reset link', () => {
    const hash = '#access_token=abc.def.ghi&expires_at=1&expires_in=3600&refresh_token=r1' +
      '&token_type=bearer&type=recovery'
    expect(readResetLink(hash, '')).toEqual({ kind: 'ready', token: 'abc.def.ghi' })
  })

  it('says expired when Supabase reports a dead link, after the # or the ?', () => {
    const dead = 'error=access_denied&error_code=otp_expired' +
      '&error_description=Email+link+is+invalid+or+has+expired'
    expect(readResetLink(`#${dead}`, '')).toEqual({ kind: 'expired' })
    expect(readResetLink('', `?${dead}`)).toEqual({ kind: 'expired' })
  })

  it('ignores a sign-in from another kind of link', () => {
    expect(readResetLink('#access_token=abc&type=signup', '')).toEqual({ kind: 'missing' })
  })

  it('says missing when the page was opened without a link', () => {
    expect(readResetLink('', '')).toEqual({ kind: 'missing' })
    expect(readResetLink('#type=recovery', '')).toEqual({ kind: 'missing' })
  })
})

describe('validatePasswords: the new password, typed twice', () => {
  it('accepts a long enough password typed the same twice', () => {
    expect(validatePasswords({ password: 'correct-horse-1', confirmPassword: 'correct-horse-1' }))
      .toEqual({})
  })

  it('uses the same rules and words as sign-up', () => {
    expect(validatePasswords({ password: 'short', confirmPassword: 'other' })).toEqual({
      password: MESSAGES.passwordTooShort,
      confirmPassword: MESSAGES.confirmMismatch,
    })
    expect(validatePasswords({ password: '', confirmPassword: '' })).toEqual({
      password: MESSAGES.passwordMissing,
      confirmPassword: MESSAGES.confirmMissing,
    })
  })
})

describe('an email that already has an account', () => {
  it("puts the server's message against the email field", () => {
    expect(serverFieldErrors({ field: 'email', message: 'An account already uses this email.' }))
      .toEqual({ email: 'An account already uses this email.' })
  })
})

describe('emailFromState: the email carried to the next account page', () => {
  it('takes the email someone already typed', () => {
    expect(emailFromState({ email: 'priya@example.com' })).toBe('priya@example.com')
  })

  it('gives an empty field for anything else', () => {
    expect(emailFromState(null)).toBe('')
    expect(emailFromState(undefined)).toBe('')
    expect(emailFromState({ email: 42 })).toBe('')
  })
})
