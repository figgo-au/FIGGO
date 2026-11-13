import { describe, expect, it } from 'vitest'
import { captionPlacement, pictureIn } from './captionPlacement'

const VIDEO = { width: 720, height: 1280 }

describe('the picture inside the video element', () => {
  it('is the whole element on the page, where the element has the video\'s shape', () => {
    expect(pictureIn({ width: 352, height: 626 }, VIDEO).top).toBeCloseTo(0, 0)
    expect(pictureIn({ width: 352, height: 626 }, VIDEO).height).toBeCloseTo(625.8, 0)
  })

  it('fills the height of a wide screen in fullscreen (bands at the sides)', () => {
    expect(pictureIn({ width: 1920, height: 1080 }, VIDEO)).toEqual({ top: 0, height: 1080 })
  })

  it('is centred with bands above and below on a tall phone screen in fullscreen', () => {
    const p = pictureIn({ width: 390, height: 844 }, VIDEO)
    expect(p.height).toBeCloseTo(693.3, 1)
    expect(p.top).toBeCloseTo(75.3, 1)
  })

  it('takes the shape from the cover picture\'s 9:16 before the video has loaded', () => {
    expect(pictureIn({ width: 1920, height: 1080 }, { width: 0, height: 0 })).toEqual({ top: 0, height: 1080 })
  })

  it('is empty for an element with no size (not laid out yet)', () => {
    expect(pictureIn({ width: 0, height: 0 }, VIDEO)).toEqual({ top: 0, height: 0 })
  })
})

describe('where the captions go', () => {
  it('on the page: line 88% and 14 px text, as approved', () => {
    // The element is a hair taller than the picture (626 against 625.8 px), hence "close to".
    const { line, textPx } = captionPlacement({ width: 352, height: 626 }, VIDEO, 0.88)
    expect(line).toBeCloseTo(88, 1)
    expect(textPx).toBeCloseTo(14, 1)
  })

  it('fullscreen on a computer: the same place, and text that grows only as much as the picture', () => {
    const { line, textPx } = captionPlacement({ width: 1920, height: 1080 }, VIDEO, 0.88)
    expect(line).toBe(88)
    expect(textPx).toBeCloseTo(14 * 1080 / 626, 1)     // 24.2 px, not the browser's ~43 px
  })

  it('fullscreen on a phone: moved up by the band above the picture', () => {
    const { line, textPx } = captionPlacement({ width: 390, height: 844 }, VIDEO, 0.88)
    // 88% of the picture is 75.3 + 610.1 = 685.5 px down the screen: 81.2% of it, not 88%.
    expect(line).toBeCloseTo(81.22, 1)
    expect(textPx).toBeCloseTo(15.5, 1)
  })

  it('keeps the browser\'s own placement when there is nothing to measure yet', () => {
    expect(captionPlacement({ width: 0, height: 0 }, VIDEO, 0.88)).toEqual({ line: 88, textPx: 0 })
  })
})
