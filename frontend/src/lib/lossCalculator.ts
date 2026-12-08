// The Loss Calculator's sums: what making and posting content costs a business today, and
// what it would cost with FIGGO, worked out only from the visitor's own figures. It is a
// section of the landing page (components/landing/LossCalculator.tsx), linked from its menu,
// as the old branch's calculator was (Kalam, 9 Dec 2026).
//
// The old calculator (branch `old`, v1/frontend/src/lib/lossCalculator.ts) worked out what
// MISSED ENQUIRIES cost: missed calls and messages × close rate × job value. FIGGO doesn't
// answer or count enquiries yet (agreed, not built), so a calculator built on that would
// promise something FIGGO can't do. This one keeps the old rules and measures what FIGGO
// does: making and posting content. The enquiry sum comes back once FIGGO answers enquiries.
//
// The rules, kept from the old one:
// - Every money figure comes from the visitor's own numbers. No industry averages, no
//   "typical business" figures, nothing FIGGO made up (Australian Consumer Law).
// - A figure that isn't entered leaves its result unknown (null, shown "—"), never a guess.
// - Each result shows its sum, so the visitor can check it.
// - Nothing typed is sent anywhere: the sums run in the browser.

/** A typed figure as a number: blank, negative or not a number is "not entered". */
export function num(v: string): number | null {
  const t = v.replace(/[$,%\s]/g, '')
  if (t === '') return null
  const n = Number(t)
  return Number.isFinite(n) && n >= 0 ? n : null
}

const cents = (n: number) => Math.round(n * 100) / 100
const hours1 = (n: number) => Math.round(n * 10) / 10

export type LossInputs = {
  hoursWeek: string      // hours a week on social media now (making, writing, posting)
  hourValue: string      // $ an hour the owner's (or staff) time is worth to them
  weeks: string          // weeks a year they post
  outsideMonth: string   // $ a month paid for content help (designer, photographer, agency)
  stillHoursWeek: string // hours a week they'd still spend with FIGGO (checking, approving)
  planMonth: string      // $ a month for FIGGO, from a quote if they have one
}

export const EMPTY: LossInputs = { hoursWeek: '', hourValue: '', weeks: '52', outsideMonth: '', stillHoursWeek: '', planMonth: '' }

/** Example figures for a made-up business, filled in only when the visitor asks for them. */
export const EXAMPLE: LossInputs = { hoursWeek: '5', hourValue: '45', weeks: '48', outsideMonth: '250', stillHoursWeek: '1', planMonth: '' }

export type LossFigures = {
  hoursYear: number | null
  timeYear: number | null
  outsideYear: number | null
  todayYear: number | null
  /** Which parts today's total includes, so the page can say so. */
  todayParts: ('time' | 'outside')[]
  stillHoursYear: number | null
  hoursBackYear: number | null
  stillTimeYear: number | null
  planYear: number | null
  withFiggoYear: number | null
  difference: number | null
}

export function lossFigures(i: LossInputs): LossFigures {
  const hoursWeek = num(i.hoursWeek), rate = num(i.hourValue), outside = num(i.outsideMonth)
  const stillWeek = num(i.stillHoursWeek), plan = num(i.planMonth)
  const w = num(i.weeks)
  const weeks = w != null && w > 0 && w <= 52 ? w : null

  // Money is worked out from the exact hours; only the hours shown are rounded.
  const exactHours = hoursWeek != null && weeks != null ? hoursWeek * weeks : null
  const hoursYear = exactHours != null ? hours1(exactHours) : null
  const timeYear = exactHours != null && rate != null ? cents(exactHours * rate) : null
  const outsideYear = outside != null ? cents(outside * 12) : null
  const todayParts: ('time' | 'outside')[] = []
  if (timeYear != null) todayParts.push('time')
  if (outsideYear != null) todayParts.push('outside')
  const todayYear = todayParts.length ? cents((timeYear ?? 0) + (outsideYear ?? 0)) : null

  const exactStill = stillWeek != null && weeks != null ? stillWeek * weeks : null
  const stillHoursYear = exactStill != null ? hours1(exactStill) : null
  const hoursBackYear = exactHours != null && exactStill != null ? hours1(exactHours - exactStill) : null
  const stillTimeYear = exactStill != null && rate != null ? cents(exactStill * rate) : null
  const planYear = plan != null ? cents(plan * 12) : null
  // With FIGGO: the plan plus the time still spent. The paid help is assumed replaced only
  // because the visitor is comparing; the page says so next to the sum.
  const withFiggoYear = planYear != null && stillTimeYear != null ? cents(planYear + stillTimeYear) : null
  // Only compared like for like: today's cost must include the visitor's time, because the
  // "with FIGGO" side does.
  const difference = withFiggoYear != null && timeYear != null && todayYear != null ? cents(todayYear - withFiggoYear) : null

  return { hoursYear, timeYear, outsideYear, todayYear, todayParts, stillHoursYear, hoursBackYear, stillTimeYear, planYear, withFiggoYear, difference }
}
