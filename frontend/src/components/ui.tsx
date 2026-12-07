import { CircleAlert, LoaderCircle, RefreshCw } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'

type Tone = 'primary' | 'secondary' | 'ghost' | 'danger' | 'danger-ghost'

const TONES: Record<Tone, string> = {
  primary: 'bg-brand text-white shadow-sm hover:bg-brand-dark disabled:bg-brand/45',
  secondary: 'border border-line bg-white text-ink shadow-sm hover:bg-slate-50 disabled:text-ink-3',
  ghost: 'text-ink-2 hover:bg-slate-100 disabled:text-ink-3',
  danger: 'bg-danger text-white shadow-sm hover:bg-rose-700 disabled:opacity-50',
  'danger-ghost': 'text-danger hover:bg-danger-soft disabled:opacity-50',
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: Tone
  busy?: boolean
  block?: boolean
}

export function Button({ tone = 'secondary', busy = false, block = false, className = '', children, disabled, type = 'button', ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || busy}
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 text-[15px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/40 disabled:cursor-not-allowed ${block ? 'w-full' : ''} ${TONES[tone]} ${className}`}
      {...rest}
    >
      {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

export function Card({ className = '', children }: { className?: string; children: ReactNode }) {
  return <div className={`rounded-2xl border border-line bg-white shadow-[0_1px_2px_rgb(15_23_42/0.04)] ${className}`}>{children}</div>
}

type BadgeTone = 'brand' | 'warn' | 'slate' | 'danger'
const BADGES: Record<BadgeTone, string> = {
  brand: 'bg-brand-soft text-brand-dark',
  warn: 'bg-warn-soft text-warn',
  slate: 'bg-slate-100 text-ink-2',
  danger: 'bg-danger-soft text-danger',
}

export function Badge({ tone = 'slate', children }: { tone?: BadgeTone; children: ReactNode }) {
  return <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${BADGES[tone]}`}>{children}</span>
}

export function Spinner({ className = 'size-5' }: { className?: string }) {
  return <LoaderCircle className={`animate-spin text-brand ${className}`} aria-hidden />
}

export function PageLoader({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex min-h-[50vh] flex-col items-center justify-center gap-3 text-ink-3" role="status">
      <Spinner className="size-7" />
      <span className="text-sm">{label}</span>
    </div>
  )
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex min-h-[40vh] flex-col items-center justify-center gap-4 px-6 text-center" role="alert">
      <div className="flex size-12 items-center justify-center rounded-full bg-danger-soft text-danger">
        <CircleAlert className="size-6" aria-hidden />
      </div>
      <p className="max-w-sm text-[15px] text-ink-2">{message}</p>
      {onRetry && (
        <Button onClick={onRetry}>
          <RefreshCw className="size-4" aria-hidden /> Try again
        </Button>
      )}
    </div>
  )
}

export function Notice({ tone = 'warn', children }: { tone?: 'warn' | 'danger' | 'brand'; children: ReactNode }) {
  const styles = {
    warn: 'border-warn-line bg-warn-soft text-warn',
    danger: 'border-rose-200 bg-danger-soft text-danger',
    brand: 'border-emerald-200 bg-brand-soft text-brand-dark',
  }
  return (
    <div className={`flex items-start gap-2 rounded-xl border px-3.5 py-3 text-sm ${styles[tone]}`} role="alert">
      <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div>{children}</div>
    </div>
  )
}
