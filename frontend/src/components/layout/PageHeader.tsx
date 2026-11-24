import { Bell, ChevronDown, CircleHelp, LogOut, Menu, Settings, UserRound } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { notifications } from '../../features/projects/dashboard-data'
import useShell from './use-shell'
import { useAuth } from '../../features/auth/auth'

const titles: Record<string, { title: string; subtitle: string }> = {
  '/': { title: 'Dashboard', subtitle: 'A clear view of your construction quality.' },
  '/new-project': { title: 'New project', subtitle: 'Set up a design-to-as-built comparison.' },
  '/reports': { title: 'Reports / History', subtitle: 'Your saved analyses and project history.' },
  '/settings': { title: 'Account settings', subtitle: 'Manage your workspace preferences.' },
}

export default function PageHeader() {
  const location = useLocation()
  const navigate = useNavigate()
  const { setMobileOpen, notify } = useShell()
  const { session, logout } = useAuth()
  const user = session?.user
  const projectMatch = location.pathname.match(/^\/projects\/([^/]+)$/)
  const page = projectMatch
    ? { title: 'Analysis workspace', subtitle: 'Design vs. as-built · Demo simulation' }
    : titles[location.pathname] ?? titles['/']

  return (
    <header className="page-header">
      <button className="mobile-menu" aria-label="Open navigation" onClick={() => setMobileOpen(true)}><Menu size={19} /></button>
      <div className="page-heading"><h1>{page.title}</h1><p>{page.subtitle}</p></div>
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
