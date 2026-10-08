// Business-local calendar dates as YYYY-MM-DD strings. Date arithmetic is done at UTC noon
// so no daylight-saving shift can ever push a day into the next or previous one.

export function todayIn(tz: string, now = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).format(now)
}

export function addDays(day: string, n: number): string {
  const d = new Date(`${day}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

/** Monday of the week `day` falls in. */
export function weekStart(day: string): string {
  const dow = new Date(`${day}T12:00:00Z`).getUTCDay()      // 0 = Sunday
  return addDays(day, dow === 0 ? -6 : 1 - dow)
}

export function dayLabel(day: string, opts: Intl.DateTimeFormatOptions = { weekday: 'short', day: 'numeric', month: 'short' }): string {
  return new Date(`${day}T12:00:00Z`).toLocaleDateString('en-AU', { ...opts, timeZone: 'UTC' })
}

export function localDay(iso: string, tz: string): string {
  return todayIn(tz, new Date(iso))
}

export function localTime(iso: string, tz: string): string {
  return new Date(iso).toLocaleTimeString('en-AU', { hour: 'numeric', minute: '2-digit', timeZone: tz }).replace(' ', '').toLowerCase()
}
