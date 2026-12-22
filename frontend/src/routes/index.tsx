import { Activity, ArrowRight, ArrowUpRight, Box, Check, ChevronRight, CircleAlert, Play, Ruler, ScanLine, TrendingUp } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { activityFeed, featuredProjects } from '../features/projects/dashboard-data'
import { useAuth } from '../features/auth/auth'
import type { FirebaseDashboardMetrics } from '../features/projects/firebase-projects'
import { formatDeviation } from '../features/projects/projects'
import AppStatCard from '../components/common/StatCard'
import SectionLabel from '../components/common/SectionLabel'
import StatusBadge from '../components/common/StatusBadge'
import WorkflowStrip from '../components/common/WorkflowStrip'
import { getProjects } from '../features/projects/projects-store'
import heroScan from '../assets/images/lidar-scan-interior.jpg'
import sectionScan from '../assets/images/point-cloud-section.jpg'
import cloudImage from '../assets/pointcloud-dark.svg'

const statIcons = { projects: Box, scan: ScanLine, deviation: CircleAlert, conformance: TrendingUp }
const emptyMetrics: FirebaseDashboardMetrics = {
  totalProjects: 0,
  scansAnalyzed: 0,
  deviationsFlagged: 0,
  averageConformance: null,
}

export default function DashboardRoute() {
  const { session } = useAuth()
  const [metrics, setMetrics] = useState(emptyMetrics)
  const [metricsStatus, setMetricsStatus] = useState<'loading' | 'ready' | 'unavailable'>(
    session?.user.id.startsWith('firebase:') ? 'loading' : 'ready',
  )

  useEffect(() => {
    let active = true
    if (!session?.user.id.startsWith('firebase:')) {
      return () => { active = false }
    }

    import('../features/projects/firebase-projects').then(({ getFirebaseDashboardMetrics }) =>
      getFirebaseDashboardMetrics(session.user.id),
    )
      .then((nextMetrics) => {
        if (active) {
          setMetrics(nextMetrics)
          setMetricsStatus('ready')
        }
      })
      .catch(() => {
        if (active) setMetricsStatus('unavailable')
      })
    return () => { active = false }
  }, [session?.user.id])

  const workflowProjectId = (() => {
    try {
      return getProjects()[0]?.id
    } catch {
      return undefined
    }
  })()
  const displayValue = (value: string) => metricsStatus === 'loading' ? '—' : metricsStatus === 'unavailable' ? '—' : value
  const dashboardStats = [
    { label: 'Total projects', value: displayValue(String(metrics.totalProjects)), delta: 'Saved in your Firebase account', icon: 'projects' as const, tone: 'ink' as const },
    { label: 'Scans analyzed', value: displayValue(String(metrics.scansAnalyzed)), delta: 'Completed real analyses', icon: 'scan' as const, tone: 'card' as const },
    { label: 'Deviations flagged', value: displayValue(String(metrics.deviationsFlagged)), delta: 'From completed real analyses', icon: 'deviation' as const, tone: 'signal' as const },
    { label: 'Avg. conformance', value: displayValue(metrics.averageConformance === null ? '—' : `${metrics.averageConformance.toFixed(1)}%`), delta: 'From completed real analyses', icon: 'conformance' as const, tone: 'card' as const },
  ]

  return (
    <div className="dashboard-page">
      <section className="welcome-hero">
        <figure className="hero-photo">
          <img src={heroScan} alt="A laser scanner on a tripod capturing a point cloud of a multi-storey building interior" />
        </figure>
        <div className="hero-copy">
          <span className="hero-kicker"><span className="live-dot" /> CONSTRUCTION · DIGITAL TWIN · AI ANALYSIS</span>
          <h2>SiteTwin <em>AI</em></h2>
          <p className="hero-tagline">From Design to Reality — <em>See the Difference.</em></p>
          <p>Compare your BIM model with real-world LiDAR scans, detect deviations, and explore the full analysis workflow.</p>
          <div className="hero-actions">
            <Link to={workflowProjectId ? `/projects/${workflowProjectId}/point-cloud` : '/new-project'} className="button button-dark button-hero">
              <i><Play size={14} fill="currentColor" /></i> Explore the Workflow <ArrowRight size={15} />
            </Link>
            <Link to="/reports" className="button button-quiet">View project history <ArrowUpRight size={15} /></Link>
          </div>
        </div>
      </section>

      <WorkflowStrip projectId={workflowProjectId} />

      <div className="demo-notice">
        <span>{metricsStatus === 'unavailable' ? 'FIREBASE UNAVAILABLE' : 'FIREBASE METRICS'}</span>
        The totals above come from the analysis runs saved in your Firebase account. The sample
        project rows and activity below them are illustrative placeholders, not measured scan data;
        open a project to see what its own run measured.
      </div>

      <section className="viz-panel" aria-labelledby="viz-heading">
        <div className="viz-head">
          <div>
            <h2 id="viz-heading">3D visualization</h2>
            <p>How a captured scan reads against the design: floors, stairs and facade rebuilt from measured points.</p>
          </div>
          <ul className="viz-legend">
            <li><i className="legend-design" />Design model</li>
            <li><i className="legend-cloud" />Point cloud</li>
            <li><i className="legend-deviation" />Deviations</li>
          </ul>
        </div>
        <figure className="viz-figure">
          <img src={sectionScan} alt="Point-cloud section through a multi-storey building, showing floor slabs, staircases and window openings" loading="lazy" decoding="async" />
          <figcaption>Reference capture <i>·</i> illustrative, not measured from your project</figcaption>
        </figure>
        <div className="viz-foot">
          <span>Your own design and as-built clouds open in the project viewer.</span>
          <Link className="subtle-link" to={workflowProjectId ? `/projects/${workflowProjectId}/point-cloud/viewer` : '/new-project'}>
            Open the 3D viewer <ArrowRight size={14} />
          </Link>
        </div>
      </section>

      <section className="stats-grid" aria-label="Project statistics">
        {dashboardStats.map((stat) => <AppStatCard key={stat.label} {...stat} icon={statIcons[stat.icon]} image={stat.label === 'Total projects' ? cloudImage : undefined} />)}
      </section>

      <section className="dashboard-grid">
        <div className="panel recent-panel">
          <div className="panel-heading">
            <div><SectionLabel number="01">PROJECT OVERVIEW</SectionLabel><h2>Recent projects</h2></div>
            <Link to="/reports" className="subtle-link">All projects <ArrowRight size={14} /></Link>
          </div>
          <div className="severity-legend"><span>SEVERITY</span><i className="severity-dot minor" /> Minor ≥15 <i className="severity-dot major" /> Major ≥25 <i className="severity-dot critical" /> Critical ≥40 mm</div>
          <div className="project-table-wrap">
            <table className="project-table">
              <thead><tr><th>PROJECT</th><th>LOCATION</th><th>STATUS</th><th>DEVIATIONS</th><th>UPDATED</th><th /></tr></thead>
              <tbody>
                {featuredProjects.map((project) => (
                  <tr key={project.id}>
                    <td><Link to={`/projects/${project.id}`} className="project-cell"><span className="project-glyph"><Box size={15} /></span><span><strong>{project.name}</strong><small>{project.code} <i>·</i> {project.level}</small></span></Link></td>
                    <td className="muted-cell">{project.location}</td>
                    <td><StatusBadge status={project.status} /></td>
                    <td>{project.status === 'Completed' ? <span className="deviation-cell"><i className="severity-dot major" />{project.deviations} <small> · max {formatDeviation(project.maxDeviationMm)}</small></span> : <span className="muted-cell">—</span>}</td>
                    <td className="muted-cell">{project.updatedAt}</td>
                    <td><Link className="row-arrow" to={`/projects/${project.id}`} aria-label={`Open ${project.name}`}><ChevronRight size={16} /></Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Link to="/reports" className="mobile-all-projects">View all projects <ArrowRight size={14} /></Link>
        </div>

        <aside className="panel activity-panel">
          <div className="panel-heading">
            <div><SectionLabel number="02">WHAT'S HAPPENING</SectionLabel><h2>Recent activity</h2></div>
            <Activity size={17} className="panel-heading-icon" />
          </div>
          <div className="activity-list">
            {activityFeed.map((activity) => (
              <div className="activity-item" key={activity.id}>
                <span className={`activity-icon activity-${activity.tone}`}>{activity.tone === 'green' ? <Check size={14} /> : activity.tone === 'red' ? <CircleAlert size={14} /> : <Ruler size={14} />}</span>
                <div><p><strong>{activity.actor}</strong> {activity.action} <b>{activity.subject}</b></p><time>{activity.time}</time></div>
              </div>
            ))}
          </div>
          <button className="activity-link">View activity log <ArrowRight size={14} /></button>
        </aside>
      </section>

      <section className="dashboard-bottom">
        <div className="quote-card"><span className="quote-mark">“</span><p>Confidence is built one verified measurement at a time.</p><span>FIELD NOTES <i>·</i> SITE TWIN AI</span></div>
        <Link to="/new-project" className="new-project-card"><span className="new-project-icon"><ScanLine size={20} /></span><span><strong>Have a new scan?</strong><small>Start a project and compare it to the design.</small></span><ArrowUpRight size={17} /></Link>
        <div className="dashboard-progress">
          <span className="progress-ring">
            {metrics.averageConformance === null ? '—' : `${metrics.averageConformance.toFixed(0)}%`}
          </span>
          <div>
            <strong>Points within tolerance</strong>
            <small>
              {metrics.averageConformance === null
                ? 'No completed analysis is saved in your account yet'
                : `Averaged across ${metrics.scansAnalyzed} completed ${metrics.scansAnalyzed === 1 ? 'analysis' : 'analyses'}`}
            </small>
            <span className="progress-line"><i style={{ width: `${metrics.averageConformance ?? 0}%` }} /></span>
            <small className="progress-foot">
              <TrendingUp size={12} /> Measured by the deviation stage, not an estimate
            </small>
          </div>
        </div>
      </section>
    </div>
  )
}
