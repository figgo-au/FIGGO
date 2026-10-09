// The public loss calculator's sums. Every input is the visitor's own figure: nothing here is
// an industry average, so nothing here can mislead (Australian Consumer Law). A figure that
// isn't entered leaves its result unknown (null, shown as "—"), never a guessed number.

export interface LossInputs {
  missedCalls: string      // a typical week
  missedMessages: string   // a typical week
  closeRate: string        // % of answered enquiries that become customers
  jobValue: string         // $ per job or sale
  weeks: string            // weeks a year the business trades
  staffRate: string        // $ an hour, optional
  staffHours: string       // hours a week of cover, optional
  planMonthly: string      // $ a month, optional
}

export interface LossFigures {
  missedPerWeek: number | null
  missedPerYear: number | null
  customersPerYear: number | null
  atStakeYear: number | null
  atStakeMonth: number | null
  staffYear: number | null
  planYear: number | null
  netStaff: number | null
  netPlan: number | null
}

/** Example figures for a made-up business, filled in only when the visitor asks for them. */
export const EXAMPLE: LossInputs = {
  missedCalls: '8', missedMessages: '4', closeRate: '25', jobValue: '450', weeks: '48',
  staffRate: '', staffHours: '', planMonthly: '',
}

export const EMPTY: LossInputs = {
  missedCalls: '', missedMessages: '', closeRate: '', jobValue: '', weeks: '52',
  staffRate: '', staffHours: '', planMonthly: '',
}

/** A typed figure as a number: blank, negative or not a number is "not entered". */
export function num(v: string): number | null {
  const t = v.replace(/[$,%\s]/g, '')
  if (t === '') return null
  const n = Number(t)
  return Number.isFinite(n) && n >= 0 ? n : null
}

const cents = (n: number) => Math.round(n * 100) / 100

export function lossFigures(i: LossInputs): LossFigures {
  const calls = num(i.missedCalls), msgs = num(i.missedMessages)
  const rate = num(i.closeRate), job = num(i.jobValue), weeks = num(i.weeks)
  const staffRate = num(i.staffRate), staffHours = num(i.staffHours), plan = num(i.planMonthly)

  const missedPerWeek = calls == null && msgs == null ? null : (calls ?? 0) + (msgs ?? 0)
  const missedPerYear = missedPerWeek != null && weeks != null && weeks <= 52 ? missedPerWeek * weeks : null
  const customersPerYear = missedPerYear != null && rate != null && rate <= 100 ? missedPerYear * rate / 100 : null
  const atStakeYear = customersPerYear != null && job != null ? cents(customersPerYear * job) : null
  const staffYear = staffRate != null && staffHours != null && weeks != null && weeks <= 52 ? cents(staffRate * staffHours * weeks) : null
  const planYear = plan != null ? cents(plan * 12) : null
  return {
    missedPerWeek, missedPerYear, customersPerYear, atStakeYear,
    atStakeMonth: atStakeYear != null ? cents(atStakeYear / 12) : null,
    staffYear, planYear,
    netStaff: atStakeYear != null && staffYear != null ? cents(atStakeYear - staffYear) : null,
    netPlan: atStakeYear != null && planYear != null ? cents(atStakeYear - planYear) : null,
  }
}
