// The deviation heatmap of the run the workspace is showing, and that run's reports.
//
// The run is named by its own id (runs since archiving) or matched by its completion time
// to its Firestore document (earlier runs). Its heatmap cloud, legend and reports are read
// from that run's archive, never from whatever the dataset's output folder holds now.
import { useEffect, useMemo, useState } from 'react'
import { ExternalLink, FileText, Image as ImageIcon, TriangleAlert } from 'lucide-react'
import SectionLabel from '../common/SectionLabel'
import DeviationHeatmapViewer from './DeviationHeatmapViewer'
import { useAuth } from '../../features/auth/auth'
import { getProject } from '../../features/projects/projects-store'
import {
  describeError, generateAndOpenReport, reportProject, useArchivedRun, useHeatmapCloud, type RunAddress,
} from '../../features/analysis/run-reports'
import { useStageClouds } from '../../features/pointcloud/use-clouds'
import { artifactUrl } from '../../services/api'
import type { DeviationResult, PreprocessingResult, RegistrationResult } from '../../types/project'

interface Props {
  datasetId: string
  projectId: string
  deviation: DeviationResult
  registration: RegistrationResult | null
  preprocessing: PreprocessingResult | null
  ready: boolean
  notify: (message: string) => void
}

/** Find the run behind the dataset's current deviation record. */
function useRunAddress(datasetId: string, projectId: string, deviation: DeviationResult): { address: RunAddress | null; reason: string | null } {
  const { session } = useAuth()
  const userId = session?.user.id
  const [matched, setMatched] = useState<{ key: string; runId: string | null }>({ key: '', runId: null })
  const key = `${projectId}|${deviation.completedAt}`

  useEffect(() => {
    if (deviation.runId || !userId?.startsWith('firebase:')) return undefined
    let active = true
    import('../../features/projects/firebase-runs')
      .then(({ getProjectRuns }) => getProjectRuns(userId, projectId))
      .then((runs) => {
        const match = runs.find((run) => run.stage === 'deviation' && run.completedAt === deviation.completedAt)
        if (active) setMatched({ key, runId: match?.id ?? null })
      })
      .catch(() => { if (active) setMatched({ key, runId: null }) })
    return () => { active = false }
  }, [deviation.completedAt, deviation.runId, key, projectId, userId])

  if (deviation.runId) return { address: { datasetId, runId: deviation.runId, projectId }, reason: null }
  if (!userId?.startsWith('firebase:')) return { address: null, reason: 'This run predates per-run archiving and is not saved to a Firebase account, so its heatmap cannot be matched to a run record.' }
  if (matched.key !== key) return { address: null, reason: null }
  if (!matched.runId) return { address: null, reason: 'This run predates per-run archiving and has no matching record in Firebase, so its heatmap cannot be tied to a saved run. Run deviation detection again to archive it.' }
  return { address: { datasetId, runId: matched.runId, completedAt: deviation.completedAt, projectId }, reason: null }
}

export default function DeviationHeatmapSection({ datasetId, projectId, deviation, registration, preprocessing, ready, notify }: Props) {
  const { address, reason } = useRunAddress(datasetId, projectId, deviation)
  const archived = useArchivedRun(address)
  const run = archived.run
  const heatmap = useHeatmapCloud(run)
  // The design as this run compared it: registration holds the design fixed, and a newer
  // registration would have dropped this deviation record, so the aligned design is this run's.
  const aligned = useStageClouds(datasetId, 'aligned', { ready, result: preprocessing, registration, enabled: Boolean(run?.files.heatmapCloud) })
  const design = useMemo(() => aligned.clouds.find((item) => item.kind === 'design')?.cloud ?? null, [aligned.clouds])
  const [generating, setGenerating] = useState(false)

  async function generate() {
    if (!address) return
    setGenerating(true)
    try {
      await generateAndOpenReport(address, reportProject(getProject(projectId), projectId))
      archived.reload()
      notify('Report generated from this run’s archived measurements and heatmap.')
    } catch (error: unknown) {
      notify(`Could not generate the report: ${describeError(error, 'unknown error')}`)
    } finally {
      setGenerating(false)
    }
  }

  const resolving = !address && !reason
  const tolerance = deviation.summary.thresholdM

  return (
    <section className="pipeline-section heatmap-section" aria-labelledby="heatmap-heading">
      <div className="panel-heading">
        <div>
          <SectionLabel number="05">DEVIATION HEATMAP</SectionLabel>
          <h3 id="heatmap-heading">The scan coloured by its distance to the design</h3>
        </div>
        {run && <span className="stage-badge stage-note">Run {run.runId.slice(0, 10)} · {new Date(run.completedAt).toLocaleString()}</span>}
      </div>
      <p className="stage-intro">
        Drawn by the Student 3 deviation module for this run: each point is a scan point it compared, in the
        colour its heatmap gave that point&rsquo;s absolute deviation. Switch to <em>Tolerance check</em> to grey
        out every point within the {(tolerance * 1000).toFixed(0)} mm tolerance and see only what lies beyond it.
      </p>

      {reason && <div className="pipeline-alert"><TriangleAlert size={15} /> {reason}</div>}
      {archived.error && <div className="pipeline-alert"><TriangleAlert size={15} /> {archived.error}</div>}
      {run?.reproduction && <div className="pipeline-alert"><TriangleAlert size={15} /> {run.reproduction}</div>}
      {run && !run.files.heatmapCloud && !run.reproduction && (
        <div className="pipeline-alert"><TriangleAlert size={15} /> This run did not keep a heatmap cloud; its measurements above still stand.</div>
      )}

      {(resolving || archived.loading || run?.files.heatmapCloud) && (
        <DeviationHeatmapViewer
          cloud={heatmap.cloud}
          legend={run?.heatmap ?? deviation.heatmap ?? null}
          toleranceM={tolerance}
          regions={run?.regions ?? deviation.regions}
          design={design}
          loading={resolving || archived.loading || heatmap.loading}
          error={heatmap.error}
          comparedPoints={deviation.summary.scanPointsAnalyzed}
        />
      )}

      {run && (
        <div className="heatmap-report-row">
          <div>
            <strong>Reports for this run</strong>
            {run.reports.length === 0
              ? <small>No report has been generated for this run yet.</small>
              : (
                <ul>
                  {run.reports.slice(0, 4).map((report) => (
                    <li key={report.reportId}>
                      <a href={artifactUrl.report(run.datasetId, run.runId, report.reportId)} target="_blank" rel="noreferrer">
                        <FileText size={13} /> {report.generatedAt ? new Date(report.generatedAt).toLocaleString() : report.reportId}
                      </a>
                    </li>
                  ))}
                </ul>
              )}
          </div>
          <div className="workspace-actions">
            {run.files.heatmapImage && (
              <a className="button button-outline" href={artifactUrl.runFile(run.datasetId, run.runId, 'heatmapImage')} target="_blank" rel="noreferrer">
                <ImageIcon size={14} /> Heatmap image
              </a>
            )}
            {run.files.heatmap && (
              <a className="button button-outline" href={artifactUrl.runFile(run.datasetId, run.runId, 'heatmap')} target="_blank" rel="noreferrer">
                <ExternalLink size={14} /> Interactive Plotly heatmap
              </a>
            )}
            <button className="button button-dark" disabled={generating} onClick={() => void generate()}>
              <FileText size={14} /> {generating ? 'Generating…' : 'Generate report'}
            </button>
          </div>
        </div>
      )}
    </section>
  )
}
