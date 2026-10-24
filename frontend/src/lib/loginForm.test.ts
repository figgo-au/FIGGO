import { describe, expect, it } from 'vitest'
import { LOGIN_MESSAGES, validateLogin } from './loginForm'

describe('validateLogin', () => {
  it('accepts an email and a password', () => {
    expect(validateLogin({ email: 'priya@example.com', password: 'x' })).toEqual({})
  })

  it('asks for both when both are missing', () => {
    expect(validateLogin({ email: '', password: '' })).toEqual({
      email: LOGIN_MESSAGES.emailMissing,
      password: LOGIN_MESSAGES.passwordMissing,
    })
  })

  it('treats an email of only spaces as missing, and ignores spaces around one', () => {
    expect(validateLogin({ email: '   ', password: 'x' }).email).toBe(LOGIN_MESSAGES.emailMissing)
    expect(validateLogin({ email: ' priya@example.com ', password: 'x' }).email).toBeUndefined()
  })

  it('refuses an email that is not an email', () => {
    expect(validateLogin({ email: 'priya@', password: 'x' }).email).toBe(LOGIN_MESSAGES.emailInvalid)
  })

  it('has no length rules for the password, and does not trim it', () => {
    expect(validateLogin({ email: 'priya@example.com', password: ' ' }).password).toBeUndefined()
  })
})
