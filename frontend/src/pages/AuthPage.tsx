import { Eye, EyeOff } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { ApiError, errorMessage } from '../api/client'
import { Logo } from '../components/AppShell'
import { Button, Card, Notice } from '../components/ui'
import { useAuth } from '../context/AuthContext'

const input =
  'h-12 w-full rounded-xl border border-line bg-white px-3.5 text-base text-ink outline-none transition focus:border-brand focus:ring-2 focus:ring-brand/20'

export default function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const { login, register } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [fields, setFields] = useState<Record<string, string>>({})
  const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname ?? '/'
  const isLogin = mode === 'login'

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setFields({})
    try {
      await (isLogin ? login : register)(email.trim(), password)
      navigate(from, { replace: true })
    } catch (caught) {
      const info = caught instanceof ApiError ? (caught.data as { fields?: Record<string, string> } | null) : null
      setFields(info?.fields ?? {})
      setError(errorMessage(caught))
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-dvh flex-col items-center justify-center px-4 py-10">
      <Logo />
      <Card className="mt-6 w-full max-w-sm p-6">
        <h1 className="text-xl font-semibold tracking-tight">{isLogin ? 'Welcome back' : 'Create your account'}</h1>
        <p className="mt-1 text-sm text-ink-3">Turn paper sheets into checked spreadsheets.</p>
        <form className="mt-5 space-y-4" onSubmit={submit} noValidate>
          <div>
            <label htmlFor="email" className="mb-1 block text-sm font-medium">
              Email
            </label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              inputMode="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={Boolean(fields.email)}
              className={input}
            />
            {fields.email && <p className="mt-1 text-sm text-danger">{fields.email}</p>}
          </div>
          <div>
            <label htmlFor="password" className="mb-1 block text-sm font-medium">
              Password
            </label>
            <div className="relative">
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete={isLogin ? 'current-password' : 'new-password'}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                aria-invalid={Boolean(fields.password)}
                className={`${input} pr-12`}
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                className="absolute right-0.5 top-0.5 flex size-11 items-center justify-center rounded-xl text-ink-3 hover:text-ink"
              >
                {showPassword ? <EyeOff className="size-5" aria-hidden /> : <Eye className="size-5" aria-hidden />}
              </button>
            </div>
            {!isLogin && !fields.password && <p className="mt-1 text-xs text-ink-3">At least 8 characters. Avoid common passwords.</p>}
            {fields.password && <p className="mt-1 text-sm text-danger">{fields.password}</p>}
          </div>
          {error && !fields.email && !fields.password && <Notice tone="danger">{error}</Notice>}
          <Button type="submit" tone="primary" block busy={busy} className="min-h-12 text-base">
            {isLogin ? 'Sign in' : 'Create account'}
          </Button>
        </form>
      </Card>
      <p className="mt-5 text-sm text-ink-3">
        {isLogin ? 'New here? ' : 'Have an account? '}
        <Link to={isLogin ? '/register' : '/login'} state={location.state} className="inline-flex min-h-11 items-center font-medium text-brand-dark hover:underline">
          {isLogin ? 'Create an account' : 'Sign in'}
        </Link>
      </p>
    </div>
  )
}
