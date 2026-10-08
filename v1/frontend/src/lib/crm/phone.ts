/** +61412345678 -> 0412 345 678, +61295558100 -> (02) 9555 8100 (mirrors crm/phone.py). */
export function display(e164: string | null | undefined): string {
  if (!e164) return ''
  if (e164.startsWith('+61') && e164.length === 12) {
    const local = '0' + e164.slice(3)
    if (local.startsWith('04')) return `${local.slice(0, 4)} ${local.slice(4, 7)} ${local.slice(7)}`
    return `(${local.slice(0, 2)}) ${local.slice(2, 6)} ${local.slice(6)}`
  }
  return e164
}
