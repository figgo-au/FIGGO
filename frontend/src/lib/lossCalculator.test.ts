import { describe, expect, it } from 'vitest'
import { EMPTY, EXAMPLE, lossFigures, num } from './lossCalculator'

// The landing page's Loss Calculator sums (lossCalculator.ts). Every figure is the visitor's own.

describe('num', () => {
  it('reads money, percentages and spaces', () => {
    expect(num('$1,200')).toBe(1200)
    expect(num(' 45 ')).toBe(45)
    expect(num('12.5%')).toBe(12.5)
  })
  it('treats blank, negative and nonsense as not entered', () => {
    expect(num('')).toBeNull()
    expect(num('-3')).toBeNull()
    expect(num('abc')).toBeNull()
  })
  it('keeps a real zero', () => {
    expect(num('0')).toBe(0)
  })
})

describe('lossFigures', () => {
  it('shows nothing until figures are entered', () => {
    const f = lossFigures(EMPTY)
    expect(f.hoursYear).toBeNull()
    expect(f.todayYear).toBeNull()
    expect(f.difference).toBeNull()
    expect(f.todayParts).toEqual([])
  })

  it('works out the yearly time and its value from the person\'s own figures', () => {
    const f = lossFigures({ ...EMPTY, hoursWeek: '5', hourValue: '45', weeks: '48' })
    expect(f.hoursYear).toBe(240)
    expect(f.timeYear).toBe(10800)
    expect(f.todayYear).toBe(10800)
    expect(f.todayParts).toEqual(['time'])
  })

  it('adds outside help, and says which parts are in the total', () => {
    const f = lossFigures(EXAMPLE)
    expect(f.outsideYear).toBe(3000)
    expect(f.todayYear).toBe(13800)
    expect(f.todayParts).toEqual(['time', 'outside'])
  })

  it('counts outside help alone when no time is entered, but never compares it to FIGGO', () => {
    const f = lossFigures({ ...EMPTY, outsideMonth: '300', stillHoursWeek: '1', planMonth: '99' })
    expect(f.todayYear).toBe(3600)
    expect(f.todayParts).toEqual(['outside'])
    expect(f.withFiggoYear).toBeNull()
    expect(f.difference).toBeNull()
  })

  it('compares with FIGGO only when the plan and the time still spent are both entered', () => {
    const noPlan = lossFigures(EXAMPLE)
    expect(noPlan.planYear).toBeNull()
    expect(noPlan.difference).toBeNull()
    expect(noPlan.hoursBackYear).toBe(192)

    const f = lossFigures({ ...EXAMPLE, planMonth: '150' })
    expect(f.stillTimeYear).toBe(2160)
    expect(f.planYear).toBe(1800)
    expect(f.withFiggoYear).toBe(3960)
    expect(f.difference).toBe(9840)
  })

  it('shows a negative difference honestly when FIGGO would cost more', () => {
    const f = lossFigures({ ...EMPTY, hoursWeek: '1', hourValue: '20', weeks: '52', stillHoursWeek: '1', planMonth: '200' })
    expect(f.difference).toBe(-2400)
  })

  it('works out money from the exact hours, not the rounded hours shown', () => {
    // 1.33 h x 52 weeks = 69.16 h, shown as 69.2; at $50 that is $3,458, not $3,460.
    const f = lossFigures({ ...EMPTY, hoursWeek: '1.33', hourValue: '50', weeks: '52' })
    expect(f.hoursYear).toBe(69.2)
    expect(f.timeYear).toBe(3458)
  })

  it('reads money typed with a dollar sign or commas the same as the plain number', () => {
    const plain = lossFigures({ ...EMPTY, hoursWeek: '5', hourValue: '45', weeks: '48', outsideMonth: '1200' })
    const typed = lossFigures({ ...EMPTY, hoursWeek: '5', hourValue: '$45', weeks: '48', outsideMonth: '$1,200' })
    expect(typed).toEqual(plain)
    expect(typed.todayYear).toBe(10800 + 14400)
  })

  it('gives negative hours back when more time would be spent with FIGGO, for the page to word', () => {
    const f = lossFigures({ ...EMPTY, hoursWeek: '1', weeks: '52', stillHoursWeek: '2' })
    expect(f.hoursBackYear).toBe(-52)
  })

  it('keeps cents in the sums, so a year of a monthly amount is exact', () => {
    expect(lossFigures({ ...EMPTY, outsideMonth: '99.95' }).outsideYear).toBe(1199.4)
    expect(lossFigures({ ...EMPTY, planMonth: '49.99' }).planYear).toBe(599.88)
  })

  it('refuses impossible weeks', () => {
    expect(lossFigures({ ...EXAMPLE, weeks: '60' }).hoursYear).toBeNull()
    expect(lossFigures({ ...EXAMPLE, weeks: '0' }).hoursYear).toBeNull()
  })
})
