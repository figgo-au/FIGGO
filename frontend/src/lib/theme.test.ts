import { describe, expect, it } from 'vitest'
import { THEME_KEY, isDark, readChoice } from './theme'

const store = (value: string | null) => ({ getItem: (key: string) => (key === THEME_KEY ? value : null) })

describe('readChoice', () => {
  it('returns what was chosen before', () => {
    expect(readChoice(store('dark'))).toBe('dark')
    expect(readChoice(store('light'))).toBe('light')
    expect(readChoice(store('system'))).toBe('system')
  })

  it('matches the device when nothing, or nothing sensible, was saved', () => {
    expect(readChoice(store(null))).toBe('system')
    expect(readChoice(store('purple'))).toBe('system')
    expect(readChoice(undefined)).toBe('system')
  })

  it('matches the device when the browser refuses to read storage', () => {
    const blocked = { getItem: () => { throw new Error('SecurityError') } }
    expect(readChoice(blocked)).toBe('system')
  })
})

describe('isDark', () => {
  it('follows the choice, and the device only for "Match device"', () => {
    expect(isDark('dark', false)).toBe(true)
    expect(isDark('light', true)).toBe(false)
    expect(isDark('system', true)).toBe(true)
    expect(isDark('system', false)).toBe(false)
  })
})
