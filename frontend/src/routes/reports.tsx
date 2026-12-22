import { ArrowDownToLine, CircleAlert, Cloud, Compass, Eye, FileClock, Ruler, ScanLine, TriangleAlert } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import ModulePlaceholder from '../components/common/ModulePlaceholder'
import SectionLabel from '../components/common/SectionLabel'
import StatusBadge from '../components/common/StatusBadge'
import { useAuth } from '../features/auth/auth'
import { getReportHistory } from '../features/analysis/report-actions'
import { getProject } from '../features/projects/projects-store'
import { getSyncedRuns, runTime, type SyncedRun } from '../features/projects/firebase-runs'

const percent = (value: number, digits = 1) => `${value.toFixed(digits)}%`

/** What each published run was, in the words the workspace uses for it. */
const RUN_KIND = {
  analysis: 'Full analysis',
  registration: 'Registration',
  deviation: 'Deviation detection',
} as const

/** One line describing what a published run measured, from the run's own figures. */
function runHeadline(run: SyncedRun): string {
  if (run.stage === 'analysis') {
    if (run.status === 'running') return 'Running'
    if (run.status === 'failed') {
      return `Failed during ${run.failedStage ?? 'processing'}${run.error ? ` · ${run.error}` : ''}`
    }
    const metrics = run.metrics
    if (!metrics) return 'Completed, with no figures stored for it'
    return `Tolerance ${metrics.toleranceM.toFixed(3)} m · ${percent(metrics.withinTolerancePercent)} of points `
      + `within tolerance · ${metrics.deviatingRegions} deviating regions`
  }
  if (run.stage === 'registration') {
    const change = `fitness ${percent(run.before.fitness * 100)} → ${percent(run.after.fitness * 100)}`
    const method = run.method === 'gravity' ? 'Gravity-aware alignment' : 'Feature matching with RANSAC'
    return `${method} · ${change}`
  }
  return `Tolerance ${run.summary.thresholdM.toFixed(3)} m · ${percent(run.summary.withinTolerancePercent)} of points within tolerance · ${run.summary.deviatingRegions} deviating regions`
}

/** Published pipeline runs, read back from the signed-in user's Firebase project. */
function SyncedRuns() {
  const { session } = useAuth()
  const userId = session?.user.id
  const [runs, setRuns] = useState<SyncedRun[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!userId) return undefined
    let cancelled = false
    getSyncedRuns(userId)
      .then((result) => { if (!cancelled) setRuns(result) })
      .catch((cause: unknown) => {
        if (cancelled) return
        setError(cause instanceof Error
          ? `Could not read saved runs from Firebase: ${cause.message}`
          : 'Could not read saved runs from Firebase.')
      })
    return () => { cancelled = true }
  }, [userId])

  if (!userId) return null
  if (error) {
    return (
      <section className="panel reports-history-panel">
        <div className="panel-heading">
          <div><SectionLabel number="02">MEASURED RUNS</SectionLabel><h3>Saved pipeline runs</h3></div>
        </div>
        <div className="pipeline-alert"><CircleAlert size={15} /> {error}</div>
      </section>
    )
  }
  if (runs === null || runs.length === 0) return null

  return (
    <section className="panel reports-history-panel">
      <div className="panel-heading">
        <div><SectionLabel number="02">MEASURED RUNS</SectionLabel><h3>Saved pipeline runs <span>{runs.length}</span></h3></div>
        <span className="stage-badge stage-note"><Cloud size={13} /> From Firebase</span>
      </div>
      {runs.map((run) => {
        const project = getProject(run.projectId)
        const degraded = run.stage === 'registration'
          ? !run.verdict.improved
          : run.stage === 'analysis' && run.status === 'completed' && run.metrics?.registrationImproved === false
        return (
          <div className="history-row" key={`${run.projectId}-${run.id}`}>
            <span className="history-icon">
              {run.stage === 'analysis'
                ? <ScanLine size={17} />
                : run.stage === 'registration' ? <Compass size={17} /> : <Ruler size={17} />}
            </span>
            <div>
              <strong>{project?.name ?? run.projectId}</strong>
              <small>
                {RUN_KIND[run.stage]} · {new Date(runTime(run)).toLocaleString()} · {runHeadline(run)}
              </small>
            </div>
            {run.stage === 'analysis' && run.status !== 'completed'
              ? <StatusBadge status={run.status === 'running' ? 'Processing' : 'Failed'} />
              : degraded
                ? <span className="severity-pill severity-critical"><TriangleAlert size={11} /> Fits worse</span>
                : <StatusBadge status="Completed" />}
            {run.artifacts.map((artifact) => artifact.url && (
              <a
                className="icon-button"
                key={artifact.objectPath}
                href={artifact.url}
                target="_blank"
                rel="noreferrer"
                title={`Download ${artifact.filename}`}
                aria-label={`Download ${artifact.filename}`}
              >
                <ArrowDownToLine size={16} />
              </a>
            ))}
            <Link
              className="icon-button"
              to={run.stage === 'analysis'
                ? `/projects/${run.projectId}`
                : `/projects/${run.projectId}/point-cloud/${run.stage}`}
              title="Open this stage in the workspace"
              aria-label={`Open the ${run.stage} stage for ${project?.name ?? run.projectId}`}
            >
              <Eye size={16} />
            </Link>
          </div>
        )
      })}
    </section>
  )
}

export default function ReportsRoute() {
  const history = useMemo(() => {
    try {
      return getReportHistory().sort((a, b) => b.createdAt.localeCompare(a.createdAt))
    } catch {
      return []
    }
  }, [])
  const reports = history
    .map((entry) => ({ ...entry, project: getProject(entry.projectId) }))
    .filter((entry) => entry.project)
  return (
    <div className="reports-page">
      <div className="route-intro"><SectionLabel number="01">PROJECT HISTORY</SectionLabel><h2>Every scan tells a story.</h2><p>Your inspection history and generated reports, in one place.</p></div>
      <SyncedRuns />
      {reports.length ? (
        <section className="panel reports-history-panel">
          <div className="panel-heading">
            <div><SectionLabel number="03">DOWNLOADED REPORTS</SectionLabel><h3>Reports you have taken</h3></div>
          </div>
          {reports.map((entry) => (
            <div className="history-row" key={`${entry.projectId}-${entry.createdAt}`}>
              <span className="history-icon"><FileClock size={17} /></span>
              <div>
                <strong>{entry.project?.name}</strong>
                <small>
                  {entry.project?.code} · run {entry.runId.slice(0, 8)} ·{' '}
                  {new Date(entry.createdAt).toLocaleString()} · {entry.label}
                </small>
              </div>
              <StatusBadge status="Completed" />
              <Link
                className="icon-button"
                to={`/projects/${entry.projectId}`}
                title="Open this project's analysis"
                aria-label={`Open the analysis for ${entry.project?.name}`}
              >
                <Eye size={16} />
              </Link>
            </div>
          ))}
        </section>
      ) : (
        <ModulePlaceholder
          title="No reports have been taken yet."
          description="A report is written from one completed analysis run and lists that run's own measurements. Run an analysis on a project, then download its report from the project page."
        />
      )}
    </div>
  )
}
