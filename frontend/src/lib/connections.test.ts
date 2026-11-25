import { describe, expect, it } from 'vitest'
import { PLATFORM_HINT, linkButtonText, pageDetail, statusText, type Instagram } from './connections'

const ig = (over: Partial<Instagram>): Instagram => ({ status: 'not_linked', handle: null, error: null, ...over })

describe('statusText', () => {
  it('names the linked account', () => {
    expect(statusText(ig({ status: 'connected', handle: 'wren.realty' }))).toBe('Linked as @wren.realty')
  })

  it('says when nothing is linked, including after a failed try', () => {
    expect(statusText(ig({ status: 'not_linked' }))).toBe('Not linked')
    expect(statusText(ig({ status: 'error', error: 'You didn’t give FIGGO permission.' }))).toBe('Not linked')
  })

  it('says when signing in on Instagram was left unfinished', () => {
    expect(statusText(ig({ status: 'pending' }))).toMatch(/didn’t finish/)
  })

  it('names the account that was disconnected', () => {
    expect(statusText(ig({ status: 'disconnected', handle: 'wren.realty' })))
      .toBe('Disconnected. @wren.realty is no longer linked.')
  })
})

describe('linkButtonText', () => {
  it('offers to try again after a try that didn’t finish', () => {
    expect(linkButtonText('pending')).toBe('Try again')
    expect(linkButtonText('error')).toBe('Try again')
  })

  it('offers to link otherwise', () => {
    expect(linkButtonText('not_linked')).toBe('Link Instagram')
    expect(linkButtonText('disconnected')).toBe('Link Instagram')
  })
})

describe('Facebook Pages (M4)', () => {
  it('names a linked Page by its name, not as a handle', () => {
    expect(statusText(ig({ status: 'connected', handle: 'Wren Realty' }), 'facebook')).toBe('Linked: Wren Realty')
    expect(statusText(ig({ status: 'disconnected', handle: 'Wren Realty' }), 'facebook'))
      .toBe('Disconnected. Wren Realty is no longer linked.')
  })

  it('says which platform a sign-in didn’t finish on', () => {
    expect(statusText(ig({ status: 'pending' }), 'facebook')).toMatch(/on Facebook didn’t finish/)
  })

  it('offers to link Facebook', () => {
    expect(linkButtonText('not_linked', 'facebook')).toBe('Link Facebook')
    expect(linkButtonText('error', 'facebook')).toBe('Try again')
  })
})

describe('Choosing a Facebook Page on FIGGO’s own list (25 Nov)', () => {
  it('asks for the Page once Facebook’s sign-in is done', () => {
    expect(statusText(ig({ status: 'choose_page' }), 'facebook')).toBe('Signed in on Facebook. Now choose the Page to link.')
  })

  it('describes a Page by its @name and category, leaving out what Facebook didn’t give', () => {
    const page = { id: '1', name: 'Wren Realty', username: 'wrenrealty', category: 'Real estate agent' }
    expect(pageDetail(page)).toBe('@wrenrealty · Real estate agent')
    expect(pageDetail({ ...page, username: '' })).toBe('Real estate agent')
    expect(pageDetail({ ...page, category: '' })).toBe('@wrenrealty')
    expect(pageDetail({ ...page, username: '', category: '' })).toBe('')
  })

  it('tells the owner they choose the Page after signing in', () => {
    expect(PLATFORM_HINT.facebook).toMatch(/you choose which Page/)
  })
})
