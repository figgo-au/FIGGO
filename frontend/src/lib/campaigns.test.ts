import { describe, expect, it } from 'vitest'
import {
  answersText, dayLabel, listingsLabel, platformsLabel, postsByDay, quickDates, splitLines, summaryLine,
  timeLabel, unanswered, type Plan, type PlanPost, type Question,
} from './campaigns'

const Q: Question[] = [
  { id: 'start', question: 'When does it start?', kind: 'date', options: [], allow_other: false, placeholder: '' },
  { id: 'look', question: 'Which look?', kind: 'choices', options: [{ label: 'Elegant', detail: '' }, { label: 'Fun', detail: '' }], allow_other: true, placeholder: '' },
]

describe('campaign words', () => {
  it('reads the streamed answer line by line, keeping an unfinished line', () => {
    const { events, rest } = splitLines('{"type":"status","text":"Planning…"}\n{"type":"text","text":"Hi"}\n{"type":"te')
    expect(events).toEqual([{ type: 'status', text: 'Planning…' }, { type: 'text', text: 'Hi' }])
    expect(rest).toBe('{"type":"te')
  })

  it('skips a broken line rather than failing', () => {
    expect(splitLines('not json\n{"type":"text","text":"ok"}\n').events).toHaveLength(1)
  })

  it('turns a card’s answers into one message', () => {
    expect(answersText(Q, { start: 'Mon 14 Dec', look: ['Elegant', 'Fun'] }))
      .toBe('My answers:\n• When does it start? Mon 14 Dec\n• Which look? Elegant, Fun')
    expect(answersText(Q, {})).toMatch(/plan with what you have/)
    expect(unanswered(Q, { start: 'Mon 14 Dec', look: [] })).toBe(1)
  })

  it('says days and times the Australian way', () => {
    expect(dayLabel('2026-12-14')).toBe('Mon 14 Dec')
    expect(timeLabel('18:30')).toBe('6:30 pm')
    expect(timeLabel('08:00')).toBe('8 am')
    expect(timeLabel('12:15')).toBe('12:15 pm')
  })

  it('groups a plan’s posts by day, in order', () => {
    const post = (id: string, day: number) => ({ id, day, date: `2026-12-1${day}` }) as PlanPost
    const plan = { posts: [post('p1', 1), post('p2', 1), post('p3', 3)] } as Plan
    expect(postsByDay(plan).map(d => [d.day, d.posts.map(p => p.id)])).toEqual([[1, ['p1', 'p2']], [3, ['p3']]])
  })

  it('labels the plan and the choices above the message box', () => {
    expect(summaryLine({ days: 7, reels: 3, pictures: 4 } as never)).toBe('7 days · 3 reels, 4 pictures')
    expect(summaryLine({ days: 1, reels: 1, pictures: 0 } as never)).toBe('1 day · 1 reel')
    expect(platformsLabel(['instagram', 'facebook'])).toBe('Instagram and Facebook')
    expect(platformsLabel([])).toBe('No place chosen')
    expect(listingsLabel(null, 6)).toBe('All listings (6)')
    expect(listingsLabel(['a', 'b'], 6)).toBe('2 of 6 listings')
    expect(listingsLabel(null, 0)).toBe('No listings yet')
  })
})

describe('quickDates', () => {
  it('offers each day once: on a Friday, tomorrow is the Saturday', () => {
    expect(quickDates(new Date(2026, 11, 11, 9))).toEqual([
      { label: 'Today', iso: '2026-12-11' },
      { label: 'Tomorrow', iso: '2026-12-12' },
      { label: 'Monday', iso: '2026-12-14' },
      { label: 'In a week', iso: '2026-12-18' },
    ])
  })

  it('on a Saturday, the coming Saturday is next week’s, and is the same as in a week', () => {
    expect(quickDates(new Date(2026, 11, 12, 9)).map(d => d.label)).toEqual(['Today', 'Tomorrow', 'Saturday', 'Monday'])
  })

  it('crosses into the new year', () => {
    expect(quickDates(new Date(2026, 11, 31, 9))[1]).toEqual({ label: 'Tomorrow', iso: '2027-01-01' })
  })
})
