import { Check, Download, FileSearch, ScanLine, Search, TriangleAlert, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { errorMessage } from '../api/client'
import { recordsApi, type RecordFilters } from '../api/endpoints'
import type { RecordSummary } from '../api/types'
import { Badge, Button, Card, ErrorState, Notice } from '../components/ui'
import { useSheetTypes } from '../context/SheetTypesContext'
import { amount, niceDate } from '../lib/format'
import { useDebounced } from '../lib/hooks'

const PAGE_SIZE = 20
const field = 'h-11 w-full rounded-xl border border-line bg-white px-3 text-[15px] text-ink outline-none focus:border-brand focus:ring-2 focus:ring-brand/20'

function StatusBadge({ record }: { record: RecordSummary }) {
  if (record.status === 'approved') {
    if (record.approved_with_issues)
      return (
        <Badge tone="warn">
          <TriangleAlert className="size-3" aria-hidden /> Approved with issues
        </Badge>
      )
    return (
      <Badge tone="brand">
        <Check className="size-3" aria-hidden /> {record.check_status === 'pass' ? 'Checks passed' : 'Approved'}
      </Badge>
    )
  }
  if (record.extraction_status === 'pending' || record.extraction_status === 'processing') return <Badge>Reading</Badge>
  if (record.extraction_status === 'failed') return <Badge tone="warn">Not read yet</Badge>
  if (record.open_issues > 0) return <Badge tone="warn">{record.open_issues} to check</Badge>
  return <Badge tone="brand">Ready to approve</Badge>
}

function RecordRow({ record }: { record: RecordSummary }) {
  return (
    <Link
      to={`/records/${record.id}`}
      className="flex min-h-11 items-center gap-3 rounded-2xl border border-line bg-white p-3 shadow-[0_1px_2px_rgb(15_23_42/0.04)] transition hover:border-slate-300"
    >
      <img src={record.thumbnail_url} alt="" loading="lazy" className="size-14 shrink-0 rounded-xl bg-slate-100 object-cover" />
      <div className="min-w-0 flex-1">
        <p className="truncate text-[15px] font-medium text-ink">{record.title}</p>
        <p className="mt-0.5 truncate text-sm text-ink-3">
          {record.sheet_type_label} · {niceDate(record.sheet_date)}
        </p>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          <StatusBadge record={record} />
          {record.source === 'sample' && <Badge>Sample</Badge>}
        </div>
      </div>
      {record.key_total.value && (
        <div className="shrink-0 text-right">
          <p className="text-xs text-ink-3">{record.key_total.label}</p>
          <p className="tnum text-[15px] font-semibold text-ink">{amount(record.key_total.value, record.key_total.unit)}</p>
        </div>
      )}
    </Link>
  )
}

function Skeleton() {
  return (
    <div className="mt-6 space-y-2" aria-hidden>
      {[0, 1, 2].map((i) => (
        <div key={i} className="flex animate-pulse items-center gap-3 rounded-2xl border border-line bg-white p-3">
          <div className="size-14 rounded-xl bg-slate-100" />
          <div className="flex-1 space-y-2">
            <div className="h-4 w-2/3 rounded bg-slate-100" />
            <div className="h-3 w-1/3 rounded bg-slate-100" />
          </div>
        </div>
      ))}
    </div>
  )
}

export default function HistoryPage() {
  const { types } = useSheetTypes()
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState(params.get('q') ?? '')
  const debouncedQ = useDebounced(q.trim(), 350)
  const sheetType = params.get('type') ?? ''
  const dateFrom = params.get('from') ?? ''
  const dateTo = params.get('to') ?? ''

  const [approved, setApproved] = useState<RecordSummary[]>([])
  const [approvedCount, setApprovedCount] = useState(0)
  const [drafts, setDrafts] = useState<RecordSummary[]>([])
  const [draftCount, setDraftCount] = useState(0)
  const [page, setPage] = useState(1)
  const [hasMore, setHasMore] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const requestId = useRef(0)

  useEffect(() => {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (debouncedQ) next.set('q', debouncedQ)
        else next.delete('q')
        return next
      },
      { replace: true },
    )
  }, [debouncedQ, setParams])

  const filters: RecordFilters = useMemo(
    () => ({ q: debouncedQ, sheet_type: sheetType, date_from: dateFrom, date_to: dateTo }),
    [debouncedQ, sheetType, dateFrom, dateTo],
  )
  const anyFilter = Boolean(debouncedQ || sheetType || dateFrom || dateTo)

  const load = useCallback(async () => {
    const current = ++requestId.current
    setLoading(true)
    setError(null)
    try {
      const [done, open] = await Promise.all([
        recordsApi.list({ ...filters, status: 'approved', page: 1, page_size: PAGE_SIZE }),
        recordsApi.list({ ...filters, status: 'draft', page: 1, page_size: 50 }),
      ])
      if (current !== requestId.current) return
      setApproved(done.results)
      setApprovedCount(done.count)
      setHasMore(Boolean(done.next))
      setPage(1)
      setDrafts(open.results)
      setDraftCount(open.count)
    } catch (caught) {
      if (current === requestId.current) setError(errorMessage(caught, 'Could not load your records.'))
    } finally {
      if (current === requestId.current) setLoading(false)
    }
  }, [filters])

  useEffect(() => {
    void load()
  }, [load])

  const loadMore = async () => {
    setLoadingMore(true)
    try {
      const next = await recordsApi.list({ ...filters, status: 'approved', page: page + 1, page_size: PAGE_SIZE })
      setApproved((previous) => [...previous, ...next.results])
      setPage(page + 1)
      setHasMore(Boolean(next.next))
    } catch (caught) {
      setError(errorMessage(caught))
    } finally {
      setLoadingMore(false)
    }
  }

  const setFilter = (key: string, value: string) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (value) next.set(key, value)
        else next.delete(key)
        return next
      },
      { replace: true },
    )

  const clearFilters = () => {
    setQ('')
    setParams(new URLSearchParams(), { replace: true })
  }

  const exportFiltered = async () => {
    setExporting(true)
    setExportError(null)
    try {
      await recordsApi.exportFiltered(filters)
    } catch (caught) {
      setExportError(errorMessage(caught))
    } finally {
      setExporting(false)
    }
  }

  const exportButton = (extra: string) => (
    <Button className={extra} busy={exporting} disabled={loading || approvedCount === 0} onClick={exportFiltered}>
      {!exporting && <Download className="size-4" aria-hidden />} Download Excel{anyFilter ? ' (filtered)' : ''}
    </Button>
  )

  return (
    <div className="py-5 lg:py-8">
      <div className="flex items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">History</h1>
          <p className="mt-1 text-[15px] text-ink-3">Approved sheets, plus drafts that still need review.</p>
        </div>
        {exportButton('hidden sm:inline-flex')}
      </div>

      <Card className="mt-4 p-3 sm:p-4">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-5 -translate-y-1/2 text-ink-3" aria-hidden />
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search names, jobs, clients, items, notes"
            aria-label="Search records"
            className={`${field} pl-10`}
          />
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-[1.5fr_1fr_1fr_auto] sm:items-end">
          <label className="col-span-2 sm:col-span-1">
            <span className="mb-1 block text-xs font-medium text-ink-3">Sheet type</span>
            <select value={sheetType} onChange={(e) => setFilter('type', e.target.value)} className={field}>
              <option value="">All sheet types</option>
              {types.map((t) => (
                <option key={t.key} value={t.key}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span className="mb-1 block text-xs font-medium text-ink-3">From</span>
            <input type="date" value={dateFrom} max={dateTo || undefined} onChange={(e) => setFilter('from', e.target.value)} className={field} />
          </label>
          <label>
            <span className="mb-1 block text-xs font-medium text-ink-3">To</span>
            <input type="date" value={dateTo} min={dateFrom || undefined} onChange={(e) => setFilter('to', e.target.value)} className={field} />
          </label>
          {anyFilter && (
            <Button tone="ghost" className="col-span-2 sm:col-span-1" onClick={clearFilters}>
              <X className="size-4" aria-hidden /> Clear
            </Button>
          )}
        </div>
      </Card>
      {exportButton('mt-3 w-full sm:hidden')}
      {exportError && (
        <div className="mt-3">
          <Notice tone="danger">{exportError}</Notice>
        </div>
      )}

      {loading ? (
        <Skeleton />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void load()} />
      ) : approvedCount === 0 && draftCount === 0 ? (
        <Card className="mt-6 flex flex-col items-center px-6 py-12 text-center">
          <div className="flex size-12 items-center justify-center rounded-full bg-slate-100 text-ink-3">
            <FileSearch className="size-6" aria-hidden />
          </div>
          <p className="mt-3 font-semibold">{anyFilter ? 'Nothing matches these filters' : 'No sheets yet'}</p>
          <p className="mt-1 max-w-xs text-sm text-ink-3">
            {anyFilter ? 'Try a different search or clear the filters.' : 'Scan your first sheet, or try a sample to see how it works.'}
          </p>
          {anyFilter ? (
            <Button className="mt-4" onClick={clearFilters}>
              Clear filters
            </Button>
          ) : (
            <Link to="/" className="mt-4 inline-flex min-h-11 items-center gap-2 rounded-xl bg-brand px-4 font-medium text-white hover:bg-brand-dark">
              <ScanLine className="size-4" aria-hidden /> Scan a sheet
            </Link>
          )}
        </Card>
      ) : (
        <>
          {drafts.length > 0 && (
            <section className="mt-6">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
                <span className="size-2 rounded-full bg-amber-500" aria-hidden /> Needs review
                <span className="font-normal text-ink-3">{draftCount}</span>
              </h2>
              <div className="mt-2 space-y-2">
                {drafts.map((record) => (
                  <RecordRow key={record.id} record={record} />
                ))}
              </div>
            </section>
          )}
          <section className="mt-6">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <span className="size-2 rounded-full bg-brand" aria-hidden /> Approved
              <span className="font-normal text-ink-3">{approvedCount}</span>
            </h2>
            {approved.length === 0 ? (
              <p className="mt-2 rounded-2xl border border-dashed border-line px-4 py-6 text-center text-sm text-ink-3">
                {anyFilter ? 'No approved records match these filters.' : 'Approved records show up here.'}
              </p>
            ) : (
              <div className="mt-2 space-y-2">
                {approved.map((record) => (
                  <RecordRow key={record.id} record={record} />
                ))}
              </div>
            )}
            {hasMore && (
              <Button block className="mt-3" busy={loadingMore} onClick={loadMore}>
                Show more
              </Button>
            )}
          </section>
        </>
      )}
    </div>
  )
}
