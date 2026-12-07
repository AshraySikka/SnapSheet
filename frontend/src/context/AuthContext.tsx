import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

import { ensureCsrf } from '../api/client'
import { authApi } from '../api/endpoints'
import type { User } from '../api/types'

interface AuthValue {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    ensureCsrf().catch(() => undefined)
    authApi
      .me()
      .then((result) => setUser(result.user))
      .catch(() => setUser(null))
      .finally(() => setLoading(false))
    const signedOut = () => setUser(null)
    window.addEventListener('snapsheet:signed-out', signedOut)
    return () => window.removeEventListener('snapsheet:signed-out', signedOut)
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    setUser((await authApi.login(email, password)).user)
  }, [])
  const register = useCallback(async (email: string, password: string) => {
    setUser((await authApi.register(email, password)).user)
  }, [])
  const logout = useCallback(async () => {
    try {
      await authApi.logout()
    } finally {
      setUser(null)
    }
  }, [])

  const value = useMemo(() => ({ user, loading, login, register, logout }), [user, loading, login, register, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}
