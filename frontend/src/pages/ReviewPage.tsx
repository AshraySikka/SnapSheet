import { Check, ChevronLeft, Download, PenLine, RefreshCw, Trash2, TriangleAlert } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'

import { ApiError, errorMessage } from '../api/client'
import { recordsApi } from '../api/endpoints'
import type { Blocker, Cell, CellRef, CheckItem, CheckOptions, MathResult, RecordDetail, SheetData } from '../api/types'
import { CheckBanner } from '../components/CheckBanner'
import { ConfirmDialog, Dialog } from '../components/Dialog'
import { FullscreenPhoto, MobilePhoto, PhotoPanel } from '../components/PhotoViewer'
import { HeaderFields, RowCards, RowsTable } from '../components/SheetEditor'
import { Badge, Button, Card, ErrorState, Notice, PageLoader, Spinner } from '../components/ui'
import { useSheetTypes } from '../context/SheetTypesContext'
import { money, plural } from '../lib/format'
import { useMediaQuery, useSaveQueue } from '../lib/hooks'
import { blankRow, buildCellStates, cellDomId, clean, emptyCell, rowName } from '../lib/sheet'

const SOURCE_TEXT: Record<string, string> = {
  claude: 'Read by Claude',
  openai: 'Read by OpenAI',
  manual: 'Entered by hand',
  sample: 'Sample sheet. No AI was used.',
}

interface ConfirmSpec {
  title: string
  body: ReactNode
  label: string
  tone: 'primary' | 'danger'
  action: () => Promise<void> | void
}

export default function ReviewRoute() {
  const { id } = useParams()
  return <ReviewPage key={id} id={id!} />
}

function ReviewPage({ id }: { id: string }) {
  const navigate = useNavigate()
  const location = useLocation()
  const { byKey, error: typesError, reload: reloadTypes } = useSheetTypes()
  const isDesktop = useMediaQuery('(min-width: 1024px)')

  const [record, setRecord] = useState<RecordDetail | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [data, setData] = useState<SheetData | null>(null)
  const dataRef = useRef<SheetData | null>(null)
  const [options, setOptions] = useState<CheckOptions>({})
  const [math, setMath] = useState<MathResult | null>(null)
  const [extracting, setExtracting] = useState(false)
  const [extractError, setExtractError] = useState<string | null>(null)
  const [editingApproved, setEditingApproved] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [approving, setApproving] = useState(false)
  const [ackIssues, setAckIssues] = useState<CheckItem[] | null>(null)
  const [confirm, setConfirm] = useState<ConfirmSpec | null>(null)
  const [downloading, setDownloading] = useState(false)
  const extractStarted = useRef(false)

  const applyRecord = useCallback((next: RecordDetail) => {
    setRecord(next)
    setData(next.data)
    dataRef.current = next.data
    setOptions(next.check_options ?? {})
    setMath(next.math_result)
  }, [])

  const load = useCallback(() => {
    setLoadError(null)
    recordsApi
      .get(id)
      .then(applyRecord)
      .catch((caught) => setLoadError(errorMessage(caught, 'Could not load this record.')))
  }, [id, applyRecord])

  useEffect(load, [load])

  const onSaved = useCallback((saved: RecordDetail, isLatest: boolean) => {
    // Keep local values. Only take server results when no newer typing exists.
    setRecord(saved)
    if (isLatest) setMath(saved.math_result)
  }, [])
  const saver = useSaveQueue(id, onSaved)

  const runExtract = useCallback(async () => {
    setExtracting(true)
    setExtractError(null)
    try {
      applyRecord(await recordsApi.extract(id))
    } catch (caught) {
      const body = caught instanceof ApiError ? (caught.data as { record?: RecordDetail } | null) : null
      if (body?.record) applyRecord(body.record)
      if (caught instanceof ApiError && caught.status === 409) {
        recordsApi.get(id).then(applyRecord).catch(() => undefined)
      } else {
        setExtractError(errorMessage(caught, 'We could not read this photo. Your photo is saved.'))
      }
    } finally {
      setExtracting(false)
    }
  }, [id, applyRecord])

  const extractionStatus = record?.extraction_status
  useEffect(() => {
    if (extractionStatus === 'pending' && !extractStarted.current) {
      extractStarted.current = true
      void runExtract()
    }
    if (extractionStatus === 'processing' && !extracting) {
      const timer = window.setInterval(() => {
        recordsApi
          .get(id)
          .then((fresh) => fresh.extraction_status !== 'processing' && applyRecord(fresh))
          .catch(() => undefined)
      }, 2500)
      return () => window.clearInterval(timer)
    }
  }, [extractionStatus, extracting, id, applyRecord, runExtract])

  if (loadError) return <ErrorState message={loadError} onRetry={load} />
  if (typesError) return <ErrorState message={typesError} onRetry={reloadTypes} />
  const type = record ? byKey[record.sheet_type] : undefined
  if (!record || !data || !type) return <PageLoader label="Loading record" />

  const readOnly = record.status === 'approved' && !editingApproved
  const reading = extracting || record.extraction_status === 'pending' || record.extraction_status === 'processing'
  const failed = !reading && record.extraction_status === 'failed'
  const ready = record.extraction_status === 'succeeded' || record.extraction_status === 'not_needed'
  const cellInfo = buildCellStates(type, data, record, math?.checks ?? [])
  const busySaving = saver.status === 'pending' || saver.status === 'saving'

  const commit = (next: SheetData) => {
    dataRef.current = next
    setData(next)
    saver.schedule({ data: next })
  }

  const updateCell = (ref: CellRef, change: (cell: Cell) => Cell) => {
    const current = dataRef.current
    if (!current) return
    if (ref.row === null) {
      commit({ ...current, header: { ...current.header, [ref.field]: change(current.header[ref.field] ?? emptyCell()) } })
    } else {
      commit({
        ...current,
        rows: current.rows.map((row) =>
          row.id === ref.row ? { ...row, cells: { ...row.cells, [ref.field]: change(row.cells[ref.field] ?? emptyCell()) } } : row,
        ),
      })
    }
  }

  const jumpTo = (ref: CellRef | null, fallbackId?: string) => {
    const element = ref ? document.getElementById(cellDomId(ref)) : fallbackId ? document.getElementById(fallbackId) : null
    if (!element) return
    element.scrollIntoView({ behavior: 'smooth', block: 'center' })
    if (element instanceof HTMLInputElement || element instanceof HTMLSelectElement) element.focus({ preventScroll: true })
    element.classList.remove('flash')
    void element.offsetWidth
    element.classList.add('flash')
    window.setTimeout(() => element.classList.remove('flash'), 2000)
  }

  const handlers = {
    onChange: (ref: CellRef, value: string) => updateCell(ref, (cell) => ({ ...cell, value: value === '' ? null : value })),
    onToggleVerified: (ref: CellRef) => updateCell(ref, (cell) => ({ ...cell, verified: !cell.verified })),
  }

  const addRow = () => {
    const current = dataRef.current
    if (!current) return
    const row = blankRow(type)
    commit({ ...current, rows: [...current.rows, row] })
    window.setTimeout(() => jumpTo({ row: row.id, field: type.row[0].key }), 60)
  }

  const deleteRow = (rowId: string) =>
    setConfirm({
      title: 'Delete this row?',
      body: `${rowName(type, data, rowId)} will be removed from this record. The photo stays the same.`,
      label: 'Delete row',
      tone: 'danger',
      action: () => {
        const current = dataRef.current
        if (current) commit({ ...current, rows: current.rows.filter((row) => row.id !== rowId) })
      },
    })

  const answer = (questionId: string, value: boolean) => {
    const next = { ...options, [questionId]: value }
    setOptions(next)
    saver.schedule({ check_options: next })
  }

  const applyShares = () => {
    const shares = math?.suggestions.calculated_shares ?? []
    const changes = shares
      .map((share) => {
        const row = data.rows.find((r) => r.id === share.row)
        const before = clean(row?.cells.paper_tip_share?.value)
        return { ...share, name: rowName(type, data, share.row), before }
      })
      .filter((change) => change.before === null || Number(change.before) !== Number(change.value))
    setConfirm({
      title: 'Apply calculated shares?',
      body: (
        <div>
          <p>These tip shares will be replaced with the share by hours:</p>
          <ul className="tnum mt-2 space-y-1 text-sm">
            {changes.map((change) => (
              <li key={change.row}>
                {change.name}: {change.before ? money(change.before) : 'blank'} to <b>{money(change.value)}</b>
              </li>
            ))}
          </ul>
        </div>
      ),
      label: 'Apply shares',
      tone: 'primary',
      action: () => {
        const current = dataRef.current
        if (!current) return
        commit({
          ...current,
          rows: current.rows.map((row) => {
            const share = changes.find((c) => c.row === row.id)
            if (!share) return row
            const cell = row.cells.paper_tip_share ?? emptyCell()
            const note = share.before ? `Paper said ${money(share.before)}. Set to the share by hours.` : 'Set to the share by hours.'
            return { ...row, cells: { ...row.cells, paper_tip_share: { ...cell, value: share.value, note } } }
          }),
        })
      },
    })
  }

  const approve = async () => {
    setNotice(null)
    setApproving(true)
    try {
      await recordsApi.approve(id, { acknowledge_issues: false, override_note: '' })
      navigate(`/records/${id}/done`)
    } catch (caught) {
      const body = caught instanceof ApiError ? (caught.data as { code?: string; record?: RecordDetail; blockers?: Blocker[] } | null) : null
      if (body?.record) {
        setRecord(body.record)
        setMath(body.record.math_result)
      }
      if (body?.code === 'needs_acknowledgement' && body.record?.math_result) {
        setAckIssues(body.record.math_result.checks.filter((c) => c.status === 'mismatch' || c.status === 'cannot_check'))
      } else {
        setNotice(errorMessage(caught))
        const first = body?.blockers?.[0]?.cells?.[0]
        if (first) jumpTo(first)
      }
    } finally {
      setApproving(false)
    }
  }

  const deleteRecord = () =>
    setConfirm({
      title: record.status === 'approved' ? 'Delete this record?' : 'Delete this draft?',
      body: 'The record and its photo will be deleted for good. This cannot be undone.',
      label: 'Delete',
      tone: 'danger',
      action: async () => {
        await recordsApi.remove(id)
        navigate(record.status === 'approved' ? '/history' : '/', { replace: true })
      },
    })

  const startEditing = () =>
    setConfirm({
      title: 'Edit this record?',
      body: 'Editing moves it back to Needs review. You will need to approve it again before you can download it.',
      label: 'Edit record',
      tone: 'primary',
      action: () => setEditingApproved(true),
    })

  const download = async () => {
    setDownloading(true)
    setNotice(null)
    try {
      await recordsApi.exportOne(id)
    } catch (caught) {
      setNotice(errorMessage(caught))
    } finally {
      setDownloading(false)
    }
  }

  const enterManually = async () => {
    setExtractError(null)
    try {
      applyRecord(await recordsApi.manual(id))
    } catch (caught) {
      setExtractError(errorMessage(caught))
    }
  }

  const sectionProps = { type, data, states: cellInfo.states, readOnly, ...handlers }

  return (
    <div>
      <div className="flex items-start gap-2 pt-3 lg:pt-6">
        <button
          type="button"
          onClick={() => (location.key === 'default' ? navigate('/history') : navigate(-1))}
          aria-label="Back"
          className="-ml-2 flex size-11 shrink-0 items-center justify-center rounded-xl text-ink-2 hover:bg-slate-100 lg:hidden"
        >
          <ChevronLeft className="size-6" aria-hidden />
        </button>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge>{type.label}</Badge>
            {record.source === 'sample' && <Badge tone="slate">Sample</Badge>}
            {record.status === 'approved' ? <Badge tone="brand">Approved</Badge> : <Badge tone="warn">Needs review</Badge>}
          </div>
          <h1 className="mt-1.5 truncate text-xl font-semibold tracking-tight sm:text-2xl">{record.title}</h1>
          {record.source && <p className="text-sm text-ink-3">{SOURCE_TEXT[record.source]}</p>}
        </div>
      </div>

      {!isDesktop && (
        <div className="mt-3">
          <MobilePhoto preview={record.preview_url} thumbnail={record.thumbnail_url} onFullscreen={() => setFullscreen(true)} />
        </div>
      )}

      <div className="mt-4 lg:grid lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:items-start lg:gap-6">
        {isDesktop && (
          <aside className="sticky top-20 h-[calc(100dvh-11rem)]">
            <PhotoPanel src={record.image_url} onFullscreen={() => setFullscreen(true)} />
          </aside>
        )}

        <section className="min-w-0 space-y-4">
          {reading && (
            <Card className="flex flex-col items-center gap-3 px-6 py-14 text-center">
              <Spinner className="size-8" />
              <p className="text-lg font-semibold">Reading your sheet</p>
              <p className="max-w-xs text-sm text-ink-3">Your photo is saved. This usually takes under a minute.</p>
            </Card>
          )}

          {failed && (
            <Card className="px-6 py-10 text-center">
              <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-warn-soft text-warn">
                <TriangleAlert className="size-6" aria-hidden />
              </div>
              <p className="mt-3 text-lg font-semibold">We could not read this sheet</p>
              <p className="mx-auto mt-1 max-w-sm text-sm text-ink-2">{extractError ?? record.extraction_error ?? 'Your photo is saved.'}</p>
              <div className="mt-5 flex flex-col gap-2 sm:flex-row sm:justify-center">
                <Button tone="primary" busy={extracting} onClick={() => void runExtract()}>
                  <RefreshCw className="size-4" aria-hidden /> Try again
                </Button>
                <Button onClick={enterManually}>
                  <PenLine className="size-4" aria-hidden /> Enter by hand
                </Button>
              </div>
            </Card>
          )}

          {ready && (
            <>
              {record.sheet_note && <Notice tone="warn">Note about the photo: {record.sheet_note}</Notice>}
              {record.status === 'approved' && record.approved_with_issues && (
                <Notice tone="warn">
                  Approved with open issues.{record.override_note ? ` Note: ${record.override_note}` : ''}
                </Notice>
              )}
              {notice && <Notice tone="danger">{notice}</Notice>}
              <CheckBanner
                math={math}
                checking={busySaving}
                attention={{ noRows: data.rows.length === 0, missing: cellInfo.missing, invalid: cellInfo.invalid, unreviewed: cellInfo.unreviewed }}
                readOnly={readOnly}
                onJump={jumpTo}
                onAnswer={answer}
                onApplyShares={applyShares}
              />
              <HeaderFields {...sectionProps} />
              {isDesktop ? (
                <RowsTable {...sectionProps} onAddRow={addRow} onDeleteRow={deleteRow} />
              ) : (
                <RowCards {...sectionProps} onAddRow={addRow} onDeleteRow={deleteRow} />
              )}
            </>
          )}
        </section>
      </div>

      {ready && <div aria-hidden className="h-4 lg:h-20" />}

      {ready && (
        <div className="pb-safe fixed inset-x-0 bottom-0 z-30 border-t border-line bg-white/95 backdrop-blur">
          {saver.status === 'error' && (
            <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 border-b border-line bg-danger-soft px-4 py-2 text-sm text-danger md:px-6">
              <span>{saver.error ?? 'Not saved.'}</span>
              <Button tone="danger-ghost" onClick={() => void saver.retry()}>
                Retry
              </Button>
            </div>
          )}
          <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-3 md:px-6">
            <span className="hidden text-sm text-ink-3 sm:block" role="status">
              {readOnly ? '' : busySaving ? 'Saving changes' : saver.status === 'error' ? 'Not saved' : 'All changes saved'}
            </span>
            <div className="flex flex-1 items-center justify-end gap-2">
              {readOnly ? (
                <>
                  <Button tone="danger-ghost" onClick={deleteRecord}>
                    <Trash2 className="size-4" aria-hidden /> Delete
                  </Button>
                  <Button onClick={startEditing}>
                    <PenLine className="size-4" aria-hidden /> Edit
                  </Button>
                  <Button tone="primary" busy={downloading} onClick={download}>
                    {!downloading && <Download className="size-4" aria-hidden />} Excel
                  </Button>
                </>
              ) : (
                <>
                  <Button tone="danger-ghost" onClick={deleteRecord} aria-label="Delete draft">
                    <Trash2 className="size-4" aria-hidden />
                    <span>
                      Delete<span className="hidden sm:inline"> draft</span>
                    </span>
                  </Button>
                  <Button
                    tone="primary"
                    className="flex-1 sm:flex-none"
                    busy={approving || busySaving}
                    disabled={saver.status !== 'idle'}
                    onClick={approve}
                  >
                    {!approving && !busySaving && <Check className="size-4" aria-hidden />}
                    {busySaving ? 'Saving' : 'Approve and save'}
                  </Button>
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {fullscreen && <FullscreenPhoto src={record.image_url} onClose={() => setFullscreen(false)} />}
      {confirm && (
        <ConfirmDialog
          title={confirm.title}
          body={confirm.body}
          confirmLabel={confirm.label}
          tone={confirm.tone}
          onConfirm={confirm.action}
          onClose={() => setConfirm(null)}
        />
      )}
      {ackIssues && (
        <ApproveAnywayDialog
          issues={ackIssues}
          onClose={() => setAckIssues(null)}
          onApprove={async (note) => {
            await recordsApi.approve(id, { acknowledge_issues: true, override_note: note })
            navigate(`/records/${id}/done`)
          }}
        />
      )}
    </div>
  )
}

function ApproveAnywayDialog({ issues, onClose, onApprove }: { issues: CheckItem[]; onClose: () => void; onApprove: (note: string) => Promise<void> }) {
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await onApprove(note.trim())
    } catch (caught) {
      setError(errorMessage(caught))
      setBusy(false)
    }
  }
  return (
    <Dialog title="Approve with open issues?" onClose={busy ? () => undefined : onClose}>
      <p className="text-[15px] text-ink-2">{plural(issues.length, 'check')} did not pass. You can still save the record as it is.</p>
      <ul className="mt-3 space-y-2">
        {issues.map((issue) => (
          <li key={issue.id} className="rounded-xl bg-warn-soft/70 px-3 py-2.5 text-sm">
            <p className="font-medium text-ink">{issue.title}</p>
            <p className="text-ink-2">{issue.message}</p>
          </li>
        ))}
      </ul>
      <label htmlFor="override-note" className="mt-4 block text-sm font-medium text-ink">
        Note <span className="font-normal text-ink-3">(optional)</span>
      </label>
      <textarea
        id="override-note"
        rows={3}
        maxLength={1000}
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder="Why it is OK, for example: manager confirmed the tip pool"
        className="mt-1.5 w-full rounded-xl border border-line px-3 py-2.5 text-[15px] outline-none focus:border-brand focus:ring-2 focus:ring-brand/20"
      />
      {error && (
        <div className="mt-3">
          <Notice tone="danger">{error}</Notice>
        </div>
      )}
      <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button onClick={onClose} disabled={busy} data-autofocus>
          Cancel
        </Button>
        <Button tone="primary" busy={busy} onClick={submit}>
          Approve anyway
        </Button>
      </div>
    </Dialog>
  )
}
