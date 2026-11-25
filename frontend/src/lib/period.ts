// The reporting period on the insights pages (FIGG-29), kept apart from the screens so every
// rule can be tested on its own (period.test.ts). The server (backend/insights/period.py)
// has the same rules and the final say: these only stop a wrong period before it is applied.
//
// The period lives in the page's address: ?range=7d|30d|90d, or ?from=YYYY-MM-DD&to=YYYY-MM-DD.
// So it stays while moving between the insights pages, and Back goes to the previous one.
// The default period (the last 30 days) has none, so "back to 30 days" and "30 days" are the
// same page.

export type PresetName = '7d' | '30d' | '90d'

export const PRESETS: { name: PresetName; label: string }[] = [
  { name: '7d', label: '7 days' },
  { name: '30d', label: '30 days' },
  { name: '90d', label: '90 days' },
]
export const DEFAULT_PRESET: PresetName = '30d'

// The period the numbers cover, as the server sends it, with the limits the picker keeps to.
// Days are Sydney days (time_zone), both ends included.
export type Period = {
  from: string
  to: string
  preset: PresetName | null        // null: the person's own dates
  default_preset: PresetName
  earliest: string                 // the earliest start day allowed
  latest: string                   // today in Sydney: the latest end day allowed
  max_days: number
  time_zone: string
}

// What someone chose. null is the default period.
export type Choice = { kind: 'preset'; name: PresetName } | { kind: 'custom'; from: string; to: string }

const PARAMS = ['range', 'from', 'to'] as const

// The period part of an address, as the server should get it: only range, from and to, as
// written (the server checks them and says what's wrong). "" for the default period.
export function periodQuery(search: string | URLSearchParams): string {
  const params = new URLSearchParams(search)
  const out = new URLSearchParams()
  for (const key of PARAMS) {
    const value = params.get(key)
    if (value !== null) out.set(key, value)
  }
  const text = out.toString()
  return text ? `?${text}` : ''
}

// An address with the period kept: "/insights/facebook?range=7d".
export const withPeriod = (path: string, search: string | URLSearchParams) => path + periodQuery(search)

// The address for a choice.
export function searchFor(choice: Choice | null): string {
  if (!choice || (choice.kind === 'preset' && choice.name === DEFAULT_PRESET)) return ''
  if (choice.kind === 'preset') return `?range=${choice.name}`
  return `?${new URLSearchParams({ from: choice.from, to: choice.to })}`
}

// What the address asks for: a ready-made period, own dates, or null for the default.
export function choiceFrom(search: string | URLSearchParams): Choice | null {
  const params = new URLSearchParams(search)
  const from = params.get('from'), to = params.get('to'), range = params.get('range')
  if (from !== null || to !== null) return { kind: 'custom', from: from ?? '', to: to ?? '' }
  if (range === DEFAULT_PRESET || range === null) return null
  return PRESETS.some(p => p.name === range) ? { kind: 'preset', name: range as PresetName } : null
}

const DAY = /^\d{4}-\d{2}-\d{2}$/

// A real calendar day written YYYY-MM-DD (not 30 Feb).
export function isDay(value: string): boolean {
  if (!DAY.test(value)) return false
  const parsed = new Date(`${value}T00:00:00Z`)
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value
}

// How many days from..to covers, both included.
export function daysIn(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000) + 1
}

function dayWords(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString('en-AU', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
}

// Why own dates can't be applied, or null when they can. The same rules as the server.
export function checkDates(from: string, to: string, limits: Pick<Period, 'earliest' | 'latest' | 'max_days'>): string | null {
  if (!from || !to) return 'Choose both a start date and an end date.'
  if (!isDay(from)) return "The start date isn't a date we can read. Use the calendar to pick one."
  if (!isDay(to)) return "The end date isn't a date we can read. Use the calendar to pick one."
  if (from > to) return 'The start date must be on or before the end date.'
  if (to > limits.latest) return "The end date can't be after today."
  if (from < limits.earliest) return `The start date can't be earlier than ${dayWords(limits.earliest)}.`
  if (daysIn(from, to) > limits.max_days) return `Choose a period of ${limits.max_days} days or fewer.`
  return null
}

export const PERIOD_PICKER_ID = 'period'

// For "Choose another period" on an empty card: takes the keyboard (and the eye) to the picker.
export function focusPeriodPicker() {
  const picker = document.getElementById(PERIOD_PICKER_ID)
  picker?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  picker?.focus({ preventScroll: true })
}

// What the page says about how each kind of number follows the period (the ticket's
// scenario 9: posts can't be split by day, so they say what they are instead).
export const PERIOD_NOTE =
  "Posts published on these days, with all the numbers they've had since. " +
  'Whole-account figures are for these days only. Days run on Sydney time.'
