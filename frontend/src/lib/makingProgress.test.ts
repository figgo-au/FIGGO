import { describe, expect, it } from 'vitest'
import { percentDone, runningLate, stepWords } from './makingProgress'

describe('making progress', () => {
  it('climbs steadily to 85% by the usual time, then never past 95%', () => {
    expect(percentDone(0, 40)).toBe(0)
    expect(percentDone(20, 40)).toBe(43)
    expect(percentDone(40, 40)).toBe(85)
    expect(percentDone(80, 40)).toBeLessThan(95)
    expect(percentDone(10_000, 40)).toBe(95)
  })

  it('says what it is doing', () => {
    expect(stepWords('video', 0)).toBe('Studying your product photos')
    expect(stepWords('video', 95)).toBe('Almost there')
    expect(stepWords('image', 50)).toBe('Getting the light right')
  })
})

describe('runningLate', () => {
  it('says so only well past the usual time', () => {
    expect(runningLate(70, 40)).toBe(false)
    expect(runningLate(81, 40)).toBe(true)
    expect(runningLate(10, 0)).toBe(false)
  })
})
