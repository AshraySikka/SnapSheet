import {
  Banknote,
  Camera,
  CircleCheck,
  Clock,
  FileSpreadsheet,
  Hammer,
  ImageIcon,
  ImageOff,
  RefreshCw,
  RotateCcw,
  RotateCw,
  Scissors,
  Sparkles,
  Utensils,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, useRef, useState, type ChangeEvent } from 'react'
import { useNavigate } from 'react-router-dom'

import { errorMessage } from '../api/client'
import { recordsApi } from '../api/endpoints'
import { Button, Card, ErrorState, Notice, PageLoader } from '../components/ui'
import { useSheetTypes } from '../context/SheetTypesContext'
import { fileSize } from '../lib/format'

const ICONS: Record<string, LucideIcon> = {
  restaurant_tip_split: Utensils,
  salon_daily_services: Scissors,
  cleaning_timesheet: Clock,
  trades_job_sheet: Hammer,
  shop_cash_count: Banknote,
}
const MAX_BYTES = 10 * 1024 * 1024
const ACCEPT = 'image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif'
const fileButton =
  'inline-flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-xl px-4 text-[15px] font-medium shadow-sm transition-colors focus-within:ring-2 focus-within:ring-brand/40'

function PreviewBox({ src, rotation, failed, onError }: { src: string | null; rotation: number; failed: boolean; onError: () => void }) {
  const box = useRef<HTMLDivElement>(null)
  const [natural, setNatural] = useState<{ w: number; h: number } | null>(null)
  const [size, setSize] = useState({ w: 0, h: 0 })

  useEffect(() => {
    const element = box.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => setSize({ w: entry.contentRect.width, h: entry.contentRect.height }))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  let scale = 1
  if (natural && size.w && (rotation === 90 || rotation === 270)) {
    const fit = Math.min(1, size.w / natural.w, size.h / natural.h)
    scale = Math.min(1, size.w / (natural.h * fit), size.h / (natural.w * fit))
  }

  return (
    <div ref={box} className="relative flex h-72 items-center justify-center overflow-hidden rounded-2xl bg-slate-100 sm:h-96">
      {src && !failed ? (
        <img
          src={src}
          alt="Preview of your photo"
          onLoad={(e) => setNatural({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })}
          onError={onError}
          className="max-h-full max-w-full object-contain transition-transform duration-200"
          style={{ transform: `rotate(${rotation}deg) scale(${scale})` }}
        />
      ) : (
        <div className="px-6 text-center text-sm text-ink-3">
          <ImageOff className="mx-auto mb-2 size-8" aria-hidden />
          This browser cannot preview the file. You can still upload it.
          {rotation ? ` It will be turned ${rotation} degrees.` : ''}
        </div>
      )}
    </div>
  )
}

export default function ScanPage() {
  const { types, loading, error, reload } = useSheetTypes()
  const navigate = useNavigate()
  const [selected, setSelected] = useState<string | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [previewFailed, setPreviewFailed] = useState(false)
  const [rotation, setRotation] = useState(0)
  const [uploading, setUploading] = useState(false)
  const [sampleBusy, setSampleBusy] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const photoStep = useRef<HTMLDivElement>(null)

  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview)
  }, [preview])

  if (loading) return <PageLoader />
  if (error) return <ErrorState message={error} onRetry={reload} />

  const type = types.find((t) => t.key === selected)

  const choose = (key: string) => {
    setSelected(key)
    setMessage(null)
    window.setTimeout(() => photoStep.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60)
  }

  const onFile = (event: ChangeEvent<HTMLInputElement>) => {
    const picked = event.target.files?.[0]
    event.target.value = ''
    if (!picked) return
    if (picked.size > MAX_BYTES) {
      setMessage(`That photo is ${fileSize(picked.size)}. Photos must be 10 MB or smaller.`)
      return
    }
    setFile(picked)
    setRotation(0)
    setPreviewFailed(false)
    setMessage(null)
    setPreview(URL.createObjectURL(picked))
  }

  const upload = async () => {
    if (!file || !selected) return
    setUploading(true)
    setMessage(null)
    try {
      const record = await recordsApi.upload(selected, file, rotation)
      navigate(`/records/${record.id}`)
    } catch (caught) {
      setMessage(errorMessage(caught, 'Upload failed. Try again.'))
      setUploading(false)
    }
  }

  const trySample = async (key: string) => {
    setSampleBusy(key)
    setMessage(null)
    try {
      const record = await recordsApi.sample(key)
      navigate(`/records/${record.id}`)
    } catch (caught) {
      setMessage(errorMessage(caught))
      setSampleBusy(null)
    }
  }

  return (
    <div className="py-5 lg:py-8">
      <h1 className="text-2xl font-semibold tracking-tight">Scan a sheet</h1>
      <p className="mt-1 text-[15px] text-ink-3">Pick the kind of sheet, then take a photo. You check every value before it is saved.</p>

      {message && !selected && (
        <div className="mt-4">
          <Notice tone="danger">{message}</Notice>
        </div>
      )}

      <h2 className="mt-6 text-sm font-semibold uppercase tracking-wide text-ink-3">1. Sheet type</h2>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {types.map((t) => {
          const Icon = ICONS[t.key] ?? FileSpreadsheet
          const active = selected === t.key
          return (
            <div
              key={t.key}
              className={`flex flex-col rounded-2xl border bg-white p-4 shadow-sm transition ${active ? 'border-brand ring-2 ring-brand/20' : 'border-line hover:border-slate-300'}`}
            >
              <button type="button" onClick={() => choose(t.key)} aria-pressed={active} className="flex min-h-11 w-full flex-1 items-start gap-3 text-left">
                <span className={`flex size-11 shrink-0 items-center justify-center rounded-xl ${active ? 'bg-brand text-white' : 'bg-brand-soft text-brand'}`}>
                  <Icon className="size-5" aria-hidden />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold text-ink">{t.label}</span>
                  <span className="mt-0.5 block text-sm text-ink-3">{t.description}</span>
                </span>
                {active && <CircleCheck className="size-5 shrink-0 text-brand" aria-hidden />}
              </button>
              <div className="mt-3 border-t border-line pt-1">
                <Button tone="ghost" className="-ml-3 text-sm text-brand-dark" busy={sampleBusy === t.key} disabled={sampleBusy !== null} onClick={() => trySample(t.key)}>
                  {sampleBusy !== t.key && <Sparkles className="size-4" aria-hidden />} Try a sample sheet
                </Button>
              </div>
            </div>
          )
        })}
      </div>

      <div ref={photoStep} className="scroll-mt-4">
        {type && (
          <Card className="mt-6 p-4 sm:p-6">
            <h2 className="text-lg font-semibold">2. Photo of your {type.label.toLowerCase()}</h2>
            <p className="mt-0.5 text-sm text-ink-3">Lay the sheet flat in good light and fill the frame.</p>

            {!file ? (
              <div className="mt-4 rounded-2xl border-2 border-dashed border-line bg-slate-50 px-5 py-8 text-center">
                <Camera className="mx-auto size-10 text-brand" aria-hidden />
                <p className="mt-3 text-lg font-semibold">Take photo or upload</p>
                <p className="mt-0.5 text-sm text-ink-3">JPG, PNG, WEBP or HEIC, up to 10 MB</p>
                <div className="mx-auto mt-5 grid max-w-sm gap-2">
                  <label className={`${fileButton} min-h-12 bg-brand text-white hover:bg-brand-dark`}>
                    <input type="file" accept="image/*,.heic,.heif" capture="environment" className="sr-only" onChange={onFile} />
                    <Camera className="size-5" aria-hidden /> Take photo
                  </label>
                  <label className={`${fileButton} border border-line bg-white text-ink hover:bg-slate-50`}>
                    <input type="file" accept={ACCEPT} className="sr-only" onChange={onFile} />
                    <ImageIcon className="size-5" aria-hidden /> Choose from gallery
                  </label>
                </div>
              </div>
            ) : (
              <div className="mt-4">
                <PreviewBox src={preview} rotation={rotation} failed={previewFailed} onError={() => setPreviewFailed(true)} />
                <p className="mt-2 truncate text-sm text-ink-3">
                  {file.name} · {fileSize(file.size)}
                </p>
                <div className="mt-3 grid grid-cols-3 gap-2">
                  <Button onClick={() => setRotation((r) => (r + 270) % 360)} aria-label="Rotate left" disabled={uploading}>
                    <RotateCcw className="size-4" aria-hidden />
                    <span className="hidden sm:inline">Rotate left</span>
                  </Button>
                  <Button onClick={() => setRotation((r) => (r + 90) % 360)} aria-label="Rotate right" disabled={uploading}>
                    <RotateCw className="size-4" aria-hidden />
                    <span className="hidden sm:inline">Rotate right</span>
                  </Button>
                  <label className={`${fileButton} border border-line bg-white text-ink hover:bg-slate-50 ${uploading ? 'pointer-events-none opacity-50' : ''}`}>
                    <input type="file" accept={ACCEPT} className="sr-only" onChange={onFile} disabled={uploading} />
                    <RefreshCw className="size-4" aria-hidden /> Replace
                  </label>
                </div>
                <Button tone="primary" block className="mt-3 min-h-12 text-base" busy={uploading} onClick={upload}>
                  {uploading ? 'Uploading photo' : 'Use this photo'}
                </Button>
              </div>
            )}
            {message && (
              <div className="mt-3">
                <Notice tone="danger">{message}</Notice>
              </div>
            )}
          </Card>
        )}
      </div>
    </div>
  )
}
