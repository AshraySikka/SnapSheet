import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

import { errorMessage } from '../api/client'
import { recordsApi } from '../api/endpoints'
import type { SheetTypeDef } from '../api/types'

interface SheetTypesValue {
  types: SheetTypeDef[]
  byKey: Record<string, SheetTypeDef>
  loading: boolean
  error: string | null
  reload: () => void
}

const SheetTypesContext = createContext<SheetTypesValue | null>(null)

export function SheetTypesProvider({ children }: { children: ReactNode }) {
  const [types, setTypes] = useState<SheetTypeDef[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const reload = useCallback(() => {
    setLoading(true)
    setError(null)
    recordsApi
      .sheetTypes()
      .then(setTypes)
      .catch((caught) => setError(errorMessage(caught, 'Could not load sheet types.')))
      .finally(() => setLoading(false))
  }, [])

  useEffect(reload, [reload])

  const value = useMemo(
    () => ({ types, byKey: Object.fromEntries(types.map((t) => [t.key, t])), loading, error, reload }),
    [types, loading, error, reload],
  )
  return <SheetTypesContext.Provider value={value}>{children}</SheetTypesContext.Provider>
}

export function useSheetTypes(): SheetTypesValue {
  const value = useContext(SheetTypesContext)
  if (!value) throw new Error('useSheetTypes must be used inside SheetTypesProvider')
  return value
}
