import { useMemo, useState, type ReactNode } from 'react'
import { ShellContext } from './shell-context'

export default function ShellProvider({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const [toast, setToast] = useState('')

  function notify(message: string) {
    setToast(message)
    window.setTimeout(() => setToast(''), 3200)
  }

  const value = useMemo(
    () => ({ mobileOpen, setMobileOpen, collapsed, setCollapsed, notify, toast }),
    [mobileOpen, collapsed, toast],
  )
  return <ShellContext.Provider value={value}>{children}</ShellContext.Provider>
}
