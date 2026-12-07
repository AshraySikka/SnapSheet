import { Calculator, ChevronDown, ChevronRight, CircleCheck, CircleHelp, Info, LoaderCircle, TriangleAlert } from 'lucide-react'
import { useState } from 'react'

import type { CellRef, CheckItem, CheckStatus, MathResult } from '../api/types'
import { amount, plural } from '../lib/format'
import { Button, Card } from './ui'

interface Attention {
  noRows: boolean
  missing: CellRef[]
  invalid: CellRef[]
  unreviewed: CellRef[]
}

interface Props {
  math: MathResult | null
  checking: boolean
  attention: Attention
  readOnly: boolean
  onJump: (ref: CellRef | null, fallbackId?: string) => void
  onAnswer: (questionId: string, answer: boolean) => void
  onApplyShares: () => void
}

const SUMMARY_GRID: Record<number, string> = {
  1: 'grid-cols-1',
  2: 'grid-cols-2',
  3: 'grid-cols-2 sm:grid-cols-3',
  4: 'grid-cols-2 sm:grid-cols-4',
}

const STATUS_LABEL: Record<CheckStatus, string> = {
  mismatch: 'Mismatch',
  cannot_check: 'Not checked',
  warning: 'Warning',
  pass: 'Passed',
}

function StatusIcon({ status }: { status: CheckStatus }) {
  if (status === 'pass') return <CircleCheck className="mt-0.5 size-5 shrink-0 text-brand" aria-hidden />
  if (status === 'cannot_check') return <CircleHelp className="mt-0.5 size-5 shrink-0 text-ink-3" aria-hidden />
  if (status === 'warning') return <Info className="mt-0.5 size-5 shrink-0 text-warn" aria-hidden />
  return <TriangleAlert className="mt-0.5 size-5 shrink-0 text-warn" aria-hidden />
}

function Figures({ check }: { check: CheckItem }) {
  if (!check.expected && !check.paper) return null
  return (
    <div className="tnum mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-3">
      {check.expected && (
        <span>
          Expected <b className="font-semibold text-ink-2">{amount(check.expected, check.unit)}</b>
        </span>
      )}
      {check.paper && (
        <span>
          On paper <b className="font-semibold text-ink-2">{amount(check.paper, check.unit)}</b>
        </span>
      )}
      {check.difference && check.status !== 'pass' && (
        <span>
          Difference <b className="font-semibold text-ink-2">{amount(check.difference, check.unit)}</b>
        </span>
      )}
    </div>
  )
}

export function CheckBanner({ math, checking, attention, readOnly, onJump, onAnswer, onApplyShares }: Props) {
  const [showPassed, setShowPassed] = useState(false)
  const checks = math?.checks ?? []
  const issues = checks.filter((c) => c.status !== 'pass')
  const passed = checks.filter((c) => c.status === 'pass')
  const counts = math?.counts

  const reviewItems = [
    attention.noRows && { key: 'rows', text: 'Add at least one row', ref: null },
    attention.unreviewed.length > 0 && {
      key: 'unreviewed',
      text: `${plural(attention.unreviewed.length, 'unclear cell')} to check. Edit or tap Looks right.`,
      ref: attention.unreviewed[0],
    },
    attention.missing.length > 0 && { key: 'missing', text: `${plural(attention.missing.length, 'required field')} blank`, ref: attention.missing[0] },
    attention.invalid.length > 0 && {
      key: 'invalid',
      text: `${plural(attention.invalid.length, 'value')} not a valid number, date or time`,
      ref: attention.invalid[0],
    },
  ].filter(Boolean) as { key: string; text: string; ref: CellRef | null }[]

  const total = issues.length + reviewItems.length
  const allGood = total === 0 && math?.overall === 'pass'
  const chips = [
    counts?.mismatch ? plural(counts.mismatch, 'mismatch', 'mismatches') : null,
    counts?.cannot_check ? `${counts.cannot_check} not checked` : null,
    counts?.warning ? plural(counts.warning, 'warning') : null,
    attention.unreviewed.length ? plural(attention.unreviewed.length, 'unclear cell') : null,
    attention.missing.length + attention.invalid.length ? plural(attention.missing.length + attention.invalid.length, 'field to fix', 'fields to fix') : null,
  ].filter(Boolean) as string[]

  const question = math?.questions?.[0]
  const differs = math?.suggestions?.differs ?? 0

  return (
    <Card className={`overflow-hidden ${allGood ? 'border-emerald-200' : 'border-warn-line'}`}>
      <div className={`flex items-start gap-3 px-4 py-3.5 sm:px-5 ${allGood ? 'bg-brand-soft' : 'bg-warn-soft'}`}>
        {allGood ? (
          <CircleCheck className="mt-0.5 size-6 shrink-0 text-brand" aria-hidden />
        ) : (
          <TriangleAlert className="mt-0.5 size-6 shrink-0 text-warn" aria-hidden />
        )}
        <div className="min-w-0 flex-1">
          <p className={`font-semibold ${allGood ? 'text-brand-dark' : 'text-warn'}`} aria-live="polite">
            {allGood
              ? 'All checks passed'
              : readOnly
                ? `${plural(total, 'open issue')}`
                : total === 0
                  ? 'Checks need a look'
                  : `${plural(total, 'item')} need${total === 1 ? 's' : ''} attention`}
          </p>
          {chips.length > 0 && <p className="mt-0.5 text-sm text-ink-2">{chips.join(', ')}</p>}
        </div>
        {checking && (
          <span className="flex items-center gap-1.5 text-xs text-ink-3" role="status">
            <LoaderCircle className="size-3.5 animate-spin" aria-hidden /> Checking
          </span>
        )}
      </div>

      {question && (
        <div id={`question-${question.id}`} className="border-t border-line px-4 py-3.5 sm:px-5">
          <p className="text-[15px] font-medium text-ink">{question.text}</p>
          {question.hint && <p className="mt-0.5 text-sm text-ink-3">{question.hint}</p>}
          <div className="mt-2.5 grid max-w-xs grid-cols-2 gap-2" role="group" aria-label={question.text}>
            {[true, false].map((value) => (
              <Button
                key={String(value)}
                tone={question.answer === value ? 'primary' : 'secondary'}
                aria-pressed={question.answer === value}
                disabled={readOnly}
                onClick={() => onAnswer(question.id, value)}
              >
                {value ? 'Yes' : 'No'}
              </Button>
            ))}
          </div>
        </div>
      )}

      {(reviewItems.length > 0 || issues.length > 0) && (
        <ul className="divide-y divide-line border-t border-line">
          {reviewItems.map((item) => (
            <li key={item.key}>
              <button type="button" onClick={() => onJump(item.ref)} className="flex min-h-11 w-full items-center gap-3 px-4 py-3 text-left hover:bg-amber-50/60 sm:px-5">
                <TriangleAlert className="size-5 shrink-0 text-warn" aria-hidden />
                <span className="flex-1 text-sm font-medium text-ink">{item.text}</span>
                {item.ref && <ChevronRight className="size-4 text-ink-3" aria-hidden />}
              </button>
            </li>
          ))}
          {issues.map((check) => {
            const fallback = check.id.startsWith('hours_split') && question ? `question-${question.id}` : undefined
            const jumpable = check.cells.length > 0 || fallback
            return (
              <li key={check.id}>
                <button
                  type="button"
                  onClick={() => onJump(check.cells[0] ?? null, fallback)}
                  disabled={!jumpable}
                  className="flex min-h-11 w-full items-start gap-3 px-4 py-3 text-left enabled:hover:bg-amber-50/60 sm:px-5"
                >
                  <StatusIcon status={check.status} />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-medium text-ink">
                      {check.title}
                      <span className="ml-2 text-xs font-normal text-ink-3">{STATUS_LABEL[check.status]}</span>
                    </span>
                    <span className="mt-0.5 block text-sm text-ink-2">{check.message}</span>
                    <Figures check={check} />
                  </span>
                  {jumpable && <ChevronRight className="mt-0.5 size-4 shrink-0 text-ink-3" aria-hidden />}
                </button>
              </li>
            )
          })}
        </ul>
      )}

      {!readOnly && differs > 0 && (
        <div className="flex flex-col gap-2 border-t border-line px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:px-5">
          <p className="text-sm text-ink-2">
            {plural(differs, 'share')} {differs === 1 ? 'does' : 'do'} not match the hours.
          </p>
          <Button onClick={onApplyShares}>
            <Calculator className="size-4" aria-hidden /> Apply calculated shares
          </Button>
        </div>
      )}

      {math && math.summary.length > 0 && (
        <dl className={`grid gap-px border-t border-line bg-line ${SUMMARY_GRID[Math.min(math.summary.length, 4)]}`}>
          {math.summary.map((item, index) => (
            <div
              key={item.label}
              className={`bg-white px-4 py-3 sm:px-5 ${math.summary.length === 3 && index === 2 ? 'col-span-2 sm:col-span-1' : ''}`}
            >
              <dt className="text-xs text-ink-3">{item.label}</dt>
              <dd className="tnum mt-0.5 font-semibold text-ink">
                {amount(item.value, item.unit)}
                {item.text && <span className="ml-1.5 text-xs font-medium text-ink-3">{item.text}</span>}
              </dd>
            </div>
          ))}
        </dl>
      )}

      {passed.length > 0 && (
        <div className="border-t border-line">
          <button
            type="button"
            onClick={() => setShowPassed((v) => !v)}
            aria-expanded={showPassed}
            className="flex min-h-11 w-full items-center gap-2 px-4 text-sm font-medium text-brand-dark hover:bg-brand-soft/50 sm:px-5"
          >
            <CircleCheck className="size-4" aria-hidden />
            {plural(passed.length, 'check')} passed
            <ChevronDown className={`ml-auto size-4 transition-transform ${showPassed ? 'rotate-180' : ''}`} aria-hidden />
          </button>
          {showPassed && (
            <ul className="space-y-3 px-4 pb-4 sm:px-5">
              {passed.map((check) => (
                <li key={check.id} className="flex gap-3">
                  <StatusIcon status="pass" />
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink">{check.title}</p>
                    <p className="text-sm text-ink-2">{check.message}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Card>
  )
}
