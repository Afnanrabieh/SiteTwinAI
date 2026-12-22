import { FileText, Home, UploadCloud } from 'lucide-react'

export const sidebarItems = [
  { to: '/', label: 'Dashboard', icon: Home, end: true },
  { to: '/new-project', label: 'Data Input', icon: UploadCloud, end: false },
  { to: '/reports', label: 'History / Reports', icon: FileText, end: false },
]
