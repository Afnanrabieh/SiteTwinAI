import { Bell, Box, ChevronDown, CircleHelp, LogOut, Menu, Settings, UserRound } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { notifications } from '../../features/projects/dashboard-data'
import { getProjects } from '../../features/projects/projects-store'
import useShell from './use-shell'
import { useAuth } from '../../features/auth/auth'

// How far along the design-to-as-built workflow each route sits. The bar is a wayfinding
// aid for the pipeline, not a measurement of any analysis.
function workflowProgress(pathname: string): number {
  if (/\/point-cloud\/viewer$/.test(pathname)) return 75
  if (/\/point-cloud\/preprocessing$/.test(pathname)) return 55
  if (/\/point-cloud$/.test(pathname)) return 35
  if (/^\/projects\/[^/]+$/.test(pathname)) return 90
  if (pathname === '/new-project') return 15
  if (pathname === '/reports') return 100
  return 0
}

function readProjects() {
  try {
    return getProjects()
  } catch {
    return []
  }
}

export default function PageHeader() {
  const location = useLocation()
  const navigate = useNavigate()
  const { setMobileOpen, notify } = useShell()
  const { session, logout } = useAuth()
  const user = session?.user
  const projects = readProjects()
  const projectId = location.pathname.match(/^\/projects\/([^/]+)/)?.[1]
  const activeProject = projects.find((project) => project.id === projectId)
  const progress = workflowProgress(location.pathname)

  return (
    <header className="page-header">
      <button className="mobile-menu" aria-label="Open navigation" onClick={() => setMobileOpen(true)}><Menu size={19} /></button>
      <details className="menu-popover">
        <summary className="project-switch">
          <Box size={16} strokeWidth={1.8} />
          <span>Project:</span>
          <strong>{activeProject ? activeProject.name : 'All projects'}</strong>
          <ChevronDown size={14} />
        </summary>
        <div className="popover-card project-menu">
          <small>SWITCH PROJECT</small>
          {projects.slice(0, 5).map((project) => (
            <Link key={project.id} to={`/projects/${project.id}`}>{project.name}<small>{project.code} · {project.level}</small></Link>
          ))}
          <Link to="/new-project">New project<small>Upload a design model and an as-built scan</small></Link>
        </div>
      </details>
      <span className="status-pill"><i />Ready</span>
      <div className="header-progress" role="group" aria-label="Workflow progress">
        <span>{progress}%</span>
        <i><b style={{ width: `${progress}%` }} /></i>
      </div>
      <div className="header-actions">
        <details className="menu-popover">
          <summary className="icon-button notification-button" aria-label="Notifications">
            <Bell size={18} /><span className="notification-count">{notifications.length}</span>
          </summary>
          <div className="popover-card notifications-card">
            <div className="popover-heading"><strong>Notifications</strong><span>2 new</span></div>
            {notifications.map((item) => <div className="notification-row" key={item.id}><i /><div><strong>{item.title}</strong><p>{item.detail}</p><small>{item.time}</small></div></div>)}
            <button className="text-action" onClick={() => notify('You are all caught up.')}>Mark all as read</button>
          </div>
        </details>
        <details className="menu-popover profile-popover">
          <summary className="profile-trigger"><span className="avatar">{user?.initials || 'ML'}</span><span className="profile-trigger-name">{user?.name || 'Maya Levin'}</span><ChevronDown size={14} /></summary>
          <div className="popover-card profile-menu">
            <button onClick={() => navigate('/settings')}><UserRound size={15} />My profile</button>
            <button onClick={() => navigate('/settings')}><Settings size={15} />Account settings</button>
            <button onClick={() => notify('Help center is coming soon.')}><CircleHelp size={15} />Help</button>
            <button onClick={() => { logout(); navigate('/login', { replace: true }) }}><LogOut size={15} />Sign out</button>
          </div>
        </details>
      </div>
    </header>
  )
}
