import { describe, expect, it } from 'vitest'
import { APP_HOME } from '@/config/nav'
import { getStartedTo } from './getStarted'

describe('where Get started goes', () => {
  it('takes someone logged in into the app, not to sign-up', () => {
    expect(getStartedTo({ email: 'sam@example.com', name: 'Sam' })).toBe(APP_HOME)
    expect(APP_HOME).not.toBe('/signup')
  })

  it('takes someone not logged in to the log-in form first', () => {
    expect(getStartedTo(null)).toBe('/login')
  })

  it('uses the log-in form while it is still finding out who is there', () => {
    expect(getStartedTo(undefined)).toBe('/login')
  })
})
