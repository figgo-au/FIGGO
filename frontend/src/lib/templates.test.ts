import { afterEach, describe, expect, it } from 'vitest'
import { requestPayload, validateChoices } from './listingChoices'
import { chooseLook, emptyChoices, piecesOf } from './planPieces'
import {
  BUILT_IN, categoriesFor, filterTemplates, findTemplate, getCatalogue, resetCatalogue, setCatalogue, templatesFor,
  type Catalogue, type Template,
} from './templates'

const t = (id: string, use: Template['use'], name: string, categories: string[] = [], blurb = ''): Template =>
  ({ id, kind: use === 'reel' ? 'reel' : 'picture', use, name, blurb, categories, example: null })

const catalogue: Catalogue = {
  categories: { food: 'Food & drink', beauty: 'Beauty & skincare', tech: 'Tech' },
  templates: [
    t('clean_studio', 'profile', 'Clean studio'),
    t('hero_poster', 'post', 'Hero poster', [], 'Big and bold'),
    t('cafe_table', 'post', 'Café table', ['food'], 'On a cafe table with coffee'),
    t('spa_calm', 'post', 'Spa calm', ['beauty'], 'Soft towels and stone'),
    t('golden_hour', 'post', 'Golden hour', [], 'Warm evening light'),
    t('slow_push_in', 'reel', 'Slow push-in'),
  ],
}

afterEach(resetCatalogue)

describe('the catalogue', () => {
  it('starts with the built-in templates, so saved plans still have names', () => {
    expect(getCatalogue()).toBe(BUILT_IN)
    expect(findTemplate('hero_poster')?.name).toBe('Hero poster')
    expect(templatesFor('reel').length).toBeGreaterThan(0)
  })

  it('is replaced by the one from the server', () => {
    setCatalogue(catalogue)
    expect(templatesFor('post').map(x => x.id)).toEqual(['hero_poster', 'cafe_table', 'spa_calm', 'golden_hour'])
    expect(findTemplate('nope')).toBeUndefined()
    expect(findTemplate(null)).toBeUndefined()
  })

  it('lists only the categories that have templates for the place', () => {
    setCatalogue(catalogue)
    expect(categoriesFor('post')).toEqual([['food', 'Food & drink'], ['beauty', 'Beauty & skincare']])
    expect(categoriesFor('reel')).toEqual([])
  })
})

describe('searching the gallery', () => {
  const posts = catalogue.templates.filter(x => x.use === 'post')
  const ids = (list: Template[]) => list.map(x => x.id)

  it('shows everything with no search', () => {
    expect(ids(filterTemplates(posts, {}, catalogue))).toEqual(ids(posts))
  })

  it('matches every word against the name, blurb and category names, any case', () => {
    expect(ids(filterTemplates(posts, { query: 'WARM light' }, catalogue))).toEqual(['golden_hour'])
    expect(ids(filterTemplates(posts, { query: 'skincare' }, catalogue))).toEqual(['spa_calm'])
    expect(ids(filterTemplates(posts, { query: 'warm towels' }, catalogue))).toEqual([])
  })

  it('keeps a category’s templates and those that suit anything', () => {
    expect(ids(filterTemplates(posts, { category: 'food' }, catalogue))).toEqual(['hero_poster', 'cafe_table', 'golden_hour'])
  })
})

describe('choosing a look', () => {
  const ok = (r: ReturnType<typeof chooseLook>) => { if ('full' in r) throw new Error(r.full); return r.choices }

  it('starts a plan with just that picture when nothing is planned', () => {
    const c = ok(chooseLook(emptyChoices(), 'golden_hour', 'instagram'))
    expect(piecesOf(c).map(p => [p.id, p.template])).toEqual([['instagram-1', 'golden_hour']])
    expect(validateChoices(c)).toEqual({})
    expect(requestPayload(c).reel).toBeNull()
  })

  it('starts a plan with just the reel', () => {
    const c = ok(chooseLook(emptyChoices(), 'slow_push_in', 'reel'))
    expect(piecesOf(c).map(p => [p.id, p.template])).toEqual([['reel', 'slow_push_in']])
  })

  it('adds to a place until it is full, without doubling a look', () => {
    let c = ok(chooseLook(emptyChoices(), 'golden_hour', 'instagram'))
    c = ok(chooseLook(c, 'golden_hour', 'instagram'))
    c = ok(chooseLook(c, 'hero_poster', 'instagram'))
    c = ok(chooseLook(c, 'cafe_table', 'instagram'))
    expect(c.pictures.instagram.templates).toEqual(['golden_hour', 'hero_poster', 'cafe_table'])
    const full = chooseLook(c, 'spa_calm', 'instagram')
    expect('full' in full && full.full).toMatch(/Instagram already has 3/)
  })

  it('replaces the profile image’s look, and the reel’s', () => {
    let c = ok(chooseLook(emptyChoices(), 'clean_studio', 'profile'))
    c = ok(chooseLook(c, 'flat_lay', 'profile'))
    expect(c.pictures.profile.templates).toEqual(['flat_lay'])
    c = ok(chooseLook(c, 'slow_push_in', 'reel'))
    c = ok(chooseLook(c, 'float', 'reel'))
    expect(c.reel.template).toBe('float')
  })

  it('gives Facebook its own picture instead of Instagram’s', () => {
    let c = ok(chooseLook(emptyChoices(), 'golden_hour', 'instagram'))
    c.pictures.facebook = { on: true, templates: [], note: '', logo: false, sameAsInstagram: true }
    c = ok(chooseLook(c, 'hero_poster', 'facebook'))
    expect(c.pictures.facebook).toMatchObject({ on: true, sameAsInstagram: false, templates: ['hero_poster'] })
  })

  it('leaves the plan it was given alone', () => {
    const before = emptyChoices()
    chooseLook(before, 'golden_hour', 'instagram')
    expect(before).toEqual(emptyChoices())
  })
})
