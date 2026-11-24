import { FileText, LayoutDashboard, Plus } from 'lucide-react'

export const sidebarItems = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/new-project', label: 'New Project', icon: Plus, end: false },
  { to: '/reports', label: 'Reports / History', icon: FileText, end: false },
]
