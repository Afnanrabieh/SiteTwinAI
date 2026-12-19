import { ChevronLeft, ChevronRight, HelpCircle } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { currentUser } from '../../features/projects/dashboard-data'
import Logo from '../common/Logo'
import { sidebarItems } from './nav'
import useShell from './use-shell'
import { useAuth } from '../../features/auth/auth'
import cityscape from '../../assets/images/wireframe-city.jpg'

export default function AppSidebar() {
  const { mobileOpen, setMobileOpen, collapsed, setCollapsed, notify } = useShell()
  const { session } = useAuth()
  const user = session?.user
  return (
    <>
      {mobileOpen && <button className="sidebar-backdrop" aria-label="Close menu" onClick={() => setMobileOpen(false)} />}
      <aside className={`app-sidebar ${collapsed ? 'is-collapsed' : ''} ${mobileOpen ? 'is-mobile-open' : ''}`}>
        <div className="sidebar-top">
          <NavLink to="/" className="sidebar-brand" onClick={() => setMobileOpen(false)}><Logo compact={collapsed} /></NavLink>
          <span className="workspace-caption">{collapsed ? 'WS' : '/ WORKSPACE'}</span>
        </div>
        <nav className="sidebar-nav" aria-label="Workspace navigation">
          {sidebarItems.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} title={collapsed ? label : undefined}
              onClick={() => setMobileOpen(false)} className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}>
              <Icon size={18} strokeWidth={1.7} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <p className="sidebar-tagline">Build <em>Smarter.</em><br />Inspect <em>Deeper.</em></p>
        {/* Fills the rail between the tagline and the account block, and shrinks away on a
            short viewport instead of running into the navigation. */}
        <figure className="sidebar-scene" aria-hidden="true">
          <img src={cityscape} alt="" loading="lazy" decoding="async" />
        </figure>
        <div className="sidebar-bottom">
          <button className="sidebar-link sidebar-quiet" onClick={() => notify('Help center is coming soon.')}><HelpCircle size={18} /><span>Help center</span></button>
          <div className="sidebar-profile">
            <span className="avatar">{user?.initials || currentUser.initials}</span>
            <span className="profile-copy"><strong>{user?.name || currentUser.name}</strong><small>{user?.provider === 'google' ? 'Google account' : 'Project engineer'}</small></span>
            <button className="collapse-toggle" onClick={() => setCollapsed(!collapsed)} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
              {collapsed ? <ChevronRight size={15} /> : <ChevronLeft size={15} />}
            </button>
          </div>
        </div>
      </aside>
    </>
  )
}
