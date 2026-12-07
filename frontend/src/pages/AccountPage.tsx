import { LogOut, ShieldCheck } from 'lucide-react'
import { useState } from 'react'

import { Button, Card } from '../components/ui'
import { useAuth } from '../context/AuthContext'

export default function AccountPage() {
  const { user, logout } = useAuth()
  const [busy, setBusy] = useState(false)

  return (
    <div className="mx-auto max-w-lg py-5 lg:py-10">
      <h1 className="text-2xl font-semibold tracking-tight">Account</h1>
      <Card className="mt-4 p-5">
        <p className="text-sm text-ink-3">Signed in as</p>
        <p className="mt-0.5 break-all font-medium text-ink">{user?.email}</p>
        <Button
          className="mt-5"
          block
          busy={busy}
          onClick={async () => {
            setBusy(true)
            await logout()
          }}
        >
          {!busy && <LogOut className="size-4" aria-hidden />} Sign out
        </Button>
      </Card>
      <Card className="mt-4 p-5 text-sm text-ink-2">
        <p className="flex items-center gap-2 font-medium text-ink">
          <ShieldCheck className="size-4 text-brand" aria-hidden /> About SnapSheet
        </p>
        <p className="mt-2">SnapSheet reads your paper sheets and checks the math. You review every value before anything is saved.</p>
        <p className="mt-2">It checks arithmetic only. It does not give legal, tax or employment advice, and it does not check compliance with any law.</p>
        <p className="mt-2">Photos are private to your account. Location and other photo data are removed when you upload.</p>
      </Card>
    </div>
  )
}
