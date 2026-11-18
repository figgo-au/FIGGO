import { describe, expect, it } from 'vitest'
import { checkDates, choiceFrom, daysIn, isDay, periodQuery, searchFor, withPeriod } from './period'

// Today is 18 Nov 2026 in Sydney; the server allows starts from 20 Nov 2025 and 90 days.
const LIMITS = { earliest: '2025-11-20', latest: '2026-11-18', max_days: 90 }

describe('the period in the address', () => {
  it('passes on only the period, as written, for the server to check', () => {
    expect(periodQuery('?range=7d')).toBe('?range=7d')
    expect(periodQuery('?from=2026-10-01&to=2026-10-31&tab=x')).toBe('?from=2026-10-01&to=2026-10-31')
    expect(periodQuery('?range=1y')).toBe('?range=1y')
    expect(periodQuery('')).toBe('')
    expect(periodQuery('?tab=x')).toBe('')
  })

  it('keeps the period when moving to another insights page', () => {
    expect(withPeriod('/insights/facebook', '?range=90d')).toBe('/insights/facebook?range=90d')
    expect(withPeriod('/insights', '')).toBe('/insights')
  })

  it('gives the default period no address, so 30 days and "clear" are the same page', () => {
    expect(searchFor(null)).toBe('')
    expect(searchFor({ kind: 'preset', name: '30d' })).toBe('')
    expect(searchFor({ kind: 'preset', name: '7d' })).toBe('?range=7d')
    expect(searchFor({ kind: 'custom', from: '2026-10-01', to: '2026-10-31' })).toBe('?from=2026-10-01&to=2026-10-31')
  })

  it('reads back what was chosen', () => {
    expect(choiceFrom('')).toBeNull()
    expect(choiceFrom('?range=30d')).toBeNull()
    expect(choiceFrom('?range=90d')).toEqual({ kind: 'preset', name: '90d' })
    expect(choiceFrom('?from=2026-10-01&to=2026-10-31')).toEqual({ kind: 'custom', from: '2026-10-01', to: '2026-10-31' })
    expect(choiceFrom('?from=2026-10-01')).toEqual({ kind: 'custom', from: '2026-10-01', to: '' })
    expect(choiceFrom('?range=1y')).toBeNull()          // the server refuses it and says why
  })
})

describe('own dates', () => {
  it('reads only real calendar days', () => {
    expect(isDay('2026-10-31')).toBe(true)
    expect(isDay('2026-02-30')).toBe(false)
    expect(isDay('31/10/2026')).toBe(false)
    expect(isDay('')).toBe(false)
  })

  it('counts both ends', () => {
    expect(daysIn('2026-11-18', '2026-11-18')).toBe(1)
    expect(daysIn('2026-08-21', '2026-11-18')).toBe(90)
    // A daylight-saving change inside the period doesn't change the count.
    expect(daysIn('2026-09-30', '2026-10-06')).toBe(7)
  })

  it('accepts a usable period', () => {
    expect(checkDates('2026-10-01', '2026-10-31', LIMITS)).toBeNull()
    expect(checkDates('2026-11-18', '2026-11-18', LIMITS)).toBeNull()
    expect(checkDates('2026-08-21', '2026-11-18', LIMITS)).toBeNull()       // exactly 90 days
    expect(checkDates('2025-11-20', '2025-11-30', LIMITS)).toBeNull()       // the earliest start
  })

  it.each([
    ['', '2026-10-31', 'Choose both a start date and an end date.'],
    ['2026-10-01', '', 'Choose both a start date and an end date.'],
    ['2026-02-30', '2026-03-05', "The start date isn't a date we can read. Use the calendar to pick one."],
    ['2026-10-01', '2026-13-01', "The end date isn't a date we can read. Use the calendar to pick one."],
    ['2026-10-31', '2026-10-01', 'The start date must be on or before the end date.'],
    ['2026-11-10', '2026-11-19', "The end date can't be after today."],
    ['2025-11-19', '2025-11-30', "The start date can't be earlier than 20 Nov 2025."],
    ['2026-08-20', '2026-11-18', 'Choose a period of 90 days or fewer.'],
  ])('refuses %s to %s with a reason', (from, to, message) => {
    expect(checkDates(from, to, LIMITS)).toBe(message)
  })
})
