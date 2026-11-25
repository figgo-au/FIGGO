import { describe, expect, it } from 'vitest'
import vtt from '@/assets/landing/figgo-demo.en.vtt?raw'

// The demo video's captions follow the same wording rules as the rest of the landing page,
// and stay readable: they come from an automatic transcript, which spelled the name "Figo"
// and put its own advert in the first caption.

const VIDEO_SECONDS = 58.07
const seconds = (t: string) => {
  const [h, m, s] = t.split(':')
  return Number(h) * 3600 + Number(m) * 60 + Number(s)
}
const cues = vtt.replace(/\r/g, '').split('\n\n').flatMap(block => {
  const lines = block.split('\n')
  const at = lines.findIndex(line => line.includes('-->'))
  if (at < 0) return []
  const [start, , end, ...settings] = lines[at].split(' ')
  return [{ start: seconds(start), end: seconds(end), settings: settings.join(' '), text: lines.slice(at + 1).join(' ') }]
})

describe('the demo video captions', () => {
  it('are a WebVTT file with captions in it', () => {
    expect(vtt.startsWith('WEBVTT')).toBe(true)
    expect(cues.length).toBeGreaterThan(10)
  })

  it('write FIGGO in capitals, never "Figo"', () => {
    expect(cues.filter(c => /\bfigg?o\b/i.test(c.text) && !/\bFIGGO\b/.test(c.text))).toEqual([])
  })

  it('carry nothing from the transcription service', () => {
    expect(cues.filter(c => /turboscribe|unlimited|transcribed/i.test(c.text))).toEqual([])
  })

  it('never say "small business"', () => {
    expect(cues.filter(c => /small business/i.test(c.text))).toEqual([])
  })

  it('run in order, without overlapping, within the video', () => {
    cues.forEach((c, i) => {
      expect(c.end).toBeGreaterThan(c.start)
      if (i > 0) expect(c.start).toBeGreaterThanOrEqual(cues[i - 1].end)
    })
    expect(cues.at(-1)!.end).toBeLessThanOrEqual(VIDEO_SECONDS)
  })

  it('are short enough to read: one line each, on screen long enough', () => {
    expect(cues.filter(c => c.text.length > 40)).toEqual([])
    expect(cues.filter(c => c.end - c.start < 0.9)).toEqual([])
  })

  it('sit just above the green bar printed at the bottom of the video', () => {
    expect(cues.filter(c => c.settings !== 'line:88% size:92%')).toEqual([])
  })
})
