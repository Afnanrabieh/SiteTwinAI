import { useContext } from 'react'
import { ShellContext } from './shell-context'

export default function useShell() {
  const context = useContext(ShellContext)
  if (!context) throw new Error('useShell must be used inside ShellProvider')
  return context
}
