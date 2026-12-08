import { describe, expect, it } from 'vitest'
import {
  CAPTION_MAX, captionProblem, canEdit, canPublish, canRetry, filterCounts, filterFrom, inFilter, matchesSearch,
  nextStep, nothingShown, postStatus, publicationStatus, publishQuestion, retryPlatforms,
  type Post, type PostStatus, type Publication,
} from './posts'

const pub = (over: Partial<Publication>): Publication =>
  ({ platform: 'instagram', status: 'published', url: null, error: null, practice: false, ...over })

const post = (over: Partial<Post>): Post => ({
  id: 'p1', product_id: 'x1', caption: 'Fresh scones', status: 'draft', approved_at: null,
  created_at: '2026-11-28T03:00:00Z', practice: true, publications: [],
  media: { kind: 'photo', id: 'ph1', type: 'image', url: '/api/posts/p1/media' }, ...over,
})

describe('postStatus', () => {
  it('says a practice post was only practice, never plain "Published"', () => {
    const shown = postStatus(post({ status: 'published', publications: [pub({ practice: true })] }))
    expect(shown).toEqual({ label: 'Published (practice)', tone: 'neutral' })
  })

  it('says Published only when a platform really published it', () => {
    expect(postStatus(post({ status: 'published', publications: [pub({ practice: false })] })))
      .toEqual({ label: 'Published', tone: 'good' })
  })

  it('names every other status in words', () => {
    expect(postStatus(post({ status: 'draft' })).label).toBe('Draft')
    expect(postStatus(post({ status: 'approved' })).label).toBe('Approved, not published')
    expect(postStatus(post({ status: 'publishing' })).label).toBe('Publishing…')
    expect(postStatus(post({ status: 'partial' }))).toEqual({ label: 'Partly published', tone: 'attention' })
    expect(postStatus(post({ status: 'failed' }))).toEqual({ label: "Didn't publish", tone: 'problem' })
  })
})

describe('publicationStatus', () => {
  it('marks a practice platform as practice', () => {
    expect(publicationStatus(pub({ practice: true })).label).toBe('Published (practice)')
    expect(publicationStatus(pub({ practice: false })).label).toBe('Published')
  })

  it('treats waiting and processing as publishing, and failed as a problem', () => {
    expect(publicationStatus(pub({ status: 'processing' })).label).toBe('Publishing…')
    expect(publicationStatus(pub({ status: 'pending' })).label).toBe('Publishing…')
    expect(publicationStatus(pub({ status: 'failed' })).tone).toBe('problem')
  })
})

describe('what the owner can do', () => {
  it('edits only a draft, publishes only an approved post, retries only what failed', () => {
    expect([canEdit(post({ status: 'draft' })), canEdit(post({ status: 'approved' }))]).toEqual([true, false])
    expect([canPublish(post({ status: 'approved' })), canPublish(post({ status: 'draft' }))]).toEqual([true, false])
    expect(['partial', 'failed', 'published', 'approved'].map(s => canRetry(post({ status: s as Post['status'] }))))
      .toEqual([true, true, false, false])
  })

  it('retries only the platforms that did not publish', () => {
    const p = post({ status: 'partial', publications: [pub({ platform: 'facebook', status: 'failed' }), pub({ platform: 'instagram' })] })
    expect(retryPlatforms(p)).toEqual(['facebook'])
  })
})

describe('captionProblem', () => {
  it('needs some words, and no more than Instagram allows', () => {
    expect(captionProblem('   ')).toBe('Write a caption.')
    expect(captionProblem('a'.repeat(CAPTION_MAX))).toBeNull()
    expect(captionProblem('a'.repeat(CAPTION_MAX + 1))).toMatch(/2,200 characters/)
  })
})

describe('publishQuestion', () => {
  it('names exactly where it goes and says when it is only practice', () => {
    expect(publishQuestion(['@wren.realty on Instagram'], true)).toMatch(/practice mode: nothing will really be posted/)
    expect(publishQuestion(['@wren.realty on Instagram', 'Wren Realty on Facebook'], false))
      .toBe('Publish this post now to @wren.realty on Instagram and Wren Realty on Facebook? It goes live straight away.')
  })
})

describe('the Posts list filters', () => {
  const every: PostStatus[] = ['draft', 'approved', 'publishing', 'published', 'partial', 'failed']
  const all = every.map((status, i) => post({ id: `p${i}`, status }))

  it('puts each status in All and exactly one other filter', () => {
    for (const p of all) {
      expect(inFilter(p, 'all')).toBe(true)
      expect((['waiting', 'published', 'problems'] as const).filter(f => inFilter(p, f))).toHaveLength(1)
    }
  })
  it('counts what needs the owner, what went out and what went wrong', () => {
    expect(filterCounts(all)).toEqual({ all: 6, waiting: 2, published: 2, problems: 2 })
    expect(filterCounts([])).toEqual({ all: 0, waiting: 0, published: 0, problems: 0 })
    expect(inFilter(post({ status: 'draft' }), 'waiting')).toBe(true)
    expect(inFilter(post({ status: 'approved' }), 'waiting')).toBe(true)
    expect(inFilter(post({ status: 'partial' }), 'problems')).toBe(true)
  })
})

describe('matchesSearch', () => {
  const p = post({ caption: 'Fresh scones,\nstraight from the oven' })
  it('finds the listing name or the caption, ignoring case and spacing', () => {
    expect(matchesSearch(p, 'Morning Bakes', 'morning')).toBe(true)
    expect(matchesSearch(p, 'Morning Bakes', 'SCONES')).toBe(true)
    expect(matchesSearch(p, undefined, 'scones, straight')).toBe(true)
    expect(matchesSearch(p, 'Morning Bakes', '  ')).toBe(true)
  })
  it('misses what is in neither', () => {
    expect(matchesSearch(p, 'Morning Bakes', 'candle')).toBe(false)
  })
})

describe('nextStep', () => {
  it('says the next thing to do, with Publish as the main action', () => {
    expect(nextStep(post({ status: 'draft' }))).toEqual({ label: 'Check it', main: false })
    expect(nextStep(post({ status: 'approved' }))).toEqual({ label: 'Publish', main: true })
    expect(nextStep(post({ status: 'failed' })).label).toBe('Try again')
    expect(nextStep(post({ status: 'partial' })).label).toBe('Try again')
    expect(nextStep(post({ status: 'published' })).label).toBe('Open')
    expect(nextStep(post({ status: 'publishing' })).label).toBe('Open')
  })
})

describe('nothingShown', () => {
  it('says why the list is empty', () => {
    expect(nothingShown('all', ' scone ')).toBe('No posts match "scone".')
    expect(nothingShown('problems', '')).toMatch(/^No problems/)
    expect(nothingShown('waiting', '')).toMatch(/^Nothing needs you/)
  })
})

describe('filterFrom', () => {
  it('reads the filter from the address, anything else is All', () => {
    expect(filterFrom('waiting')).toBe('waiting')
    expect(filterFrom('problems')).toBe('problems')
    expect(filterFrom(null)).toBe('all')
    expect(filterFrom('constructor')).toBe('all')
    expect(filterFrom('WAITING')).toBe('all')
  })
})
