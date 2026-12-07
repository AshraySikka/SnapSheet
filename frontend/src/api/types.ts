export type Confidence = 'high' | 'medium' | 'low'

export interface Cell {
  value: string | null
  confidence: Confidence
  note: string
  verified: boolean
}

export interface Row {
  id: string
  cells: Record<string, Cell>
}

export interface SheetData {
  header: Record<string, Cell>
  rows: Row[]
}

export type FieldKind = 'text' | 'date' | 'money' | 'hours' | 'time' | 'minutes' | 'count' | 'quantity' | 'category'

export interface FieldDef {
  key: string
  label: string
  kind: FieldKind
  choices?: string[]
  total?: boolean
}

export interface SheetTypeDef {
  key: string
  label: string
  short_label: string
  description: string
  header: FieldDef[]
  row: FieldDef[]
  required_header: string[]
  required_header_any: string[][]
  required_row: string[]
  row_label_field: string
  key_total: string
}

export type CheckStatus = 'pass' | 'mismatch' | 'warning' | 'cannot_check'

export interface CellRef {
  row: string | null
  field: string
}

export interface CheckItem {
  id: string
  status: CheckStatus
  title: string
  message: string
  expected: string | null
  paper: string | null
  difference: string | null
  unit: 'money' | 'hours' | null
  cells: CellRef[]
}

export interface Question {
  id: string
  text: string
  answer: boolean | null
  hint: string | null
}

export interface SummaryItem {
  label: string
  value: string
  unit: 'money' | 'hours'
  text?: string
}

export interface MathResult {
  version: number
  overall: CheckStatus
  counts: Record<CheckStatus, number>
  attention: number
  checks: CheckItem[]
  questions: Question[]
  suggestions: { calculated_shares?: { row: string; value: string }[]; differs?: number }
  summary: SummaryItem[]
}

export interface Blocker {
  code: string
  message: string
  cells: CellRef[]
}

export interface ReviewState {
  blockers: Blocker[]
  can_approve: boolean
  needs_acknowledgement: boolean
  open_issues: number
}

export type RecordStatus = 'draft' | 'approved'
export type ExtractionStatus = 'pending' | 'processing' | 'succeeded' | 'failed' | 'not_needed'
export type Source = 'claude' | 'openai' | 'sample' | 'manual'

export interface KeyTotal {
  label: string
  value: string | null
  unit: 'money' | 'hours'
}

export interface RecordSummary {
  id: string
  sheet_type: string
  sheet_type_label: string
  status: RecordStatus
  extraction_status: ExtractionStatus
  source: Source | null
  title: string
  sheet_date: string | null
  key_total: KeyTotal
  check_status: CheckStatus | null
  open_issues: number
  warnings: number
  approved_with_issues: boolean
  thumbnail_url: string
  created_at: string
  updated_at: string
  approved_at: string | null
}

export interface AICell {
  value: string | null
  confidence: string
  note: string | null
}

export interface CheckOptions {
  split_by_hours?: boolean | null
}

export interface RecordDetail extends RecordSummary {
  data: SheetData
  extracted_data: { header: Record<string, AICell>; rows: Record<string, AICell>[]; sheet_note?: string | null } | null
  check_options: CheckOptions
  math_result: MathResult | null
  review: ReviewState
  override_note: string
  extraction_error: string | null
  extraction_provider: string | null
  sheet_note: string | null
  revision: number
  image_url: string
  preview_url: string
}

export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface User {
  id: number
  email: string
}
