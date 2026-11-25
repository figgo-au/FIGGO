import { describe, expect, it } from 'vitest'
import { kindName, whatsWorking } from './highlights'
import type { Group, Highlight, PlatformCard, Post } from './insights'

// The sentences Kalam approved on 9 Nov, checked word for word.
const SYDNEY = 'Australia/Sydney'
const empty: Group = { posts_ready: 0, posts_counting: 0, totals: {} }

function card(highlights: Highlight[], overrides: Partial<PlatformCard> = {}): PlatformCard {
  return {
    platform: 'instagram', state: 'ready', message: null,
    groups: { all: { posts_ready: 5, posts_counting: 0, totals: { views: 64 } }, figgo: empty, elsewhere: empty },
    account: { scope: 'whole_account', figures: {}, up_to: null },
    highlights, last_updated: null, delayed: false, truncated: false, fetched_at: null,
    stale_since: null, stale_reason: null, notes: [], ...overrides,
  }
}

const bestPost: Post = {
  post_id: 'p2', published_at: '2026-11-02T01:30:00Z', url: null, media_type: 'image', caption: null, thumbnail: null,
  origin: 'figgo', state: 'ready', metrics: { views: 40 }, last_updated: null,
}

function fact(kind: Highlight['kind'], overrides: Partial<Highlight> = {}): Highlight {
  return { kind, enough: true, needed: 0, post: null, best: null, usual: null, times: null, sides: [], winner: null, ...overrides }
}

const lines = (c: PlatformCard) => whatsWorking(c, SYDNEY)
const sentence = (c: PlatformCard) => lines(c).map(l => (l.lead ? `${l.lead} ${l.text}` : l.text))

describe('best post', () => {
  it('names the post and how far ahead it is when the lead is clear', () => {
    const c = card([fact('best_post', { post: bestPost, best: 40, usual: 6, times: 6.7 })])
    expect(lines(c)).toEqual([{
      key: 'best_post',
      lead: 'Your best post: your photo from 2 Nov, with 40 views.',
      text: "That's about 6.7 times your usual 6.",
      post: bestPost,
    }])
  })

  it('gives the day in the viewer\'s time zone', () => {
    // 2 Nov 1:30 UTC is 2 Nov in Sydney; 1 Nov 20:00 UTC is already 2 Nov there too.
    const late = { ...bestPost, published_at: '2026-11-01T20:00:00Z' }
    expect(lines(card([fact('best_post', { post: late, best: 40, usual: 6, times: 6.7 })]))[0].lead).toContain('from 2 Nov')
  })

  it('shows a whole number of times without a decimal', () => {
    const c = card([fact('best_post', { post: bestPost, best: 30, usual: 10, times: 3 })])
    expect(lines(c)[0].text).toBe("That's about 3 times your usual 10.")
  })

  it('leaves out the day and kind it does not know', () => {
    const unknown = { ...bestPost, published_at: null, media_type: null }
    const c = card([fact('best_post', { post: unknown, best: 40, usual: 6, times: 6.7 })])
    expect(lines(c)[0].lead).toBe('Your best post: your post, with 40 views.')
  })

  it('gives both numbers plainly when the lead is not clear', () => {
    const c = card([fact('best_post', { post: bestPost, best: 12, usual: 5, times: null })])
    expect(sentence(c)).toEqual(['Your best post got 12 views. Most of your posts get about 5.'])
    expect(lines(c)[0].lead).toBeNull()
  })

  it('rounds a half-way usual to a whole number of views', () => {
    const c = card([fact('best_post', { post: bestPost, best: 12, usual: 3.5, times: null })])
    expect(sentence(c)[0]).toBe('Your best post got 12 views. Most of your posts get about 4.')
  })

  it('asks for the posts it still needs', () => {
    expect(sentence(card([fact('best_post', { enough: false, needed: 2 })]))).toEqual(["Publish 2 more posts to see what's working."])
  })

  it('says "Publish", never "Post 4 more" (read as "post number 4"), and one post in the singular', () => {
    expect(sentence(card([fact('best_post', { enough: false, needed: 1 })]))).toEqual(["Publish 1 more post to see what's working."])
    expect(sentence(card([fact('best_post', { enough: false, needed: 4 })]))[0]).not.toMatch(/^Post /)
  })

  it('carries the post it talks about, so the page can show it', () => {
    expect(lines(card([fact('best_post', { post: bestPost, best: 40, usual: 6, times: 6.7 })]))[0].post).toBe(bestPost)
    expect(lines(card([fact('best_post', { post: bestPost, best: 12, usual: 5 })]))[0].post).toBe(bestPost)
    expect(lines(card([fact('best_post', { enough: false, needed: 2 })]))[0].post).toBeUndefined()
  })

  it('counts posts still being counted as on their way, not missing', () => {
    const counting = { all: { posts_ready: 2, posts_counting: 1, totals: {} }, figgo: empty, elsewhere: empty }
    expect(sentence(card([fact('best_post', { enough: false, needed: 3 })], { groups: counting })))
      .toEqual(["Publish 2 more posts to see what's working."])
    const enoughOnTheWay = { ...counting, all: { posts_ready: 2, posts_counting: 3, totals: {} } }
    expect(sentence(card([fact('best_post', { enough: false, needed: 3 })], { groups: enoughOnTheWay })))
      .toEqual(['Check back once your new posts have been counted.'])
  })
})

describe('kinds of post', () => {
  const sides = [{ name: 'carousel', posts: 3, usual: 35 }, { name: 'image', posts: 3, usual: 6 }]

  it('names the kind that gets more views, with both numbers', () => {
    const c = card([fact('post_types', { sides, winner: 'carousel' })])
    expect(lines(c)).toEqual([{
      key: 'post_types', lead: 'Your carousels get more views:', text: 'usually 35, against 6 for photos.',
    }])
  })

  it('says there is no clear difference yet when there isn\'t', () => {
    const close = [{ name: 'image', posts: 10, usual: 5 }, { name: 'carousel', posts: 6, usual: 3.5 }]
    expect(sentence(card([fact('post_types', { sides: close })]))).toEqual([
      'No clear difference yet between your photos (usually 5 views) and carousels (usually 4).',
    ])
  })

  it('compares the top two when there are more kinds', () => {
    const three = [{ name: 'video', posts: 3, usual: 41 }, { name: 'carousel', posts: 3, usual: 36 },
      { name: 'image', posts: 3, usual: 3 }, { name: 'reel', posts: 1, usual: null }]
    expect(sentence(card([fact('post_types', { sides: three })]))[0]).toContain('your videos (usually 41 views) and carousels (usually 36)')
  })

  it('suggests other kinds when every recent post is the same kind', () => {
    const c = card([fact('post_types', { enough: false, needed: 3, sides: [{ name: 'image', posts: 4, usual: 5 }] })])
    expect(sentence(c)).toEqual(['All your recent posts are photos. Try a few carousels or reels to compare.'])
  })

  it('suggests what Facebook has, not what Instagram has', () => {
    const c = card([fact('post_types', { enough: false, needed: 3, sides: [{ name: 'image', posts: 3, usual: 12 }] })],
      { platform: 'facebook' })
    expect(sentence(c)).toEqual(['All your recent posts are photos. Try a few videos or reels to compare.'])
  })

  it('stays quiet while there are too few posts of any kind (the best-post line already asks)', () => {
    const few = [{ name: 'image', posts: 2, usual: null }]
    expect(lines(card([fact('post_types', { enough: false, needed: 3, sides: few })]))).toEqual([])
    const two = [{ name: 'image', posts: 4, usual: 5 }, { name: 'carousel', posts: 1, usual: null }]
    expect(lines(card([fact('post_types', { enough: false, needed: 2, sides: two })]))).toEqual([])
  })
})

describe('made through FIGGO vs made elsewhere', () => {
  const sides = (figgo: number, elsewhere: number) => [
    { name: 'figgo', posts: 3, usual: figgo }, { name: 'elsewhere', posts: 3, usual: elsewhere }]

  it('gives both numbers when one is clearly ahead, whichever it is', () => {
    expect(sentence(card([fact('origins', { sides: sides(35, 6), winner: 'figgo' })]))).toEqual([
      'Posts made through FIGGO usually get 35 views; posts made elsewhere about 6.',
    ])
    expect(sentence(card([fact('origins', { sides: sides(6, 35), winner: 'elsewhere' })]))).toEqual([
      'Posts made through FIGGO usually get 6 views; posts made elsewhere about 35.',
    ])
  })

  it('says they are about the same when neither is clearly ahead', () => {
    expect(sentence(card([fact('origins', { sides: sides(12, 9) })]))).toEqual([
      'Posts made through FIGGO and elsewhere get about the same views.',
    ])
  })
})

describe('the section', () => {
  it('keeps the server\'s order', () => {
    const c = card([
      fact('best_post', { post: bestPost, best: 12, usual: 5 }),
      fact('post_types', { sides: [{ name: 'image', posts: 3, usual: 5 }, { name: 'carousel', posts: 3, usual: 4 }] }),
      fact('origins', { sides: [{ name: 'figgo', posts: 3, usual: 5 }, { name: 'elsewhere', posts: 3, usual: 4 }] }),
    ])
    expect(lines(c).map(l => l.key)).toEqual(['best_post', 'post_types', 'origins'])
  })

  it('says nothing about a kind of fact it does not know', () => {
    const odd = { ...fact('best_post'), kind: 'something_new' } as unknown as Highlight
    expect(lines(card([odd]))).toEqual([])
  })

  it('is empty when the card has no facts', () => {
    expect(lines(card([]))).toEqual([])
  })
})

describe('kind names', () => {
  it.each([
    ['image', 'photo', 'photos'], ['carousel', 'carousel', 'carousels'], ['video', 'video', 'videos'],
    ['reel', 'reel', 'reels'], ['story', 'story post', 'story posts'], [null, 'post', 'posts'],
  ])('%s is a %s', (kind, one, many) => {
    expect(kindName(kind)).toBe(one)
    expect(kindName(kind, true)).toBe(many)
  })
})
