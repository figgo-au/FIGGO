import { describe, expect, it } from 'vitest'
import { fromOldProductsAddress } from './oldAddress'

describe('fromOldProductsAddress', () => {
  it('sends the old list to the new one', () => {
    expect(fromOldProductsAddress('/products')).toBe('/listings')
    expect(fromOldProductsAddress('/products/')).toBe('/listings/')
  })

  it('keeps the rest of the address: the page, the step and the anchor', () => {
    expect(fromOldProductsAddress('/products/new')).toBe('/listings/new')
    expect(fromOldProductsAddress('/products/abc')).toBe('/listings/abc')
    expect(fromOldProductsAddress('/products/abc/edit')).toBe('/listings/abc/edit')
    expect(fromOldProductsAddress('/products/abc/create', '?step=reel')).toBe('/listings/abc/create?step=reel')
    expect(fromOldProductsAddress('/products/abc/posts/new', '?made=o1', '#top')).toBe('/listings/abc/posts/new?made=o1#top')
  })

  it('changes only the first part of the address', () => {
    expect(fromOldProductsAddress('/products/products')).toBe('/listings/products')
    expect(fromOldProductsAddress('/products/abc', '?q=/products')).toBe('/listings/abc?q=/products')
  })
})
