import { Outlet, useLocation } from 'react-router-dom'
import { useEffect } from 'react'
import { Check } from 'lucide-react'
import AppSidebar from './AppSidebar'
import PageHeader from './PageHeader'
import PageErrorBoundary from '../errors/PageErrorBoundary'
import ShellProvider from './ShellProvider'
import useShell from './use-shell'

function ShellContent() {
  const location = useLocation()
  const { toast } = useShell()
  const isWorkspace = /^\/projects\/[^/]+$/.test(location.pathname)

  useEffect(() => {
    const pipeline = location.pathname.match(/^\/projects\/[^/]+\/point-cloud(?:\/(preprocessing|viewer))?$/)
    const pipelineTitles: Record<string, string> = { preprocessing: 'Preprocessing', viewer: '3D viewer' }
    const title = location.pathname === '/'
      ? 'Dashboard'
      : pipeline
        ? `${pipelineTitles[pipeline[1] ?? ''] ?? 'Data input'} · Point cloud`
        : location.pathname.includes('/projects/')
          ? 'Analysis workspace'
          : location.pathname.slice(1).replaceAll('-', ' ')
    document.title = `${title} · SiteTwin.AI`
    window.scrollTo({ top: 0 })
  }, [location.pathname])

  return (
    <div className="app-frame">
      <AppSidebar />
      <div className="app-main">
        <PageHeader />
        <main className={isWorkspace ? 'page-body page-body-wide' : 'page-body'}>
          <PageErrorBoundary key={location.pathname}><Outlet /></PageErrorBoundary>
          <footer className="page-footer"><span>SiteTwin.AI <i>·</i> Build quality, with clarity.</span><span>DEMO ENVIRONMENT</span></footer>
        </main>
      </div>
      {toast && <div className="toast-message" role="status"><Check size={16} />{toast}</div>}
    </div>
  )
}

export default function AppShell() {
  return <ShellProvider><ShellContent /></ShellProvider>
}
