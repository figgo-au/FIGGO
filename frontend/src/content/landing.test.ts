import { describe, expect, it } from 'vitest'
import { getStartedTo } from '@/lib/getStarted'
import * as landing from './landing'
import { BUSINESS_TYPES, CLOSING, DEMO, FAQ, FEATURES, HERO, KNOWN_PAGES, LOSS_CALCULATOR_PAGE, NAV, STATUS_LABEL, STEPS, TRUST } from './landing'

// Every string on the page, wherever it sits in the content file.
function allText(value: unknown): string[] {
  if (typeof value === 'string') return [value]
  if (Array.isArray(value)) return value.flatMap(allText)
  if (value && typeof value === 'object') return Object.values(value).flatMap(allText)
  return []
}
const words = allText(Object.values(landing))

describe('the landing page copy', () => {
  it('has no numbers: no prices, percentages, counts or results', () => {
    expect(words.filter(w => /\d|%|\$/.test(w) && !w.startsWith('/') && !w.startsWith('#'))).toEqual([])
  })

  it('never says "small business"', () => {
    expect(words.filter(w => /small business/i.test(w))).toEqual([])
  })

  it('writes FIGGO in capitals', () => {
    expect(words.filter(w => /\bfiggo\b/i.test(w) && !/\bFIGGO\b/.test(w))).toEqual([])
  })

  it('stays out of the directory and marketplace, which are not in the agreed scope', () => {
    expect(words.filter(w => /directory|marketplace|discover (amazing )?businesses|explore businesses/i.test(w))).toEqual([])
  })

  it('says for each feature whether it is available yet', () => {
    for (const f of FEATURES) expect(Object.keys(STATUS_LABEL)).toContain(f.status)
    expect(new Set(FEATURES.map(f => f.key)).size).toBe(FEATURES.length)
  })

  it('describes the product in the future tense while nothing is available', () => {
    if (FEATURES.every(f => f.status === 'coming_soon')) expect(HERO.body).toMatch(/\bwill\b/)
  })

  it('introduces the demo video as a concept preview while nothing is available', () => {
    if (FEATURES.every(f => f.status === 'coming_soon')) {
      expect(DEMO.note).toMatch(/concept preview/i)
      expect(DEMO.note).toMatch(/in development/i)
      expect(DEMO.label).toMatch(/concept preview/i)
    }
  })
})

describe('the landing page links', () => {
  it('lead only to pages that exist', () => {
    // Get started (the hero and the closing panel): the app's home or the log-in form.
    for (const me of [undefined, null, { email: 'sam@example.com', name: 'Sam' }]) {
      expect(KNOWN_PAGES).toContain(getStartedTo(me))
    }
    expect(HERO.primary.label).toBe(CLOSING.cta.label)
  })

  it('jump only to sections the landing page has, or to pages that exist', () => {
    const sections = ['#how-it-works', '#features', '#faq']
    expect(sections).toContain(HERO.secondary.href)
    for (const link of NAV) {
      if (link.to.startsWith('/#')) expect(sections).toContain(link.to.slice(1))
      else expect(KNOWN_PAGES).toContain(link.to)
    }
    expect(NAV.map(n => n.to)).toContain(LOSS_CALCULATOR_PAGE)
  })

  it('has content in every section', () => {
    for (const list of [BUSINESS_TYPES, STEPS, FEATURES, TRUST, FAQ]) expect(list.length).toBeGreaterThan(0)
    for (const step of STEPS) expect(step.points.length).toBeGreaterThan(0)
  })
})
