import { Check, Plus, Trash2 } from 'lucide-react'

import type { Cell, CellRef, FieldDef, SheetData, SheetTypeDef } from '../api/types'
import { cellDomId, cellKey, clean, emptyCell, invalidHint, type CellState } from '../lib/sheet'
import { Button, Card } from './ui'

const NUMERIC = new Set(['money', 'hours', 'minutes', 'count', 'quantity'])
const SIGNED = new Set(['paper_variance'])
const PLACEHOLDER: Record<string, string> = {
  money: '0.00',
  hours: '0.00',
  minutes: '0',
  count: '0',
  quantity: '0',
  time: 'HH:MM',
  date: 'YYYY-MM-DD',
}

export interface CellHandlers {
  onChange: (ref: CellRef, value: string) => void
  onToggleVerified: (ref: CellRef) => void
}

interface CellInputProps extends CellHandlers {
  cellRef: CellRef
  field: FieldDef
  cell: Cell
  state: CellState | undefined
  required: boolean
  readOnly: boolean
  compact?: boolean
  showLabel?: boolean
}

export function CellInput({ cellRef, field, cell, state, required, readOnly, compact = false, showLabel = true, onChange, onToggleVerified }: CellInputProps) {
  const id = cellDomId(cellRef)
  const hintId = `${id}-hint`
  const doubtful = cell.confidence !== 'high' && !cell.verified && !state?.edited
  const needsFix = Boolean(state?.missing || state?.invalid)
  const numeric = NUMERIC.has(field.kind)

  let tone = 'border-line bg-white'
  if (doubtful) tone = cell.confidence === 'low' ? 'border-warn-line bg-warn-soft' : 'border-warn-line bg-white'
  if (needsFix) tone = 'border-warn bg-warn-soft/70'
  if (state?.issue === 'mismatch' && !needsFix && !doubtful) tone = 'border-warn-line bg-white'
  if (readOnly) tone = 'border-transparent bg-slate-50'

  const control = `h-11 w-full rounded-xl border px-3 text-[15px] text-ink outline-none transition placeholder:text-slate-400 focus:border-brand focus:ring-2 focus:ring-brand/20 ${tone} ${
    numeric || field.kind === 'time' ? 'tnum' : ''
  } ${compact && numeric ? 'text-right' : ''}`

  const value = cell.value ?? ''
  const showVerify = !readOnly && cell.confidence !== 'high' && !state?.edited
  const hints: string[] = []
  if (state?.invalid) hints.push(invalidHint(field.kind))
  else if (state?.missing) hints.push('Required')
  if (doubtful) hints.push(cell.note || (cell.confidence === 'low' ? 'Hard to read. Check the photo.' : 'Not fully sure. Check the photo.'))
  if (state?.edited) hints.push(`Edited. First read: ${state.original ?? 'blank'}.`)

  return (
    <div>
      {showLabel && (
        <label htmlFor={id} className="mb-1 block text-xs font-medium text-ink-3">
          {field.label}
          {required && !readOnly && <span className="text-warn"> *</span>}
        </label>
      )}
      {field.kind === 'category' ? (
        <select
          id={id}
          value={value}
          disabled={readOnly}
          onChange={(e) => onChange(cellRef, e.target.value)}
          aria-label={showLabel ? undefined : field.label}
          aria-invalid={needsFix}
          aria-describedby={hints.length ? hintId : undefined}
          className={`${control} disabled:opacity-100`}
        >
          <option value="">Choose</option>
          {(field.choices ?? []).map((choice) => (
            <option key={choice} value={choice}>
              {choice.charAt(0).toUpperCase() + choice.slice(1)}
            </option>
          ))}
          {value && !(field.choices ?? []).includes(value) && <option value={value}>{value}</option>}
        </select>
      ) : (
        <input
          id={id}
          value={value}
          readOnly={readOnly}
          onChange={(e) => onChange(cellRef, e.target.value)}
          inputMode={numeric && !SIGNED.has(field.key) ? 'decimal' : 'text'}
          autoComplete="off"
          autoCapitalize={field.kind === 'text' ? 'sentences' : 'off'}
          spellCheck={field.kind === 'text'}
          placeholder={readOnly ? '' : PLACEHOLDER[field.kind] ?? ''}
          aria-label={showLabel ? undefined : field.label}
          aria-invalid={needsFix}
          aria-describedby={hints.length ? hintId : undefined}
          className={control}
        />
      )}
      {(hints.length > 0 || showVerify || cell.verified) && !readOnly && (
        <div id={hintId} className="mt-1 flex flex-wrap items-center gap-x-2 text-xs">
          {hints.length > 0 && <span className={needsFix || doubtful ? 'text-warn' : 'text-ink-3'}>{hints.join(' ')}</span>}
          {showVerify && (
            <button
              type="button"
              onClick={() => onToggleVerified(cellRef)}
              aria-pressed={cell.verified}
              className={`-my-2 inline-flex min-h-11 items-center gap-1 rounded-lg px-1.5 font-medium ${cell.verified ? 'text-brand-dark' : 'text-ink-2 underline decoration-dotted underline-offset-2 hover:text-ink'}`}
            >
              {cell.verified ? (
                <>
                  <Check className="size-3.5" aria-hidden /> Checked
                </>
              ) : (
                'Looks right'
              )}
            </button>
          )}
        </div>
      )}
    </div>
  )
}

interface SectionProps extends CellHandlers {
  type: SheetTypeDef
  data: SheetData
  states: Map<string, CellState>
  readOnly: boolean
}

function requiredHeader(type: SheetTypeDef, key: string) {
  return type.required_header.includes(key) || type.required_header_any.some((group) => group.includes(key))
}

export function HeaderFields({ type, data, states, readOnly, onChange, onToggleVerified }: SectionProps) {
  return (
    <Card className="p-4 sm:p-5">
      <h2 className="font-semibold text-ink">Sheet details</h2>
      <div className="mt-3 grid gap-x-4 gap-y-3 sm:grid-cols-2">
        {type.header.map((field) => {
          const ref = { row: null, field: field.key }
          return (
            <div key={field.key} className={field.key === 'notes' ? 'sm:col-span-2' : ''}>
              <CellInput
                cellRef={ref}
                field={field}
                cell={data.header[field.key] ?? emptyCell()}
                state={states.get(cellKey(ref))}
                required={requiredHeader(type, field.key)}
                readOnly={readOnly}
                onChange={onChange}
                onToggleVerified={onToggleVerified}
              />
            </div>
          )
        })}
      </div>
    </Card>
  )
}

interface RowsProps extends SectionProps {
  onAddRow: () => void
  onDeleteRow: (rowId: string) => void
}

function RowsHeading({ count, readOnly, onAddRow }: { count: number; readOnly: boolean; onAddRow: () => void }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <h2 className="font-semibold text-ink">
        Rows <span className="font-normal text-ink-3">{count}</span>
      </h2>
      {!readOnly && (
        <Button onClick={onAddRow}>
          <Plus className="size-4" aria-hidden /> Add row
        </Button>
      )}
    </div>
  )
}

export function RowsTable({ type, data, states, readOnly, onChange, onToggleVerified, onAddRow, onDeleteRow }: RowsProps) {
  return (
    <Card>
      <div className="px-5 py-3.5">
        <RowsHeading count={data.rows.length} readOnly={readOnly} onAddRow={onAddRow} />
      </div>
      {data.rows.length === 0 ? (
        <p className="border-t border-line px-5 py-8 text-center text-sm text-ink-3">No rows yet. Add one row for each line on the sheet.</p>
      ) : (
        <div className="overflow-x-auto border-t border-line">
          <table className="w-full text-left">
            <thead className="bg-slate-50 text-xs text-ink-3">
              <tr>
                <th scope="col" className="w-10 px-3 py-2.5 font-medium">
                  #
                </th>
                {type.row.map((field) => (
                  <th key={field.key} scope="col" className={`px-1.5 py-2.5 font-medium ${NUMERIC.has(field.kind) ? 'text-right' : ''}`}>
                    {field.label}
                    {type.required_row.includes(field.key) && !readOnly && <span className="text-warn"> *</span>}
                  </th>
                ))}
                {!readOnly && <th className="w-12" aria-label="Actions" />}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row, index) => (
                <tr key={row.id} className="border-t border-line align-top">
                  <td className="tnum px-3 py-4 text-sm text-ink-3">{index + 1}</td>
                  {type.row.map((field) => {
                    const ref = { row: row.id, field: field.key }
                    return (
                      <td key={field.key} className={`px-1.5 py-2 ${field.kind === 'text' ? 'min-w-40' : 'min-w-28'}`}>
                        <CellInput
                          cellRef={ref}
                          field={field}
                          cell={row.cells[field.key] ?? emptyCell()}
                          state={states.get(cellKey(ref))}
                          required={type.required_row.includes(field.key)}
                          readOnly={readOnly}
                          compact
                          showLabel={false}
                          onChange={onChange}
                          onToggleVerified={onToggleVerified}
                        />
                      </td>
                    )
                  })}
                  {!readOnly && (
                    <td className="px-1 py-2">
                      <button
                        type="button"
                        onClick={() => onDeleteRow(row.id)}
                        aria-label={`Delete row ${index + 1}`}
                        className="flex size-11 items-center justify-center rounded-xl text-ink-3 hover:bg-danger-soft hover:text-danger"
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

export function RowCards({ type, data, states, readOnly, onChange, onToggleVerified, onAddRow, onDeleteRow }: RowsProps) {
  return (
    <section className="space-y-3">
      <RowsHeading count={data.rows.length} readOnly={readOnly} onAddRow={onAddRow} />
      {data.rows.length === 0 && (
        <Card className="px-5 py-8 text-center text-sm text-ink-3">No rows yet. Add one row for each line on the sheet.</Card>
      )}
      {data.rows.map((row, index) => {
        const name = clean(row.cells[type.row_label_field]?.value)
        return (
          <Card key={row.id} className="p-4">
            <div className="-mt-1 mb-2 flex items-center justify-between gap-2">
              <p className="min-w-0 truncate text-sm font-semibold text-ink">
                Row {index + 1}
                {name && <span className="font-normal text-ink-3"> · {name}</span>}
              </p>
              {!readOnly && (
                <button
                  type="button"
                  onClick={() => onDeleteRow(row.id)}
                  aria-label={`Delete row ${index + 1}`}
                  className="-mr-2 flex size-11 shrink-0 items-center justify-center rounded-xl text-ink-3 hover:bg-danger-soft hover:text-danger"
                >
                  <Trash2 className="size-4" aria-hidden />
                </button>
              )}
            </div>
            <div className="grid grid-cols-2 gap-3">
              {type.row.map((field) => {
                const ref = { row: row.id, field: field.key }
                return (
                  <div key={field.key} className={field.kind === 'text' ? 'col-span-2' : ''}>
                    <CellInput
                      cellRef={ref}
                      field={field}
                      cell={row.cells[field.key] ?? emptyCell()}
                      state={states.get(cellKey(ref))}
                      required={type.required_row.includes(field.key)}
                      readOnly={readOnly}
                      onChange={onChange}
                      onToggleVerified={onToggleVerified}
                    />
                  </div>
                )
              })}
            </div>
          </Card>
        )
      })}
      {!readOnly && data.rows.length > 0 && (
        <Button block onClick={onAddRow}>
          <Plus className="size-4" aria-hidden /> Add row
        </Button>
      )}
    </section>
  )
}
