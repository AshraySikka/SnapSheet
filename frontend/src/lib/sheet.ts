/**
 * Cell helpers for the review screen. These mirror the server's review rules
 * so highlights update while typing. The server stays the authority: it
 * re-runs every check and every approval rule.
 */
import type { Cell, CellRef, CheckItem, CheckStatus, FieldDef, FieldKind, RecordDetail, Row, SheetData, SheetTypeDef } from '../api/types'

export const cellKey = (ref: CellRef) => `${ref.row ?? '_header'}:${ref.field}`
export const cellDomId = (ref: CellRef) => `cell-${ref.row ?? 'header'}-${ref.field}`

const NUMBER = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/
const CATEGORY_ALIASES: Record<string, string> = {
  labour: 'labour',
  labor: 'labour',
  material: 'materials',
  materials: 'materials',
  expense: 'expense',
  expenses: 'expense',
}

export function normalizeCategory(value: string): string | null {
  return CATEGORY_ALIASES[value.trim().toLowerCase()] ?? null
}

function numberOrNull(raw: string): number | null {
  let text = raw.trim().replace(/−/g, '-')
  let negative = false
  if (text.length > 2 && text.startsWith('(') && text.endsWith(')')) {
    negative = true
    text = text.slice(1, -1)
  }
  text = text.replace(/[\s,$]/g, '')
  if (!NUMBER.test(text)) return null
  const value = Number(text)
  return negative ? -value : value
}

export function isValidValue(kind: FieldKind, raw: string | null): boolean {
  if (raw === null || raw.trim() === '' || kind === 'text') return true
  const value = raw.trim()
  switch (kind) {
    case 'money':
    case 'quantity':
      return numberOrNull(value) !== null
    case 'hours':
    case 'minutes':
    case 'count': {
      const number = numberOrNull(value)
      return number !== null && number >= 0
    }
    case 'time': {
      const match = /^(\d{1,2}):(\d{2})$/.exec(value)
      if (!match) return false
      const h = Number(match[1])
      const m = Number(match[2])
      return m <= 59 && (h <= 23 || (h === 24 && m === 0))
    }
    case 'date': {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
      const [y, mo, d] = value.split('-').map(Number)
      const date = new Date(Date.UTC(y, mo - 1, d))
      return date.getUTCFullYear() === y && date.getUTCMonth() === mo - 1 && date.getUTCDate() === d
    }
    case 'category':
      return normalizeCategory(value) !== null
    default:
      return true
  }
}

export function invalidHint(kind: FieldKind): string {
  switch (kind) {
    case 'money':
      return 'Use a number like 12.50'
    case 'hours':
      return 'Use hours like 7.5'
    case 'minutes':
      return 'Use whole minutes like 30'
    case 'count':
    case 'quantity':
      return 'Use a number'
    case 'time':
      return 'Use 24-hour time like 17:30'
    case 'date':
      return 'Use a date like 2026-11-30'
    case 'category':
      return 'Pick labour, materials or expense'
    default:
      return ''
  }
}

export function clean(value: string | null | undefined): string | null {
  if (value === null || value === undefined) return null
  const text = value.trim()
  return text === '' ? null : text
}

export function emptyCell(): Cell {
  return { value: null, confidence: 'high', note: '', verified: false }
}

export function newRowId(): string {
  const bytes = new Uint8Array(5)
  crypto.getRandomValues(bytes) // Works on plain HTTP too, unlike randomUUID.
  return `n${Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')}`
}

export function blankRow(type: SheetTypeDef): Row {
  return { id: newRowId(), cells: Object.fromEntries(type.row.map((f) => [f.key, emptyCell()])) }
}

export function originalValue(record: RecordDetail, type: SheetTypeDef, row: string | null, field: string) {
  const extracted = record.extracted_data
  if (!extracted) return { found: false, value: null as string | null }
  let raw: unknown
  let def: FieldDef | undefined
  if (row === null) {
    raw = extracted.header?.[field]?.value
    def = type.header.find((f) => f.key === field)
  } else {
    const match = /^x(\d+)$/.exec(row)
    if (!match) return { found: false, value: null }
    raw = extracted.rows?.[Number(match[1])]?.[field]?.value
    def = type.row.find((f) => f.key === field)
  }
  if (!def) return { found: false, value: null }
  let value = clean(typeof raw === 'string' ? raw : null)
  if (value && def.kind === 'category') value = normalizeCategory(value) ?? value
  return { found: true, value }
}

export interface CellState {
  missing: boolean
  invalid: boolean
  unreviewed: boolean
  edited: boolean
  original: string | null
  issue: CheckStatus | null
}

const RANK: Record<CheckStatus, number> = { mismatch: 0, cannot_check: 1, warning: 2, pass: 3 }

export function buildCellStates(type: SheetTypeDef, data: SheetData, record: RecordDetail, checks: CheckItem[]) {
  const issues = new Map<string, CheckStatus>()
  for (const check of checks) {
    if (check.status === 'pass') continue
    for (const ref of check.cells) {
      const key = cellKey(ref)
      const previous = issues.get(key)
      if (!previous || RANK[check.status] < RANK[previous]) issues.set(key, check.status)
    }
  }

  const states = new Map<string, CellState>()
  const missing: CellRef[] = []
  const invalid: CellRef[] = []
  const unreviewed: CellRef[] = []

  const groupMissing = new Set<string>()
  for (const group of type.required_header_any) {
    if (group.every((key) => clean(data.header[key]?.value) === null)) group.forEach((key) => groupMissing.add(key))
  }

  const visit = (ref: CellRef, field: FieldDef, cell: Cell | undefined, required: boolean) => {
    const value = clean(cell?.value)
    const original = originalValue(record, type, ref.row, field.key)
    const changed = original.found && original.value !== value
    const state: CellState = {
      missing: required && value === null,
      invalid: !isValidValue(field.kind, value),
      unreviewed: cell?.confidence === 'low' && !cell.verified && original.found && !changed,
      edited: changed,
      original: original.found ? original.value : null,
      issue: issues.get(cellKey(ref)) ?? null,
    }
    states.set(cellKey(ref), state)
    if (state.missing) missing.push(ref)
    if (state.invalid) invalid.push(ref)
    if (state.unreviewed) unreviewed.push(ref)
  }

  for (const field of type.header) {
    const required = type.required_header.includes(field.key) || groupMissing.has(field.key)
    visit({ row: null, field: field.key }, field, data.header[field.key], required)
  }
  for (const row of data.rows) {
    for (const field of type.row) {
      visit({ row: row.id, field: field.key }, field, row.cells[field.key], type.required_row.includes(field.key))
    }
  }
  return { states, missing, invalid, unreviewed }
}

export function rowName(type: SheetTypeDef, data: SheetData, rowId: string | null): string {
  if (rowId === null) return 'Sheet details'
  const index = data.rows.findIndex((r) => r.id === rowId)
  if (index < 0) return 'Row'
  const name = clean(data.rows[index].cells[type.row_label_field]?.value)
  return name ? `Row ${index + 1} (${name})` : `Row ${index + 1}`
}
