// The dashboard: the signed-in user's own projects, what has been measured for them, and
// where to continue. Every project, figure and analysis on this page is read from
// Firestore (`users/{uid}/projects` and the `runs` beneath each project) or from the
// backend's dataset state; when there is nothing to read, the page says so.
import {
  ArrowRight, ArrowUpRight, Box, Boxes, Check, CircleAlert, FolderPlus, Play, RotateCcw,
  ScanLine, TrendingUp, TriangleAlert, X,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { useAuth } from '../features/auth/auth'
import { useDashboard } from '../features/projects/use-dashboard'
import type { LatestAttempt, ProjectSummary } from '../features/projects/dashboard-summary'
import AppStatCard from '../components/common/StatCard'
import SectionLabel from '../components/common/SectionLabel'
import StatusBadge from '../components/common/StatusBadge'
import WorkflowStrip from '../components/common/WorkflowStrip'
import heroScan from '../assets/images/lidar-scan-interior.jpg'

const RECENT_LIMIT = 6

function formatDate(iso: string | null | undefined): string | null {
  if (!iso) return null
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return null
  return date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

function formatDateTime(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`

/** The badge for a project's analysis, from its newest run rather than the stored record. */
function analysisBadge(item: ProjectSummary) {
  const attempt = item.latestAttempt
  if (!attempt) return <StatusBadge status="Pending" label="Not analysed" />
  if (attempt.status === 'running') return <StatusBadge status="Processing" label="Running" />
  if (attempt.status === 'failed') return <StatusBadge status="Failed" label="Last run failed" />
  return <StatusBadge status="Completed" />
}

function FileFlag({ present, label }: { present: boolean; label: string }) {
  return (
    <span className={`file-flag ${present ? 'is-present' : 'is-missing'}`}>
      {present ? <Check size={11} /> : <X size={11} />} {label}
    </span>
  )
}

function ProjectRow({ item }: { item: ProjectSummary }) {
  const { project, latestResult } = item
  const created = formatDate(project.createdAt)
  const updated = formatDate(item.activityAt)
  return (
    <li className="project-row">
      <Link to={`/projects/${project.id}`} className="project-row-link" aria-label={`Open ${project.name}`}>
        <span className="project-glyph"><Box size={15} /></span>
        <span className="project-row-main">
          <strong>{project.name}</strong>
          <small>
            <code>{project.id}</code>
            {created && <> · Created {created}</>}
            {updated && updated !== created && <> · Updated {updated}</>}
          </small>
          <span className="project-row-flags">
            <FileFlag present={item.hasDesign} label="Design model" />
            <FileFlag present={item.hasScan} label="As-built scan" />
          </span>
        </span>
        <span className="project-row-result">
          {analysisBadge(item)}
          {latestResult && (
            <small>
              {plural(latestResult.deviatingRegions, 'deviating region')} · {latestResult.withinTolerancePercent.toFixed(1)}% within tolerance
            </small>
          )}
        </span>
        <ArrowRight size={15} className="project-row-arrow" />
      </Link>
    </li>
  )
}

function LatestAnalysis({ latest, projectName }: { latest: LatestAttempt; projectName: string }) {
  const result = latest.result
  const resultsLink = latest.kind === 'analysis'
    ? `/projects/${latest.projectId}`
    : `/projects/${latest.projectId}/point-cloud/deviation`
  return (
    <div className="latest-analysis">
      <div className="latest-head">
        <div>
          <Link to={`/projects/${latest.projectId}`} className="latest-project">{projectName}</Link>
          <small>
            {latest.kind === 'analysis' ? 'Full pipeline analysis' : 'Deviation stage run'} · {formatDateTime(latest.at)}
          </small>
        </div>
        {latest.status === 'completed'
          ? <StatusBadge status="Completed" />
          : latest.status === 'running'
            ? <StatusBadge status="Processing" label="Running" />
            : <StatusBadge status="Failed" />}
      </div>

      {result && (
        <>
          <dl className="latest-figures">
            <div><dt>Deviating regions</dt><dd>{result.deviatingRegions}</dd></div>
            <div><dt>Within tolerance</dt><dd>{result.withinTolerancePercent.toFixed(1)}%</dd></div>
            <div><dt>Tolerance</dt><dd>{(result.toleranceM * 1000).toFixed(0)} mm</dd></div>
          </dl>
          <p className="latest-note">
            Also found: {plural(result.objectRegions, 'object')} not in the design and{' '}
            {plural(result.notObservedRegions, 'design surface')} the scan did not observe. Neither is counted as a deviation.
          </p>
          {result.registrationImproved === false && (
            <div className="pipeline-alert">
              <TriangleAlert size={15} /> Registration fitted worse than no alignment on this run, so these
              distances may describe a misalignment rather than the build.
            </div>
          )}
        </>
      )}
      {latest.status === 'failed' && (
        <div className="pipeline-alert">
          <CircleAlert size={15} /> Stopped during {latest.failedStage ?? 'processing'}
          {latest.error ? `: ${latest.error}` : '.'} Nothing was measured by this run.
        </div>
      )}
      {latest.status === 'running' && <p className="latest-note">This run has not finished, so it has no figures yet.</p>}

      <Link to={resultsLink} className="button button-outline latest-open">
        Open detailed results <ArrowRight size={14} />
      </Link>
    </div>
  )
}

function EmptyState({ icon: Icon, title, children }: { icon: typeof Box; title: string; children: React.ReactNode }) {
  return (
    <div className="dashboard-empty">
      <span className="dashboard-empty-icon"><Icon size={20} /></span>
      <strong>{title}</strong>
      {children}
    </div>
  )
}

export default function DashboardRoute() {
  const { session } = useAuth()
  const { status, error, summary, current, dataset, reload } = useDashboard(session?.user.id)

  const metrics = status === 'ready' ? summary?.metrics ?? null : null
  const value = (figure: number | null | undefined, format: (n: number) => string = String) =>
    figure === null || figure === undefined ? '—' : format(figure)
  const analysed = metrics?.scansAnalyzed ?? 0
  const stats = [
    {
      label: 'Total projects', value: value(metrics?.totalProjects), icon: Box, tone: 'ink' as const,
      delta: 'Saved in your account',
    },
    {
      label: 'Scans analyzed', value: value(metrics?.scansAnalyzed), icon: ScanLine, tone: 'card' as const,
      delta: metrics ? `${plural(metrics.completedRuns, 'completed run')} in total` : 'Completed deviation analyses',
    },
    {
      label: 'Deviations detected', value: value(metrics?.deviationsDetected), icon: CircleAlert, tone: 'signal' as const,
      delta: metrics && analysed === 0 ? 'No completed analysis yet' : 'Deviating regions, latest run per project',
    },
    {
      label: 'Avg. conformance', value: value(metrics?.averageConformance, (n) => `${n.toFixed(1)}%`), icon: TrendingUp, tone: 'card' as const,
      delta: metrics && analysed === 0 ? 'No completed analysis yet' : 'Scan points within tolerance',
    },
  ]

  const projects = summary?.projects ?? []
  const latest = summary?.latest ?? null
  const latestName = latest ? projects.find((item) => item.project.id === latest.projectId)?.project.name ?? latest.projectId : ''

  return (
    <div className="dashboard-page">
      <section className="welcome-hero">
        <figure className="hero-photo">
          <img src={heroScan} alt="" />
        </figure>
        <div className="hero-copy">
          <span className="hero-kicker"><span className="live-dot" /> BIM · LIDAR · DEVIATION DETECTION</span>
          <h2>SiteTwin <em>AI</em></h2>
          <p className="hero-tagline">From Design to Reality — <em>See the Difference.</em></p>
          <p>
            Compare a design model with an as-built LiDAR scan: clean both point clouds, align the scan
            onto the design, measure where the build differs, and group the differences into regions.
          </p>
          <div className="hero-actions">
            {current && (
              <Link to={`/projects/${current.project.id}/point-cloud`} className="button button-dark button-hero">
                <i><Play size={14} fill="currentColor" /></i>
                <span className="hero-continue">Continue working<small>{current.project.name}</small></span>
                <ArrowRight size={15} />
              </Link>
            )}
            <Link to="/new-project" className={`button ${current ? 'button-outline' : 'button-dark button-hero'}`}>
              {current ? <FolderPlus size={15} /> : <i><FolderPlus size={14} /></i>} Create New Project
              {!current && <ArrowRight size={15} />}
            </Link>
          </div>
        </div>
      </section>

      <section className="stats-grid" aria-label="Engineering metrics" aria-busy={status === 'loading'}>
        {stats.map((stat) => <AppStatCard key={stat.label} {...stat} />)}
      </section>

      {status === 'error' && (
        <div className="pipeline-alert dashboard-alert" role="alert">
          <CircleAlert size={15} />
          <span>Your projects could not be loaded from Firebase{error ? `: ${error}` : '.'} No figures are shown until they can be read.</span>
          <button className="button button-outline" onClick={reload}><RotateCcw size={13} /> Retry</button>
        </div>
      )}
      {status === 'signed-out' && (
        <div className="pipeline-alert dashboard-alert" role="alert">
          <CircleAlert size={15} /> Sign in with your SiteTwin account to load your projects and analyses.
        </div>
      )}

      <section className="panel workflow-panel" aria-labelledby="workflow-heading">
        <div className="panel-heading">
          <div>
            <SectionLabel number="01">ENGINEERING WORKFLOW</SectionLabel>
            <h2 id="workflow-heading">
              {current ? <>Pipeline for <span className="workflow-project">{current.project.name}</span></> : 'Design-to-as-built pipeline'}
            </h2>
            <p className="panel-sub">
              {current
                ? dataset === null
                  ? 'Stage status could not be read from the processing API; every stage is still linked.'
                  : 'Your most recently active project. Each stage opens its page in the project workspace.'
                : 'Create a project and upload its design model and as-built scan to unlock every stage.'}
            </p>
          </div>
          {current && (
            <Link to={`/projects/${current.project.id}/point-cloud/viewer`} className="button button-outline">
              <Boxes size={15} /> Open 3D viewer
            </Link>
          )}
        </div>
        <WorkflowStrip projectId={current?.project.id} dataset={dataset} hasResult={Boolean(current?.latestResult)} />
      </section>

      <section className="dashboard-grid">
        <div className="panel recent-panel">
          <div className="panel-heading">
            <div>
              <SectionLabel number="02">YOUR PROJECTS</SectionLabel>
              <h2>Recent projects {status === 'ready' && projects.length > 0 && <span className="count-chip">{projects.length}</span>}</h2>
            </div>
            {projects.length > 0 && <Link to="/reports" className="subtle-link">All saved runs <ArrowRight size={14} /></Link>}
          </div>
          {status === 'loading' && <p className="dashboard-loading">Loading your projects…</p>}
          {status === 'ready' && projects.length === 0 && (
            <EmptyState icon={FolderPlus} title="No projects yet">
              <p>Your projects will appear here once you create your first project and upload your design and as-built scan.</p>
              <Link to="/new-project" className="button button-dark"><FolderPlus size={15} /> Create New Project</Link>
            </EmptyState>
          )}
          {status === 'ready' && projects.length > 0 && (
            <ul className="project-list">
              {projects.slice(0, RECENT_LIMIT).map((item) => <ProjectRow key={item.project.id} item={item} />)}
            </ul>
          )}
          {(status === 'error' || status === 'signed-out') && <p className="dashboard-loading">Projects are unavailable.</p>}
        </div>

        <aside className="panel latest-panel" aria-labelledby="latest-heading">
          <div className="panel-heading">
            <div><SectionLabel number="03">MEASURED RESULTS</SectionLabel><h2 id="latest-heading">Latest analysis</h2></div>
          </div>
          {status === 'loading' && <p className="dashboard-loading">Loading…</p>}
          {status === 'ready' && latest && <LatestAnalysis latest={latest} projectName={latestName} />}
          {status === 'ready' && !latest && (
            <EmptyState icon={ScanLine} title="No analysis yet">
              <p>
                {current
                  ? 'Run the analysis from a project’s page once its design model and as-built scan are stored. Its results will appear here.'
                  : 'Once a project has been analysed, its deviation count and conformance appear here.'}
              </p>
              {current && (
                <Link to={`/projects/${current.project.id}`} className="button button-outline">
                  Open {current.project.name} <ArrowUpRight size={14} />
                </Link>
              )}
            </EmptyState>
          )}
          {(status === 'error' || status === 'signed-out') && <p className="dashboard-loading">No analysis can be shown.</p>}
        </aside>
      </section>
    </div>
  )
}
