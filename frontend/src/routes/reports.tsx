// History / Reports: one entry per saved project, summarised from its latest completed
// analysis, with the reports saved for its runs.
//
// The pipeline's individual steps -- every registration attempt, every re-run of a stage --
// stay in Firestore untouched; they are simply not history entries. A project's entry is
// built from its own run documents (grouped by project id), using the newest run that
// completed a deviation measurement. Earlier completed runs are listed under it, one per
// run document, so no run appears twice and none is merged with another.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight, ChevronDown, CircleAlert, FileText, FolderOpen, FolderPlus, RotateCcw, Trash2, TriangleAlert,
} from 'lucide-react'
import SectionLabel from '../components/common/SectionLabel'
import StatusBadge from '../components/common/StatusBadge'
import useShell from '../components/layout/use-shell'
import { useAuth } from '../features/auth/auth'
import { summarizeDashboard, type MeasuredResult, type ProjectSummary } from '../features/projects/dashboard-summary'
import { cacheProjects, removeProject } from '../features/projects/projects-store'
import { describeError, generateAndOpenReport, reportProject } from '../features/analysis/run-reports'
import { toDatasetId } from '../features/pointcloud/point-cloud'
import { api, ApiError, artifactUrl } from '../services/api'
import type { ArchivedRunListing, ReportEntry } from '../types/project'

const formatDate = (iso: string) => {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' })
}
const formatDateTime = (iso: string) => {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString('en-US', { month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}
const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`
const projectTitle = (name: string) => (/^\d+$/.test(name) ? `Project ${name}` : name)

const datasetOf = (item: ProjectSummary) => toDatasetId(item.project.datasetId || item.project.id)

/** Where a result's own figures are shown: the project page for an analysis, the deviation stage otherwise. */
const resultPage = (projectId: string, result: MeasuredResult | null) =>
  result?.kind === 'deviation' ? `/projects/${projectId}/point-cloud/deviation` : `/projects/${projectId}`

interface HistoryData {
  status: 'loading' | 'ready' | 'error' | 'signed-out'
  error: string | null
  projects: ProjectSummary[]
  /** Archived runs per dataset; null when the API could not be read for it. */
  archives: Record<string, ArchivedRunListing[] | null>
  reloadArchives: () => void
  reload: () => void
}

function useProjectHistory(userId: string | undefined): HistoryData {
  const firebaseUser = userId?.startsWith('firebase:') ? userId : undefined
  const [state, setState] = useState<{ status: 'loading' | 'ready' | 'error'; error: string | null; projects: ProjectSummary[] }>({ status: 'loading', error: null, projects: [] })
  const [archives, setArchives] = useState<Record<string, ArchivedRunListing[] | null>>({})
  const [attempt, setAttempt] = useState(0)
  const [archiveAttempt, setArchiveAttempt] = useState(0)

  useEffect(() => {
    if (!firebaseUser) return undefined
    let active = true
    import('../features/projects/firebase-runs')
      .then(({ getFirebaseOverview }) => getFirebaseOverview(firebaseUser))
      .then(({ projects, runs }) => {
        if (!active) return
        try { cacheProjects(projects) } catch { /* the page still shows what it read */ }
        setState({ status: 'ready', error: null, projects: summarizeDashboard(projects, runs).projects })
      })
      .catch((cause: unknown) => {
        if (active) setState({ status: 'error', error: describeError(cause, 'Unknown error.'), projects: [] })
      })
    return () => { active = false }
  }, [firebaseUser, attempt])

  useEffect(() => {
    if (state.status !== 'ready') return undefined
    let active = true
    const datasets = [...new Set(state.projects.map(datasetOf))]
    Promise.all(datasets.map((datasetId) => api.pointCloud.runs(datasetId).then((runs) => [datasetId, runs] as const).catch(() => [datasetId, null] as const)))
      .then((entries) => { if (active) setArchives(Object.fromEntries(entries)) })
    return () => { active = false }
  }, [state, archiveAttempt])

  return {
    status: firebaseUser ? state.status : 'signed-out',
    error: state.error,
    projects: state.projects,
    archives,
    reloadArchives: useCallback(() => setArchiveAttempt((value) => value + 1), []),
    reload: useCallback(() => { setState((current) => ({ ...current, status: 'loading' })); setAttempt((value) => value + 1) }, []),
  }
}

function reportsFor(listings: ArchivedRunListing[] | null | undefined, runId: string): ReportEntry[] {
  return listings?.find((listing) => listing.runId === runId)?.reports ?? []
}

function ResultLine({ item, result, listings, onGenerate, busy, error }: {
  item: ProjectSummary
  result: MeasuredResult
  listings: ArchivedRunListing[] | null | undefined
  onGenerate: (result: MeasuredResult) => void
  busy: boolean
  error?: string
}) {
  const reports = reportsFor(listings, result.runId)
  const datasetId = datasetOf(item)
  return (
    <li className="history-run">
      <div>
        <strong>{formatDateTime(result.completedAt)}</strong>
        <small>
          {result.kind === 'analysis' ? 'Full analysis' : 'Deviation detection'} · {result.withinTolerancePercent.toFixed(1)}% within tolerance
          · {plural(result.deviatingRegions, 'deviating region')}
          {result.registrationImproved === false && ' · registration fitted worse'}
        </small>
        {error && <small className="history-error">{error}</small>}
      </div>
      <div className="history-run-actions">
        {reports[0]
          ? (
            <a className="button button-outline" href={artifactUrl.report(datasetId, result.runId, reports[0].reportId)} target="_blank" rel="noreferrer">
              <FileText size={13} /> View report{reports.length > 1 ? ` (${reports.length})` : ''}
            </a>
          )
          : (
            <button className="button button-outline" disabled={busy} onClick={() => onGenerate(result)}>
              <FileText size={13} /> {busy ? 'Generating…' : 'Generate report'}
            </button>
          )}
      </div>
    </li>
  )
}

function ProjectCard({ item, listings, onGenerate, onDelete, generating, errors }: {
  item: ProjectSummary
  listings: ArchivedRunListing[] | null | undefined
  onGenerate: (item: ProjectSummary, result: MeasuredResult) => void
  /** Rejects when the project could not be deleted. */
  onDelete: (item: ProjectSummary) => Promise<void>
  generating: string | null
  errors: Record<string, string>
}) {
  const { project, latestResult, latestAttempt } = item
  const [confirming, setConfirming] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const earlier = item.results.slice(1)
  const datasetId = datasetOf(item)
  const savedReports = (listings ?? []).reduce((sum, listing) => sum + listing.reports.length, 0)
  const latestReports = latestResult ? reportsFor(listings, latestResult.runId) : []
  const laterFailure = latestAttempt?.status === 'failed' && latestResult && latestAttempt.at > latestResult.completedAt

  async function confirmDelete() {
    setDeleting(true)
    setDeleteError(null)
    try {
      await onDelete(item)
    } catch (error: unknown) {
      setDeleteError(describeError(error, 'The project could not be deleted.'))
      setDeleting(false)
    }
  }

  return (
    <article className="history-card">
      <header className="history-card-head">
        <span className="project-glyph"><FolderOpen size={16} /></span>
        <div>
          <h3>{projectTitle(project.name)}</h3>
          <small><code>{project.id}</code>{project.location ? ` · ${project.location}` : ''}</small>
        </div>
        {latestResult
          ? <StatusBadge status="Completed" />
          : latestAttempt?.status === 'running'
            ? <StatusBadge status="Processing" label="Running" />
            : <StatusBadge status="Pending" label="No completed analysis" />}
      </header>

      {latestResult ? (
        <>
          <dl className="history-figures">
            <div><dt>Latest analysis</dt><dd>{formatDate(latestResult.completedAt)}</dd></div>
            <div><dt>Within tolerance</dt><dd>{latestResult.withinTolerancePercent.toFixed(1)}%</dd></div>
            <div><dt>Deviating regions</dt><dd>{latestResult.deviatingRegions}</dd></div>
            <div><dt>Saved reports</dt><dd>{listings == null ? '—' : savedReports}</dd></div>
          </dl>
          <p className="history-note">
            {latestResult.kind === 'analysis' ? 'Full pipeline analysis' : 'Deviation detection run'} at a {(latestResult.toleranceM * 1000).toFixed(0)} mm tolerance
            {latestReports.length ? ' · latest report available' : ' · no report generated for it yet'}.
          </p>
          {latestResult.registrationImproved === false && (
            <div className="pipeline-alert"><TriangleAlert size={14} /> Registration fitted worse than no alignment on this run; its figures may describe a misalignment.</div>
          )}
          {laterFailure && (
            <p className="history-note">A later attempt failed during {latestAttempt?.failedStage ?? 'processing'}; this summary is the last analysis that completed.</p>
          )}
          {errors[latestResult.runId] && <p className="history-error">{errors[latestResult.runId]}</p>}
        </>
      ) : (
        <p className="history-note">
          {item.hasDesign && item.hasScan
            ? 'Both clouds are uploaded. Run the analysis from the project to see its results and generate a report.'
            : 'The design model and the as-built scan have to be uploaded before this project can be analysed.'}
        </p>
      )}
      {listings === null && <p className="history-note">The processing API could not be reached, so saved reports cannot be listed right now.</p>}

      <div className="history-actions">
        <Link className="button button-outline" to={resultPage(project.id, latestResult)}>
          Open project <ArrowRight size={14} />
        </Link>
        {latestResult && (latestReports[0]
          ? (
            <a className="button button-dark" href={artifactUrl.report(datasetId, latestResult.runId, latestReports[0].reportId)} target="_blank" rel="noreferrer">
              <FileText size={14} /> View report
            </a>
          )
          : (
            <button className="button button-dark" disabled={generating === latestResult.runId} onClick={() => onGenerate(item, latestResult)}>
              <FileText size={14} /> {generating === latestResult.runId ? 'Generating…' : 'Generate report'}
            </button>
          ))}
        {!confirming && (
          <button className="button button-outline history-delete" aria-label={`Delete ${projectTitle(project.name)}`} onClick={() => setConfirming(true)}>
            <Trash2 size={14} /> Delete
          </button>
        )}
      </div>

      {confirming && (
        <div className="history-confirm" role="group" aria-label="Confirm deletion">
          <strong>Delete {projectTitle(project.name)}?</strong>
          <p>Its uploaded clouds, every analysis and all saved reports are permanently deleted. This cannot be undone.</p>
          {deleteError && <p className="history-error" role="alert">{deleteError}</p>}
          <div>
            <button className="button button-danger" disabled={deleting} onClick={() => void confirmDelete()}>
              <Trash2 size={14} /> {deleting ? 'Deleting…' : 'Delete permanently'}
            </button>
            <button className="button button-outline" autoFocus disabled={deleting} onClick={() => { setConfirming(false); setDeleteError(null) }}>Cancel</button>
          </div>
        </div>
      )}

      {earlier.length > 0 && (
        <details className="history-earlier">
          <summary><ChevronDown size={14} /> Earlier analyses <span>{earlier.length}</span></summary>
          <ul>
            {earlier.map((result) => (
              <ResultLine
                key={result.runId}
                item={item}
                result={result}
                listings={listings}
                onGenerate={(chosen) => onGenerate(item, chosen)}
                busy={generating === result.runId}
                error={errors[result.runId]}
              />
            ))}
          </ul>
        </details>
      )}
    </article>
  )
}

export default function ReportsRoute() {
  const { session } = useAuth()
  const { notify } = useShell()
  const history = useProjectHistory(session?.user.id)
  const [generating, setGenerating] = useState<string | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const counts = useMemo(() => ({
    analysed: history.projects.filter((item) => item.latestResult).length,
  }), [history.projects])

  async function generate(item: ProjectSummary, result: MeasuredResult) {
    setGenerating(result.runId)
    setErrors((current) => { const next = { ...current }; delete next[result.runId]; return next })
    try {
      await generateAndOpenReport(
        { datasetId: datasetOf(item), runId: result.runId, completedAt: result.completedAt, projectId: item.project.id },
        reportProject(item.project, item.project.id),
      )
      notify('Report generated and saved with this analysis.')
      history.reloadArchives()
    } catch (error: unknown) {
      setErrors((current) => ({ ...current, [result.runId]: describeError(error, 'The report could not be generated.') }))
    } finally {
      setGenerating(null)
    }
  }

  async function deleteProject(item: ProjectSummary) {
    if (!session) throw new Error('Sign in again to delete this project.')
    try {
      await api.deleteProject(item.project.id, session.token)
    } catch (error: unknown) {
      // Already deleted, for example from another tab: the outcome is the one asked for.
      if (!(error instanceof ApiError && error.status === 404)) throw error
    }
    try { removeProject(item.project.id) } catch { /* Firestore no longer has it; only this browser's copy is stale */ }
    notify(`${projectTitle(item.project.name)} was deleted.`)
    // Read Firestore again rather than hiding the card, so the page shows what is stored.
    history.reload()
  }

  return (
    <div className="reports-page">
      <div className="route-intro">
        <SectionLabel number="01">PROJECT HISTORY</SectionLabel>
        <h2>Every scan tells a story.</h2>
        <p>Your saved projects, each summarised from its latest completed analysis, with the reports generated from it.</p>
      </div>

      {history.status === 'loading' && <p className="dashboard-loading">Loading your projects…</p>}
      {history.status === 'signed-out' && (
        <div className="pipeline-alert"><CircleAlert size={15} /> Sign in with your SiteTwin account to see your project history.</div>
      )}
      {history.status === 'error' && (
        <div className="pipeline-alert dashboard-alert" role="alert">
          <CircleAlert size={15} />
          <span>Your project history could not be loaded from Firebase{history.error ? `: ${history.error}` : '.'}</span>
          <button className="button button-outline" onClick={history.reload}><RotateCcw size={13} /> Retry</button>
        </div>
      )}
      {history.status === 'ready' && history.projects.length === 0 && (
        <div className="dashboard-empty">
          <span className="dashboard-empty-icon"><FolderPlus size={20} /></span>
          <strong>No projects yet</strong>
          <p>Once you create a project and analyse its scan, its results and reports are kept here.</p>
          <Link to="/new-project" className="button button-dark"><FolderPlus size={15} /> Create New Project</Link>
        </div>
      )}
      {history.status === 'ready' && history.projects.length > 0 && (
        <>
          <p className="history-count">
            {plural(history.projects.length, 'project')} · {counts.analysed} with a completed analysis
          </p>
          <div className="history-grid">
            {history.projects.map((item) => (
              <ProjectCard
                key={item.project.id}
                item={item}
                listings={history.archives[datasetOf(item)]}
                onGenerate={(chosen, result) => void generate(chosen, result)}
                onDelete={deleteProject}
                generating={generating}
                errors={errors}
              />
            ))}
          </div>
        </>
      )}
    </div>
  )
}
