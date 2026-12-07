import { ChevronDown, ChevronUp, ImageOff, Maximize2, Minimize2, X, ZoomIn, ZoomOut } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'
import { createPortal } from 'react-dom'

import { Button, Card, Spinner } from './ui'

const MAX_SCALE = 6

export function ZoomableImage({ src, alt, dark = false }: { src: string; alt: string; dark?: boolean }) {
  const box = useRef<HTMLDivElement>(null)
  const [view, setView] = useState({ scale: 1, x: 0, y: 0 })
  const [loaded, setLoaded] = useState(false)
  const [failed, setFailed] = useState(false)
  const pointers = useRef(new Map<number, { x: number; y: number }>())
  const pinch = useRef<{ distance: number; scale: number } | null>(null)

  const clamp = useCallback((scale: number, x: number, y: number) => {
    const element = box.current
    const s = Math.min(MAX_SCALE, Math.max(1, scale))
    if (!element) return { scale: s, x, y }
    const maxX = ((s - 1) * element.clientWidth) / 2
    const maxY = ((s - 1) * element.clientHeight) / 2
    return { scale: s, x: Math.min(maxX, Math.max(-maxX, x)), y: Math.min(maxY, Math.max(-maxY, y)) }
  }, [])

  const zoomBy = useCallback((factor: number) => setView((v) => clamp(v.scale * factor, v.x * factor, v.y * factor)), [clamp])

  useEffect(() => {
    const element = box.current
    if (!element) return
    const onWheel = (event: WheelEvent) => {
      event.preventDefault()
      zoomBy(event.deltaY < 0 ? 1.15 : 1 / 1.15)
    }
    element.addEventListener('wheel', onWheel, { passive: false })
    return () => element.removeEventListener('wheel', onWheel)
  }, [zoomBy])

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    event.currentTarget.setPointerCapture(event.pointerId)
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY })
    if (pointers.current.size === 2) {
      const [a, b] = [...pointers.current.values()]
      pinch.current = { distance: Math.hypot(a.x - b.x, a.y - b.y) || 1, scale: view.scale }
    }
  }
  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const previous = pointers.current.get(event.pointerId)
    if (!previous) return
    const next = { x: event.clientX, y: event.clientY }
    pointers.current.set(event.pointerId, next)
    if (pointers.current.size === 2 && pinch.current) {
      const [a, b] = [...pointers.current.values()]
      const scale = pinch.current.scale * (Math.hypot(a.x - b.x, a.y - b.y) / pinch.current.distance)
      setView((v) => clamp(scale, v.x, v.y))
    } else if (pointers.current.size === 1) {
      setView((v) => (v.scale > 1 ? clamp(v.scale, v.x + next.x - previous.x, v.y + next.y - previous.y) : v))
    }
  }
  const onPointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    pointers.current.delete(event.pointerId)
    if (pointers.current.size < 2) pinch.current = null
  }

  const control = dark ? 'bg-white/15 text-white hover:bg-white/25' : 'bg-white text-ink-2 hover:bg-slate-50'
  return (
    <div className="relative h-full w-full overflow-hidden">
      <div
        ref={box}
        className={`h-full w-full touch-none select-none ${view.scale > 1 ? 'cursor-grab active:cursor-grabbing' : 'cursor-zoom-in'}`}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onDoubleClick={() => setView((v) => (v.scale > 1 ? { scale: 1, x: 0, y: 0 } : clamp(2.5, 0, 0)))}
      >
        {!failed && (
          <img
            src={src}
            alt={alt}
            draggable={false}
            onLoad={() => setLoaded(true)}
            onError={() => setFailed(true)}
            className="h-full w-full object-contain"
            style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})` }}
          />
        )}
      </div>
      {!loaded && !failed && (
        <div className="absolute inset-0 flex items-center justify-center">
          <Spinner className="size-7" />
        </div>
      )}
      {failed && (
        <div className={`absolute inset-0 flex flex-col items-center justify-center gap-2 text-sm ${dark ? 'text-white/80' : 'text-ink-3'}`}>
          <ImageOff className="size-7" aria-hidden />
          Could not load the photo.
        </div>
      )}
      <div className="absolute bottom-3 right-3 flex gap-1 rounded-2xl p-1 shadow-lg backdrop-blur">
        <button type="button" className={`flex size-11 items-center justify-center rounded-xl ${control}`} onClick={() => zoomBy(1 / 1.4)} aria-label="Zoom out">
          <ZoomOut className="size-5" aria-hidden />
        </button>
        <button type="button" className={`flex size-11 items-center justify-center rounded-xl ${control}`} onClick={() => setView({ scale: 1, x: 0, y: 0 })} aria-label="Fit photo">
          <Minimize2 className="size-5" aria-hidden />
        </button>
        <button type="button" className={`flex size-11 items-center justify-center rounded-xl ${control}`} onClick={() => zoomBy(1.4)} aria-label="Zoom in">
          <ZoomIn className="size-5" aria-hidden />
        </button>
      </div>
    </div>
  )
}

export function PhotoPanel({ src, onFullscreen }: { src: string; onFullscreen: () => void }) {
  return (
    <Card className="flex h-full flex-col overflow-hidden">
      <div className="flex items-center justify-between border-b border-line px-4 py-1.5">
        <span className="text-sm font-medium text-ink-2">Photo</span>
        <Button tone="ghost" onClick={onFullscreen}>
          <Maximize2 className="size-4" aria-hidden /> Full screen
        </Button>
      </div>
      <div className="min-h-0 flex-1 bg-slate-100">
        <ZoomableImage src={src} alt="Photo of the sheet" />
      </div>
    </Card>
  )
}

export function MobilePhoto({ preview, thumbnail, onFullscreen }: { preview: string; thumbnail: string; onFullscreen: () => void }) {
  const [open, setOpen] = useState(true)
  return (
    <div className="sticky top-0 z-20 -mx-4 border-b border-line bg-white/95 backdrop-blur">
      {open ? (
        <div>
          <button type="button" className="block w-full bg-slate-100" onClick={onFullscreen} aria-label="Open the photo full screen to zoom">
            <img src={preview} alt="Photo of the sheet" className="h-[34vh] w-full object-contain" />
          </button>
          <div className="flex items-center justify-between px-4">
            <span className="text-xs text-ink-3">Tap the photo to zoom</span>
            <Button tone="ghost" onClick={() => setOpen(false)}>
              <ChevronUp className="size-4" aria-hidden /> Hide photo
            </Button>
          </div>
        </div>
      ) : (
        <button type="button" onClick={() => setOpen(true)} className="flex min-h-14 w-full items-center gap-3 px-4 py-2 text-left">
          <img src={thumbnail} alt="" className="size-10 rounded-lg bg-slate-100 object-cover" />
          <span className="text-sm font-medium text-ink-2">Show photo</span>
          <ChevronDown className="ml-auto size-5 text-ink-3" aria-hidden />
        </button>
      )}
    </div>
  )
}

export function FullscreenPhoto({ src, onClose }: { src: string; onClose: () => void }) {
  const close = useRef(onClose)
  useEffect(() => {
    close.current = onClose
  }, [onClose])
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && close.current()
    window.addEventListener('keydown', onKey)
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = overflow
    }
  }, [])
  return createPortal(
    <div role="dialog" aria-modal="true" aria-label="Photo" className="fixed inset-0 z-50 bg-slate-950">
      <ZoomableImage src={src} alt="Photo of the sheet" dark />
      <button
        type="button"
        onClick={onClose}
        className="absolute right-3 top-3 flex size-11 items-center justify-center rounded-full bg-white/15 text-white hover:bg-white/25"
        style={{ marginTop: 'env(safe-area-inset-top)' }}
        aria-label="Close photo"
      >
        <X className="size-5" aria-hidden />
      </button>
    </div>,
    document.body,
  )
}
