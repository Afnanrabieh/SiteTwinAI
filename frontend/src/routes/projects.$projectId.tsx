// The project's analysis: what the pipeline measured, or why there is nothing to show.
//
// Every figure on this page comes from one run of the real pipeline — preprocessing,
// registration, then deviation detection — as the backend recorded it and published it
// to the signed-in user's Firebase project. There is no demo path left: a project that
// has not been analysed says so, a run in flight says so, and a run that failed shows
// the stage that stopped it and the module's own message. A failed or unreachable run
// never falls back to figures of its own.
import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowDownToLine, ArrowLeft, ArrowRight, Boxes, ChevronDown, CircleAlert, ClipboardCheck,
  Cloud, Compass, FileText, Info, Layers3, Loader2, Play, RotateCcw, Ruler, ScanLine, Search,
  SlidersHorizontal, TriangleAlert,
} from 'lucide-react'
import SectionLabel from '../components/common/SectionLabel'
import StatusBadge from '../components/common/StatusBadge'
import { rankRegions, useProjectAnalysis, type ProjectAnalysis } from '../features/analysis/project-analysis'
import { describeError, generateAndOpenReport, reportProject } from '../features/analysis/run-reports'
import { getProject } from '../features/projects/projects-store'
import { formatPoints } from '../features/projects/projects'
import { formatCount, formatPercent, formatSeconds } from '../features/pointcloud/point-cloud'
import { REGION_TYPE_LABELS, SEVERITY_LABELS } from '../features/pointcloud/stages'
import { useAuth } from '../features/auth/auth'
import useShell from '../components/layout/use-shell'
import type { DeviationRegion } from '../types/project'
import type { ProjectStatus } from '../features/projects/projects'

const STAGE_LABELS = {
  preprocessing: 'Preprocessing',
  registration: 'Registration',
  deviation: 'Deviation detection',
} as const

/** Millimetres read better than metres for a wall that moved. */
const formatMillimetres = (value: number) => `${value.toFixed(1)} mm`

/** The badge beside the project name describes the analysis, not the stored record. */
const BADGE: Record<string, ProjectStatus> = {
  loading: 'Pending',
  missing: 'Pending',
  running: 'Processing',
  completed: 'Completed',
  failed: 'Failed',
  unavailable: 'Pending',
}

function RegionRow({ region }: { region: DeviationRegion }) {
  const inward = region.meanDeviationM > 0
  return (
    <tr>
      <td>
        <span className={`severity-pill severity-${region.severity.replace('_', '-')}`}>
          {SEVERITY_LABELS[region.severity]}
        </span>
      </td>
      <td>
        <strong>{REGION_TYPE_LABELS[region.type]}</strong>
        <small>#{region.id} · {formatCount(region.points)} points</small>
      </td>
      <td dir="auto" className="region-description">{region.description}</td>
      <td>
        <strong className={region.severity === 'major' ? 'critical-value' : undefined}>
          {formatMillimetres(Math.abs(region.meanDeviationM) * 1000)}
        </strong>
        <small>
          {region.type === 'not_observed_in_scan'
            ? 'from the nearest scan point'
            : inward ? 'into the room' : 'behind the surface'}
        </small>
      </td>
      <td>{formatMillimetres(region.maxAbsDeviationM * 1000)}</td>
    </tr>
  )
}

/** The measured figures of a completed run. Rendered only when there are some. */
function CompletedAnalysis({ analysis, projectId }: { analysis: ProjectAnalysis; projectId: string }) {
  const metrics = analysis.metrics
  const [filter, setFilter] = useState('All regions')
  const [search, setSearch] = useState('')

  const ranked = useMemo(() => rankRegions(analysis.regions), [analysis.regions])
  const regions = useMemo(() => ranked.filter((region) => {
    const matchesFilter = filter === 'All regions' || REGION_TYPE_LABELS[region.type] === filter
    const haystack = `${region.id} ${REGION_TYPE_LABELS[region.type]} ${region.description}`.toLowerCase()
    return matchesFilter && haystack.includes(search.toLowerCase())
  }), [filter, ranked, search])

  if (!metrics) return null

  const tiles = [
    { label: 'WITHIN TOLERANCE', value: formatPercent(metrics.withinTolerancePercent, 1), icon: ClipboardCheck, note: `tolerance ± ${(metrics.toleranceM * 1000).toFixed(0)} mm` },
    { label: 'DEVIATING REGIONS', value: String(metrics.deviatingRegions), icon: CircleAlert, note: `${metrics.objectRegions} objects · ${metrics.notObservedRegions} not observed` },
    {
      label: 'MAX DEVIATION',
      value: metrics.maxDeviationMm === null ? 'None reported' : formatMillimetres(metrics.maxDeviationMm),
      icon: Ruler,
      note: metrics.maxDeviationMm === null
        ? 'no structural deviation region was found'
        : 'largest structural region in this run',
    },
    { label: 'MEAN DEVIATION', value: formatMillimetres(metrics.meanDeviationMm), icon: Layers3, note: `95th percentile ${formatMillimetres(metrics.p95DeviationMm)}` },
    { label: 'POINTS COMPARED', value: formatPoints(metrics.pointsCompared), icon: ScanLine, note: 'design + as-built, after preprocessing' },
    {
      label: 'REGISTRATION RMS',
      value: metrics.registrationRmseMm === null ? 'Not reported' : formatMillimetres(metrics.registrationRmseMm),
      icon: Compass,
      note: metrics.registrationRmseMm === null ? 'nothing matched within the evaluation distance' : 'inlier residual after alignment',
    },
  ]

  return (
    <>
      {!metrics.registrationImproved && (
        <div className="pipeline-alert">
          <TriangleAlert size={15} /> This run&rsquo;s alignment fits worse than no alignment
          (fitness {formatPercent(metrics.registrationFitnessBefore * 100, 1)} →{' '}
          {formatPercent(metrics.registrationFitnessAfter * 100, 1)}). The deviations below were
          measured against it, so confirm the alignment in the 3D viewer before acting on them.
        </div>
      )}

      <section className="metrics-strip">
        {tiles.map(({ label, value, icon: Icon, note }) => (
          <article className="metric-tile" key={label}>
            <div><span>{label}</span><Icon size={15} /></div>
            <strong>{value}</strong>
            <small>{note}</small>
          </article>
        ))}
      </section>

      <div className="workspace-content-grid">
        <div className="workspace-main-column">
          <div className="workspace-section-heading">
            <div><SectionLabel number="02">SPATIAL COMPARISON</SectionLabel><h3>Design vs. as-built</h3></div>
            <div className="workspace-title-actions">
              <Link className="button button-outline" to={`/projects/${projectId}/point-cloud/viewer`}>
                <Boxes size={14} /> Open the 3D viewer
              </Link>
            </div>
          </div>
          <section className="waiting-panel">
            <div className="waiting-icon"><Boxes size={23} /></div>
            <p className="eyebrow">MEASURED CLOUDS</p>
            <h2>Both clouds are drawn in the workspace viewer.</h2>
            <p>
              The viewer loads the stored design model and the aligned scan from the backend and
              draws the points themselves, so what you see is the data this run measured rather
              than a picture of it. The regions below are the deviation module&rsquo;s own output
              for this run.
            </p>
            <div className="waiting-actions">
              <Link to={`/projects/${projectId}/point-cloud/viewer`} className="button button-dark">
                Open the 3D viewer <ArrowRight size={15} />
              </Link>
              <Link to={`/projects/${projectId}/point-cloud/deviation`} className="button button-outline">
                <Ruler size={14} /> Stage 4 detail
              </Link>
            </div>
          </section>
        </div>

        <aside className="analysis-details-panel">
          <div className="details-panel-head">
            <div><p className="eyebrow">ANALYSIS SUMMARY</p><h3>Quality snapshot</h3></div>
            <Info size={15} />
          </div>
          <div className="conformance-score">
            <span>Scan points within tolerance</span>
            <strong>{metrics.withinTolerancePercent.toFixed(1)}<small>%</small></strong>
            <div className="conformance-line"><i style={{ width: `${Math.min(100, metrics.withinTolerancePercent)}%` }} /></div>
            <small>Tolerance used <b>± {(metrics.toleranceM * 1000).toFixed(0)} mm</b></small>
          </div>
          <div className="summary-rule" />
          <div className="distribution-heading"><strong>Regions found</strong><span>By what they are</span></div>
          <div className="distribution-bars">
            {[
              { label: 'Structural deviations', count: metrics.deviatingRegions, color: '#bb5546' },
              { label: 'Objects not in the design', count: metrics.objectRegions, color: '#5a6c86' },
              { label: 'Not observed in the scan', count: metrics.notObservedRegions, color: '#8e908a' },
            ].map((item) => (
              <div key={item.label}>
                <span>{item.label}</span>
                <div><i style={{ width: `${Math.min(100, item.count * 10)}%`, background: item.color }} /></div>
                <b>{item.count}</b>
              </div>
            ))}
          </div>
          <div className="summary-rule" />
          <div className="distribution-heading"><strong>What this run did</strong><span>Measured time</span></div>
          <div className="element-bars">
            {analysis.stages.map((stage) => (
              <div key={stage.stage}>
                <span>{STAGE_LABELS[stage.stage]}</span>
                <i><b style={{ width: `${Math.min(100, ((stage.seconds ?? 0) / (analysis.totalSeconds || 1)) * 100)}%` }} /></i>
                <small>{stage.seconds === null ? '—' : formatSeconds(stage.seconds)}</small>
              </div>
            ))}
          </div>
          <div className="details-panel-footer">
            <span>
              <Cloud size={12} />{' '}
              {analysis.source === 'firebase' ? 'FROM FIREBASE' : 'FROM THE API'}
            </span>
            <span>{new Date(analysis.completedAt ?? analysis.startedAt).toLocaleString()}</span>
          </div>
        </aside>
      </div>

      <section className="anomalies-panel">
        <div className="panel-heading">
          <div><SectionLabel number="03">DETECTED AREAS</SectionLabel><h3>Deviation regions <span>{regions.length}</span></h3></div>
          <div className="anomaly-controls">
            <label className="search-field">
              <Search size={14} />
              <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search regions…" />
            </label>
            <label className="filter-field">
              <SlidersHorizontal size={14} />
              <select value={filter} onChange={(event) => setFilter(event.target.value)}>
                <option>All regions</option>
                {Object.values(REGION_TYPE_LABELS).map((label) => <option key={label}>{label}</option>)}
              </select>
              <ChevronDown size={13} />
            </label>
          </div>
        </div>
        <div className="anomaly-table-wrap">
          <table className="anomaly-table">
            <thead>
              <tr><th>SEVERITY</th><th>REGION</th><th>WHAT THE MODULE REPORTED</th><th>MEAN OFFSET</th><th>MAX OFFSET</th></tr>
            </thead>
            <tbody>
              {regions.map((region) => <RegionRow key={region.id} region={region} />)}
              {regions.length === 0 && (
                <tr>
                  <td colSpan={5} className="empty-table">
                    {ranked.length === 0
                      ? 'This run found no region outside the tolerance it was given.'
                      : 'No region matches this filter.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="anomaly-table-footer">
          <span>
            Showing {regions.length} of {ranked.length} measured regions
            {analysis.regionsTruncated && ' · the saved copy holds the first 200 of this run'}
          </span>
          <button onClick={() => { setFilter('All regions'); setSearch('') }}>Clear filters <ArrowRight size={13} /></button>
        </div>
      </section>
    </>
  )
}

export default function ProjectAnalysisRoute() {
  const { projectId = '' } = useParams()
  const navigate = useNavigate()
  const { notify } = useShell()
  const { session } = useAuth()
  const project = getProject(projectId)
  const workspace = useProjectAnalysis(projectId, {
    notify, token: session?.token, userId: session?.user.id,
  })
  const { analysis, lastCompleted, state, busy, blockedReason, loadError, startError } = workspace
  const [showLastCompleted, setShowLastCompleted] = useState(false)

  if (!project) {
    return (
      <div className="route-state">
        <CircleAlert size={24} />
        <p className="eyebrow">PROJECT NOT FOUND</p>
        <h2>This project isn’t in your workspace.</h2>
        <Link to="/" className="button button-dark">Back to dashboard <ArrowRight size={14} /></Link>
      </div>
    )
  }

  const completed = state === 'completed' && analysis?.metrics
    ? analysis
    : showLastCompleted && lastCompleted?.metrics
      ? lastCompleted
      : null

  async function handleReport() {
    if (!completed || !project) return
    // Only ever written from a run that completed; `completed` is null otherwise.
    try {
      await generateAndOpenReport(
        { datasetId: completed.datasetId, runId: completed.runId, projectId: project.id },
        reportProject(project, project.id),
      )
      notify('Report generated from this run’s archived measurements and heatmap. It is saved under History.')
    } catch (error: unknown) {
      notify(`Could not create the report: ${describeError(error, 'unknown error')}`)
    }
  }

  const startLabel = busy ? 'Analysing…' : state === 'failed' ? 'Run the analysis again' : state === 'completed' ? 'Run a new analysis' : 'Run the analysis'

  return (
    <div className="analysis-page">
      <div className="workspace-breadcrumb">
        <button onClick={() => navigate('/')}><ArrowLeft size={14} /> Projects</button>
        <span>/</span><span>{project.code}</span><span>/</span><strong>{project.name}</strong>
        <StatusBadge status={BADGE[state]} />
      </div>

      <section className="workspace-title">
        <div>
          <SectionLabel number="01">PROJECT ANALYSIS</SectionLabel>
          <h2>{project.name}</h2>
          <p>{project.client} <i>·</i> {project.location} <i>·</i> {project.level}</p>
        </div>
        <div className="workspace-title-actions">
          <div className="file-chips">
            {project.files.map((file) => (
              <span className="file-chip" key={`${file.kind}-${file.name}`}>
                <FileText size={13} />{file.kind}<small>{file.name}</small>
              </span>
            ))}
          </div>
          <div className="workspace-actions">
            <Link className="button button-outline" to={`/projects/${projectId}/point-cloud`}>
              <Boxes size={14} /> Point cloud pipeline
            </Link>
            <button className="button button-outline" onClick={handleReport} disabled={!completed}>
              <ArrowDownToLine size={15} /> Generate report
            </button>
            <button
              className="button button-dark"
              onClick={() => void workspace.start()}
              disabled={busy || state === 'loading' || blockedReason !== null}
            >
              {busy
                ? <><Loader2 size={14} className="spin" /> {startLabel}</>
                : <>{state === 'failed' || state === 'completed' ? <RotateCcw size={14} /> : <Play size={14} fill="currentColor" />} {startLabel}</>}
            </button>
          </div>
        </div>
      </section>

      <div className="measured-notice">
        <span>MEASURED OUTPUT</span>
        Every figure on this page is produced by the FastAPI processing services from this
        project&rsquo;s stored design model and as-built scan, and saved to your Firebase project as
        one run. A project that has not been analysed shows no figures, and a run that failed
        shows the stage that stopped it rather than a result.
      </div>

      {blockedReason && <div className="pipeline-alert"><TriangleAlert size={15} /> {blockedReason}</div>}
      {loadError && <div className="pipeline-alert"><CircleAlert size={15} /> {loadError}</div>}
      {startError && <div className="pipeline-alert"><CircleAlert size={15} /> {startError}</div>}
      {analysis?.firebaseReason && (
        <div className="pipeline-alert"><Cloud size={15} /> {analysis.firebaseReason}</div>
      )}

      {state === 'loading' && (
        <section className="waiting-panel">
          <div className="waiting-icon"><Loader2 size={23} className="spin" /></div>
          <p className="eyebrow">CHECKING FOR SAVED RESULTS</p>
          <h2>Looking for this project’s analysis.</h2>
          <p>Reading the runs saved for this project, from your Firebase project and from the API.</p>
        </section>
      )}

      {state === 'missing' && (
        <section className="waiting-panel">
          <div className="waiting-icon"><ScanLine size={23} /></div>
          <p className="eyebrow">NOT ANALYSED YET</p>
          <h2>No analysis has run for this project.</h2>
          <p>
            {blockedReason
              ? 'Nothing can be measured until that is resolved; the note above says what is missing.'
              : 'Both clouds are stored. Running the analysis preprocesses them, aligns the scan onto the design, then measures where the build differs — and saves what it measured to your Firebase project.'}
          </p>
          <div className="waiting-actions">
            <Link to={`/projects/${projectId}/point-cloud`} className="button button-outline">
              <Boxes size={14} /> Open the pipeline stage by stage
            </Link>
            <button
              className="button button-dark"
              aria-label="Run the analysis for this project"
              onClick={() => void workspace.start()}
              disabled={busy || blockedReason !== null}
            >
              <Play size={14} fill="currentColor" /> Run the analysis <ArrowRight size={15} />
            </button>
          </div>
        </section>
      )}

      {state === 'unavailable' && (
        <section className="waiting-panel">
          <div className="waiting-icon"><CircleAlert size={23} /></div>
          <p className="eyebrow">RESULTS UNAVAILABLE</p>
          <h2>This project’s saved analysis could not be read.</h2>
          <p>
            Neither your Firebase project nor the API could be read, so there is nothing to show.
            Whatever was measured before is still saved; this page will show it again once one of
            them answers.
          </p>
          <div className="waiting-actions">
            <button className="button button-outline" onClick={() => void workspace.reload()}>
              <RotateCcw size={14} /> Try again
            </button>
          </div>
        </section>
      )}

      {state === 'running' && (
        <section className="waiting-panel">
          <div className="waiting-icon"><Loader2 size={23} className="spin" /></div>
          <p className="eyebrow">ANALYSIS RUNNING</p>
          <h2>Processing this project’s clouds.</h2>
          <p>
            Preprocessing, then registration, then deviation detection. Each stage runs on the
            output of the one before it, so the figures appear when the last one reports. Large
            clouds take minutes.
          </p>
          <div className="stage-progress">
            {(['preprocessing', 'registration', 'deviation'] as const).map((stage) => {
              const done = analysis?.stages.find((item) => item.stage === stage)
              return (
                <span className={`stage-badge ${done ? 'stage-done' : 'stage-waiting'}`} key={stage}>
                  {done ? <ClipboardCheck size={13} /> : <Loader2 size={13} className="spin" />}
                  {STAGE_LABELS[stage]}
                  {done?.seconds != null && ` · ${formatSeconds(done.seconds)}`}
                </span>
              )
            })}
          </div>
        </section>
      )}

      {state === 'failed' && analysis && (
        <section className="waiting-panel">
          <div className="waiting-icon"><TriangleAlert size={23} /></div>
          <p className="eyebrow">ANALYSIS FAILED</p>
          <h2>
            {analysis.failedStage
              ? `${STAGE_LABELS[analysis.failedStage]} did not complete.`
              : 'This run did not complete.'}
          </h2>
          <p>{analysis.error ?? 'The run stopped without reporting a reason.'}</p>
          <p>
            Nothing was measured for this run, so no figures are shown for it.
            {lastCompleted
              ? ` The last run that did complete, on ${new Date(lastCompleted.completedAt ?? lastCompleted.startedAt).toLocaleString()}, is still saved under this project.`
              : ' No earlier run has completed for this project.'}
          </p>
          <div className="waiting-actions">
            {lastCompleted && !showLastCompleted && (
              <button className="button button-outline" onClick={() => setShowLastCompleted(true)}>
                <ClipboardCheck size={14} /> Show the last completed analysis
              </button>
            )}
            <Link to={`/projects/${projectId}/point-cloud`} className="button button-outline">
              <Boxes size={14} /> Inspect the stages
            </Link>
            <button
              className="button button-dark"
              aria-label="Run the failed analysis again"
              onClick={() => void workspace.start()}
              disabled={busy || blockedReason !== null}
            >
              <RotateCcw size={14} /> Run the analysis again
            </button>
          </div>
        </section>
      )}

      {completed && state !== 'completed' && (
        <div className="measured-notice">
          <span>EARLIER RUN</span>
          The figures below are from the last analysis that completed, on{' '}
          {new Date(completed.completedAt ?? completed.startedAt).toLocaleString()} — not from the
          attempt that just failed.
        </div>
      )}
      {completed && <CompletedAnalysis analysis={completed} projectId={projectId} />}
    </div>
  )
}
