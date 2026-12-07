import { useCallback, useEffect, useRef, useState } from 'react'

import { errorMessage } from '../api/client'
import { recordsApi, type RecordPatch } from '../api/endpoints'
import type { RecordDetail } from '../api/types'

export function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const list = window.matchMedia(query)
    const update = () => setMatches(list.matches)
    update()
    list.addEventListener('change', update)
    return () => list.removeEventListener('change', update)
  }, [query])
  return matches
}

export function useDebounced<T>(value: T, delay = 350): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay)
    return () => window.clearTimeout(timer)
  }, [value, delay])
  return debounced
}

export type SaveStatus = 'idle' | 'pending' | 'saving' | 'error'

/**
 * Debounced saving that never lets an older response win.
 *
 * Only one PATCH is in flight at a time, so the server always receives edits
 * in order. Each response says whether newer local edits exist; if they do,
 * the caller keeps its local values and waits for the next response.
 */
export function useSaveQueue(recordId: string, onSaved: (record: RecordDetail, isLatest: boolean) => void, delay = 600) {
  const [status, setStatus] = useState<SaveStatus>('idle')
  const [error, setError] = useState<string | null>(null)
  const pending = useRef<RecordPatch | null>(null)
  const inFlight = useRef(false)
  const timer = useRef<number | undefined>(undefined)
  const editCount = useRef(0)
  const callback = useRef(onSaved)

  useEffect(() => {
    callback.current = onSaved
  }, [onSaved])

  const run = useCallback(async (): Promise<void> => {
    window.clearTimeout(timer.current)
    if (inFlight.current) return
    const patch = pending.current
    if (!patch) {
      setStatus('idle')
      return
    }
    pending.current = null
    inFlight.current = true
    setStatus('saving')
    setError(null)
    const editsAtSend = editCount.current
    try {
      const record = await recordsApi.update(recordId, patch)
      inFlight.current = false
      callback.current(record, editsAtSend === editCount.current)
      if (pending.current) {
        void run()
      } else {
        setStatus('idle')
      }
    } catch (caught) {
      inFlight.current = false
      pending.current = { ...patch, ...(pending.current ?? {}) }
      setStatus('error')
      setError(errorMessage(caught, 'Could not save your changes.'))
    }
  }, [recordId])

  const schedule = useCallback(
    (patch: RecordPatch) => {
      pending.current = { ...(pending.current ?? {}), ...patch }
      editCount.current += 1
      setStatus((current) => (current === 'saving' ? current : 'pending'))
      window.clearTimeout(timer.current)
      timer.current = window.setTimeout(() => void run(), delay)
    },
    [run, delay],
  )

  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (pending.current || inFlight.current) event.preventDefault()
    }
    window.addEventListener('beforeunload', warn)
    return () => {
      window.removeEventListener('beforeunload', warn)
      window.clearTimeout(timer.current)
      if (pending.current && !inFlight.current) void run() // Save what is left when leaving the page.
    }
  }, [run])

  return { status, error, schedule, retry: run }
}
