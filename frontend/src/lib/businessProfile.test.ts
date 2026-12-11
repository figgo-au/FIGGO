import { describe, expect, it } from 'vitest'
import { EMPTY_PROFILE, cleanProfile, filledIn, logoProblem, validateProfile } from './businessProfile'

describe('about your business', () => {
  it('lets every field be empty', () => {
    expect(validateProfile(EMPTY_PROFILE)).toEqual({})
  })

  it('checks the website, the length of answers and the colours', () => {
    const errors = validateProfile({ ...EMPTY_PROFILE, website: 'not a site', about: 'x'.repeat(1001), colours: ['green'] })
    expect(Object.keys(errors).sort()).toEqual(['about', 'colours', 'website'])
    expect(validateProfile({ ...EMPTY_PROFILE, website: 'littlefig.com.au', colours: ['#0E4D3C'] })).toEqual({})
  })

  it('trims what it saves and keeps colours in one spelling', () => {
    expect(cleanProfile({ ...EMPTY_PROFILE, about: '  Cakes  ', colours: ['#0E4D3C'] }))
      .toMatchObject({ about: 'Cakes', colours: ['#0e4d3c'] })
  })

  it('counts what is filled in, never as a percentage', () => {
    expect(filledIn({ ...EMPTY_PROFILE, has_logo: true, about: 'Cakes' })).toEqual({ done: 2, of: 5 })
  })

  it('refuses a logo of the wrong kind or size', () => {
    expect(logoProblem({ type: 'image/gif', size: 10 })).toMatch(/PNG/)
    expect(logoProblem({ type: 'image/png', size: 6 * 1024 * 1024 })).toMatch(/5 MB/)
    expect(logoProblem({ type: 'image/png', size: 1000 })).toBeNull()
  })
})
