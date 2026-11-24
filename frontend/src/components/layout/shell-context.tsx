import { createContext } from 'react'

interface ShellContextValue {
  mobileOpen: boolean
  setMobileOpen: (open: boolean) => void
  collapsed: boolean
  setCollapsed: (collapsed: boolean) => void
  notify: (message: string) => void
  toast: string
}

export const ShellContext = createContext<ShellContextValue | null>(null)
