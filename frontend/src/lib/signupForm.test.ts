import { describe, expect, it } from 'vitest'
import { MESSAGES, serverFieldErrors, validateSignup, type SignupValues } from './signupForm'

const good: SignupValues = {
  name: 'Priya Sharma',
  email: 'priya@example.com',
  password: 'correct-horse-1',
  confirmPassword: 'correct-horse-1',
}

describe('validateSignup', () => {
  it('accepts a complete, valid form', () => {
    expect(validateSignup(good)).toEqual({})
  })

  it('requires every field', () => {
    expect(validateSignup({ name: '', email: '', password: '', confirmPassword: '' })).toEqual({
      name: MESSAGES.nameMissing,
      email: MESSAGES.emailMissing,
      password: MESSAGES.passwordMissing,
      confirmPassword: MESSAGES.confirmMissing,
    })
  })

  it('treats a name of only spaces as missing', () => {
    expect(validateSignup({ ...good, name: '   ' }).name).toBe(MESSAGES.nameMissing)
  })

  it('limits the name to 100 characters', () => {
    expect(validateSignup({ ...good, name: 'x'.repeat(100) }).name).toBeUndefined()
    expect(validateSignup({ ...good, name: 'x'.repeat(101) }).name).toBe(MESSAGES.nameTooLong)
  })

  it.each(['priya', 'priya@', 'priya@example', '@example.com', 'priya @example.com'])(
    'refuses the email %j', email => {
      expect(validateSignup({ ...good, email }).email).toBe(MESSAGES.emailInvalid)
    })

  it('ignores spaces around the email', () => {
    expect(validateSignup({ ...good, email: '  priya@example.com ' }).email).toBeUndefined()
  })

  it('needs at least 8 characters of password', () => {
    expect(validateSignup({ ...good, password: 'abc1234', confirmPassword: 'abc1234' }).password)
      .toBe(MESSAGES.passwordTooShort)
    expect(validateSignup({ ...good, password: 'abcd1234', confirmPassword: 'abcd1234' }).password)
      .toBeUndefined()
  })

  it('counts the password limit in bytes, as Supabase does', () => {
    const ascii72 = 'x'.repeat(72)
    expect(validateSignup({ ...good, password: ascii72, confirmPassword: ascii72 }).password).toBeUndefined()
    const emoji = '🔑'.repeat(19)                  // 19 characters, 76 bytes
    expect(validateSignup({ ...good, password: emoji, confirmPassword: emoji }).password)
      .toBe(MESSAGES.passwordTooLong)
  })

  it('does not trim the password', () => {
    // "  abcdef" is 8 characters with its spaces; trimming would make it too short.
    const spaced = '  abcdef'
    expect(validateSignup({ ...good, password: spaced, confirmPassword: spaced }).password).toBeUndefined()
  })

  it('says when the two passwords differ', () => {
    expect(validateSignup({ ...good, confirmPassword: 'correct-horse-2' }).confirmPassword)
      .toBe(MESSAGES.confirmMismatch)
  })
})

describe('serverFieldErrors', () => {
  it('puts FastAPI validation errors against the right fields', () => {
    const detail = [
      { loc: ['body', 'email'], msg: 'value is not a valid email address' },
      { loc: ['body', 'name'], msg: 'String should have at least 1 character' },
    ]
    expect(serverFieldErrors(detail)).toEqual({
      email: MESSAGES.emailInvalid,
      name: MESSAGES.nameMissing,
    })
  })

  it("shows Supabase's own reason when it refuses the password", () => {
    expect(serverFieldErrors({ field: 'password', message: 'Password should contain a number.' }))
      .toEqual({ password: 'Password should contain a number.' })
  })

  it('returns nothing for a plain message', () => {
    expect(serverFieldErrors('Too many sign-up attempts.')).toEqual({})
    expect(serverFieldErrors(null)).toEqual({})
  })
})
