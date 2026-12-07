import type { ReactNode } from 'react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'

import { AppShell } from './components/AppShell'
import { PageLoader } from './components/ui'
import { AuthProvider, useAuth } from './context/AuthContext'
import { SheetTypesProvider } from './context/SheetTypesContext'
import AccountPage from './pages/AccountPage'
import AuthPage from './pages/AuthPage'
import HistoryPage from './pages/HistoryPage'
import ReviewRoute from './pages/ReviewPage'
import ScanPage from './pages/ScanPage'
import SuccessPage from './pages/SuccessPage'

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <PageLoader />
  if (!user) return <Navigate to="/login" state={{ from: location }} replace />
  return <>{children}</>
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <PageLoader />
  if (user) return <Navigate to="/" replace />
  return <>{children}</>
}

function NotFound() {
  return (
    <div className="py-16 text-center">
      <p className="text-lg font-semibold">Page not found</p>
      <Link to="/" className="mt-3 inline-flex min-h-11 items-center font-medium text-brand-dark hover:underline">
        Go to Scan
      </Link>
    </div>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route
          path="/login"
          element={
            <PublicOnly>
              <AuthPage mode="login" />
            </PublicOnly>
          }
        />
        <Route
          path="/register"
          element={
            <PublicOnly>
              <AuthPage mode="register" />
            </PublicOnly>
          }
        />
        <Route
          element={
            <RequireAuth>
              <SheetTypesProvider>
                <AppShell />
              </SheetTypesProvider>
            </RequireAuth>
          }
        >
          <Route index element={<ScanPage />} />
          <Route path="history" element={<HistoryPage />} />
          <Route path="account" element={<AccountPage />} />
          <Route path="records/:id" element={<ReviewRoute />} />
          <Route path="records/:id/done" element={<SuccessPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </AuthProvider>
  )
}
