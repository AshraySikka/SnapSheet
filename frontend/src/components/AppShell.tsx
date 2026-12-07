import { FileSpreadsheet, History, ScanLine, UserRound } from 'lucide-react'
import { Link, NavLink, Outlet, useMatch } from 'react-router-dom'

const NAV = [
  { to: '/', label: 'Scan', icon: ScanLine, end: true },
  { to: '/history', label: 'History', icon: History, end: false },
  { to: '/account', label: 'Account', icon: UserRound, end: false },
]

export function Logo() {
  return (
    <Link to="/" className="flex min-h-11 items-center gap-2.5 text-[17px] font-semibold tracking-tight text-ink">
      <span className="flex size-8 items-center justify-center rounded-lg bg-brand text-white shadow-sm">
        <FileSpreadsheet className="size-[18px]" aria-hidden />
      </span>
      SnapSheet
    </Link>
  )
}

export function AppShell() {
  const onRecord = useMatch('/records/:id')

  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-30 hidden border-b border-line bg-white/85 backdrop-blur md:block">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <Logo />
          <nav className="flex items-center gap-1" aria-label="Main">
            {NAV.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  `flex min-h-11 items-center gap-2 rounded-xl px-3.5 text-[15px] font-medium transition-colors ${
                    isActive ? 'bg-brand-soft text-brand-dark' : 'text-ink-2 hover:bg-slate-100'
                  }`
                }
              >
                <Icon className="size-[18px]" aria-hidden />
                {label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 pb-28 md:px-6 md:pb-14">
        <Outlet />
      </main>

      {!onRecord && (
        <nav className="pb-safe fixed inset-x-0 bottom-0 z-30 border-t border-line bg-white/95 backdrop-blur md:hidden" aria-label="Main">
          <div className="grid grid-cols-3">
            {NAV.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  `flex min-h-16 flex-col items-center justify-center gap-1 text-xs font-medium ${isActive ? 'text-brand' : 'text-ink-3'}`
                }
              >
                <Icon className="size-6" aria-hidden />
                {label}
              </NavLink>
            ))}
          </div>
        </nav>
      )}
    </div>
  )
}
