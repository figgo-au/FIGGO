import { describe, expect, it } from 'vitest'
import { CATEGORIES } from './businessSetup'
import { CAMPAIGN_IDEAS, PREVIEW_REPLY, campaignIdeas } from './campaignIdeas'

describe('campaign ideas', () => {
  it('has four for every kind of business', () => {
    for (const { value } of CATEGORIES) expect(campaignIdeas(value)).toHaveLength(4)
  })

  it('gives a real estate business listings, a rental and Christmas', () => {
    const titles = campaignIdeas('real_estate').map(idea => idea.title)
    expect(titles).toEqual(['New listing', 'Room for rent', 'Christmas offer', 'Just sold'])
  })

  it('falls back to the general ideas for a kind it does not know', () => {
    expect(campaignIdeas('nope' as never)).toBe(CAMPAIGN_IDEAS.other)
  })

  it('never invents a figure, and keeps each title unique within a business', () => {
    for (const ideas of Object.values(CAMPAIGN_IDEAS)) {
      for (const idea of ideas) expect(`${idea.title} ${idea.prompt}`).not.toMatch(/[\d%$]/)
      expect(new Set(ideas.map(idea => idea.title)).size).toBe(ideas.length)
    }
  })

  it('says plainly that it is a preview and nothing is posted', () => {
    expect(PREVIEW_REPLY).toMatch(/preview/i)
    expect(PREVIEW_REPLY).toMatch(/before anything is posted/)
  })
})
