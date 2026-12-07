import { CircleCheck, Download, Eye, ScanLine } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'

import { errorMessage } from '../api/client'
import { recordsApi } from '../api/endpoints'
import type { RecordDetail } from '../api/types'
import { Button, Card, ErrorState, Notice, PageLoader } from '../components/ui'
import { amount, niceDate, plural } from '../lib/format'

export default function SuccessPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [record, setRecord] = useState<RecordDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState<string | null>(null)

  useEffect(() => {
    recordsApi
      .get(id)
      .then(setRecord)
      .catch((caught) => setError(errorMessage(caught, 'Could not load this record.')))
  }, [id])

  if (error) return <ErrorState message={error} />
  if (!record) return <PageLoader />
  if (record.status !== 'approved') return <Navigate to={`/records/${id}`} replace />

  const download = async () => {
    setDownloading(true)
    setDownloadError(null)
    try {
      await recordsApi.exportOne(id)
    } catch (caught) {
      setDownloadError(errorMessage(caught))
    } finally {
      setDownloading(false)
    }
  }

  const issues = record.open_issues
  return (
    <div className="mx-auto max-w-md py-10 text-center lg:py-16">
      <div className="mx-auto flex size-16 items-center justify-center rounded-full bg-brand-soft text-brand">
        <CircleCheck className="size-9" aria-hidden />
      </div>
      <h1 className="mt-5 text-2xl font-semibold tracking-tight">Saved</h1>
      <p className="mt-1 text-ink-2">{record.title}</p>

      <Card className="mt-6 divide-y divide-line text-left">
        <div className="flex justify-between gap-4 px-4 py-3 text-sm">
          <span className="text-ink-3">Type</span>
          <span className="font-medium">{record.sheet_type_label}</span>
        </div>
        <div className="flex justify-between gap-4 px-4 py-3 text-sm">
          <span className="text-ink-3">Date</span>
          <span className="font-medium">{niceDate(record.sheet_date)}</span>
        </div>
        {record.key_total.value && (
          <div className="flex justify-between gap-4 px-4 py-3 text-sm">
            <span className="text-ink-3">{record.key_total.label}</span>
            <span className="tnum font-medium">{amount(record.key_total.value, record.key_total.unit)}</span>
          </div>
        )}
        <div className="flex justify-between gap-4 px-4 py-3 text-sm">
          <span className="text-ink-3">Checks</span>
          <span className={`font-medium ${record.approved_with_issues ? 'text-warn' : 'text-brand-dark'}`}>
            {record.approved_with_issues ? `Approved with ${plural(issues, 'open issue')}` : 'All checks passed'}
          </span>
        </div>
      </Card>

      {downloadError && (
        <div className="mt-4 text-left">
          <Notice tone="danger">{downloadError}</Notice>
        </div>
      )}
      <div className="mt-6 grid gap-2">
        <Button tone="primary" className="min-h-12" busy={downloading} onClick={download}>
          {!downloading && <Download className="size-4" aria-hidden />} Download Excel
        </Button>
        <Button onClick={() => navigate(`/records/${id}`)}>
          <Eye className="size-4" aria-hidden /> View record
        </Button>
        <Button tone="ghost" onClick={() => navigate('/')}>
          <ScanLine className="size-4" aria-hidden /> Scan another sheet
        </Button>
      </div>
    </div>
  )
}
