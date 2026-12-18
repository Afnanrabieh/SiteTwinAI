import { ArrowDownToLine, BookmarkCheck, CircleAlert, Cloud, Compass, Eye, FileClock, Ruler, TriangleAlert } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import ModulePlaceholder from '../components/common/ModulePlaceholder'
import SectionLabel from '../components/common/SectionLabel'
import StatusBadge from '../components/common/StatusBadge'
import { useAuth } from '../features/auth/auth'
import { getReportHistory, getSavedResults, redownloadDemoReport } from '../features/analysis/report-actions'
import { getProject } from '../features/projects/projects-store'
import { getSyncedRuns, type SyncedRun } from '../features/projects/firebase-runs'
import useShell from '../components/layout/use-shell'

const percent = (value: number, digits = 1) => `${value.toFixed(digits)}%`

/** One line describing what a published run measured, from the run's own figures. */
function runHeadline(run: SyncedRun): string {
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
        const degraded = run.stage === 'registration' && !run.verdict.improved
        return (
          <div className="history-row" key={`${run.projectId}-${run.id}`}>
            <span className="history-icon">
              {run.stage === 'registration' ? <Compass size={17} /> : <Ruler size={17} />}
            </span>
            <div>
              <strong>{project?.name ?? run.projectId}</strong>
              <small>
                {run.stage === 'registration' ? 'Registration' : 'Deviation detection'} ·{' '}
                {new Date(run.completedAt).toLocaleString()} · {runHeadline(run)}
              </small>
            </div>
            {degraded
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
              to={`/projects/${run.projectId}/point-cloud/${run.stage}`}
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
  const { notify } = useShell()
  const history = useMemo(() => [
    ...getSavedResults().map((entry) => ({ ...entry, kind: 'Saved analysis' })),
    ...getReportHistory().map((entry) => ({ ...entry, kind: 'Demo report' })),
  ].sort((a, b) => b.createdAt.localeCompare(a.createdAt)), [])
  const reports = history.map((entry) => ({ ...entry, project: getProject(entry.projectId) })).filter((entry) => entry.project)
  async function handleDownload(projectId: string) {
    const project = getProject(projectId)
    if (!project) {
      notify('This project is no longer available in the local demo store.')
      return
    }
    try {
      await redownloadDemoReport(project)
      notify('Demo report downloaded. Values are illustrative only.')
    } catch (error: unknown) {
      notify(error instanceof Error ? `Could not create the demo report: ${error.message}` : 'Could not create the demo report.')
    }
  }
  return (
    <div className="reports-page">
      <div className="route-intro"><SectionLabel number="01">PROJECT HISTORY</SectionLabel><h2>Every scan tells a story.</h2><p>Your inspection history and generated reports, in one place.</p></div>
      <SyncedRuns />
      {reports.length ? (
        <section className="panel reports-history-panel"><div className="panel-heading"><div><SectionLabel number="03">SAVED REPORTS</SectionLabel><h3>Recent reports</h3></div><span className="simulated-tag"><i /> DEMO HISTORY</span></div>
          {reports.map((entry) => <div className="history-row" key={`${entry.projectId}-${entry.createdAt}`}><span className="history-icon">{entry.kind === 'Saved analysis' ? <BookmarkCheck size={17} /> : <FileClock size={17} />}</span><div><strong>{entry.project?.name}</strong><small>{entry.project?.code} · {entry.kind} · {new Date(entry.createdAt).toLocaleString()} · Illustrative demo data</small></div><StatusBadge status="Completed" /><Link className="icon-button" to={`/projects/${entry.projectId}?view=3d`} title="View 3D results" aria-label={`View 3D results for ${entry.project?.name}`}><Eye size={16} /></Link><button className="icon-button" onClick={() => void handleDownload(entry.projectId)} title="Download results presentation PDF" aria-label={`Download results presentation for ${entry.project?.name}`}><ArrowDownToLine size={16} /></button></div>)}
        </section>
      ) : <ModulePlaceholder title="Reports are coming next." description="The report library will collect completed inspections and downloadable summaries. This preview keeps generated demo reports separate from real project results." />}
    </div>
  )
}
