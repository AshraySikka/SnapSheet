const moneyFormat = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })

/** Display only. All checking math happens in Python on the server. */
export function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === '') return ''
  const number = Number(value)
  return Number.isFinite(number) ? moneyFormat.format(number) : value
}

export function hours(value: string | null | undefined): string {
  if (value === null || value === undefined || value === '') return ''
  const number = Number(value)
  return Number.isFinite(number) ? `${number.toFixed(2)} h` : value
}

export function amount(value: string | null | undefined, unit: 'money' | 'hours' | null | undefined): string {
  return unit === 'hours' ? hours(value) : money(value)
}

export function niceDate(iso: string | null | undefined): string {
  if (!iso) return 'No date'
  const date = new Date(`${iso}T00:00:00`)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return ''
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

export function plural(count: number, word: string, many = `${word}s`): string {
  return `${count} ${count === 1 ? word : many}`
}

export function fileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}
