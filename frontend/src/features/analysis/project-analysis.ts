// The analysis a project actually has, and how to start a new one.
//
// There are two places a completed run can be read from, and this module treats them as
// one. Firestore holds what the backend published under
// `users/{uid}/projects/{projectId}/runs`, which is what makes a run started on one
// machine visible on another; the backend's own dataset workspace holds the same run on
// the machine it ran on, and is what a client with no Firebase account still sees. The
// newer of the two is used, and the page is told which it was.
//
// Nothing here computes a measurement. Every figure comes from the backend's
// `AnalysisRun.metrics`, which the processing modules produced; a run that did not
// complete carries no metrics and none are substituted for it.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from '../../services/api'
import { toDatasetId } from '../pointcloud/point-cloud'
import { SEVERITY_RANK } from '../pointcloud/stages'
import { getProject, saveProject } from '../projects/projects-store'
import type { SyncedAnalysisRun } from '../projects/firebase-runs'
import type {
  AnalysisMetrics, AnalysisRun, AnalysisStageName, AnalysisStageOutcome, AnalysisStatus,
  DatasetState, DeviationRegion, FirebaseArtifact,
} from '../../types/project'

/** One run, however it was read back. */
export interface ProjectAnalysis {
  runId: string
  projectId: string
  datasetId: string
  status: AnalysisStatus
  startedAt: string
  completedAt: string | null
  totalSeconds: number | null
  stages: AnalysisStageOutcome[]
  failedStage: AnalysisStageName | null
  error: string | null
  /** Null unless the run completed. A run that measured nothing reports nothing. */
  metrics: AnalysisMetrics | null
  regions: DeviationRegion[]
  /** True when the run held more regions than one Firestore document can carry. */
  regionsTruncated: boolean
  /** Where these figures were read from, so the page can say so. */
  source: 'backend' | 'firebase'
  /**
   * Why this run was not saved to Firebase, when it was not. Null when it was, and null
   * for a run read back out of Firebase, which by definition reached it.
   */
  firebaseReason: string | null
  /** Downloadable copies in Cloud Storage, when a bucket is configured. */
  downloads: FirebaseArtifact[]
}

/**
 * What the project page is showing.
 *
 * `missing` is a project that has never been analysed, which is not an error and not a
 * zero result. `unavailable` means neither source could be read, which is also not a
 * zero result: nothing is shown rather than an empty analysis.
 */
export type ProjectAnalysisState =
  | 'loading'
  | 'missing'
  | 'running'
  | 'completed'
  | 'failed'
  | 'unavailable'

function fromBackend(run: AnalysisRun): ProjectAnalysis {
  return {
    runId: run.runId,
    projectId: run.projectId,
    datasetId: run.datasetId,
    status: run.status,
    startedAt: run.startedAt,
    completedAt: run.completedAt,
    totalSeconds: run.totalSeconds,
    stages: run.stages,
    failedStage: run.failedStage,
    error: run.error,
    metrics: run.status === 'completed' ? run.metrics : null,
    regions: run.deviation?.regions ?? [],
    regionsTruncated: false,
    source: 'backend',
    firebaseReason: run.firebase && !run.firebase.synced ? run.firebase.reason : null,
    downloads: run.firebase?.artifacts ?? [],
  }
}

function fromFirebase(run: SyncedAnalysisRun): ProjectAnalysis {
  return {
    runId: run.runId,
    projectId: run.projectId,
    datasetId: run.datasetId,
    status: run.status,
    startedAt: run.startedAt,
    completedAt: run.completedAt,
    totalSeconds: run.totalSeconds,
    stages: run.stages,
    failedStage: run.failedStage,
    error: run.error,
    metrics: run.metrics,
    regions: run.regions,
    regionsTruncated: run.regionsTruncated,
    source: 'firebase',
    firebaseReason: null,
    downloads: run.artifacts,
  }
}

/** What one source holds: its newest run, and its newest run that completed. */
interface SavedRuns {
  latest: ProjectAnalysis | null
  completed: ProjectAnalysis | null
}

/** The later of two runs, preferring the shared copy when they started together. */
function newer(a: ProjectAnalysis | null, b: ProjectAnalysis | null): ProjectAnalysis | null {
  if (!a) return b
  if (!b) return a
  return b.startedAt > a.startedAt ? b : a
}

/**
 * Keep the project record in this browser in step with what a run measured.
 *
 * The dashboard row and this page would otherwise disagree about whether a project has
 * been analysed. Only a completed run writes here, and only its own figures: a failed
 * run leaves the record showing the last run that did measure something.
 */
function syncProjectRecord(projectId: string, metrics: AnalysisMetrics): void {
  try {
    const project = getProject(projectId)
    if (!project) return
    const next = {
      ...project,
      status: 'Completed' as const,
      updatedAt: 'Just now',
      conformance: metrics.withinTolerancePercent,
      deviations: metrics.deviatingRegions,
      maxDeviationMm: metrics.maxDeviationMm ?? 0,
      points: metrics.pointsCompared,
      registrationRms: metrics.registrationRmseMm ?? 0,
    }
    if (
      project.status === next.status
      && project.conformance === next.conformance
      && project.deviations === next.deviations
      && project.points === next.points
    ) return
    saveProject(next)
  } catch {
    // The record is a convenience for the dashboard; failing to update it must not stop
    // the page showing the run that was actually measured.
  }
}

/** Regions worth listing: worst severity first, largest deviation first within a tier. */
export function rankRegions(regions: DeviationRegion[]): DeviationRegion[] {
  return [...regions].sort((a, b) =>
    SEVERITY_RANK[b.severity] - SEVERITY_RANK[a.severity]
    || Math.abs(b.meanDeviationM) - Math.abs(a.meanDeviationM))
}


export interface ProjectAnalysisWorkspace {
  state: ProjectAnalysisState
  analysis: ProjectAnalysis | null
  /**
   * The newest run that completed, when it is not the newest run.
   *
   * A failed attempt does not take the last measured result away: it is still saved under
   * the project and still readable here, so the page can offer it beside the failure
   * instead of leaving the project looking as though it had never been analysed.
   */
  lastCompleted: ProjectAnalysis | null
  datasetId: string
  /** Whether both clouds are stored and the processing modules can be imported. */
  dataset: DatasetState | null
  /** Why an analysis cannot be started right now, or null when it can. */
  blockedReason: string | null
  /** True while a run this page started is in flight; also what blocks a second start. */
  busy: boolean
  /** Why the saved analysis could not be read. The page shows no figures in that case. */
  loadError: string | null
  /** Why starting a run failed, as the backend reported it. */
  startError: string | null
  start: () => Promise<void>
  reload: () => Promise<void>
}

interface Handlers {
  notify: (message: string) => void
  /** The signed-in session token; the backend publishes the run to that user's project. */
  token?: string
  /** The signed-in user id, when it is a Firebase one. Only then can Firestore be read. */
  userId?: string
}

function describe(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message
  return error instanceof Error ? error.message : fallback
}

export function useProjectAnalysis(
  projectId: string,
  { notify, token, userId }: Handlers,
): ProjectAnalysisWorkspace {
  const datasetId = useMemo(() => toDatasetId(projectId), [projectId])
  const [analysis, setAnalysis] = useState<ProjectAnalysis | null>(null)
  const [lastCompleted, setLastCompleted] = useState<ProjectAnalysis | null>(null)
  const [dataset, setDataset] = useState<DatasetState | null>(null)
  const [state, setState] = useState<ProjectAnalysisState>('loading')
  const [loadError, setLoadError] = useState<string | null>(null)
  const [startError, setStartError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const live = useRef(true)

  useEffect(() => {
    live.current = true
    return () => { live.current = false }
  }, [])

  const reload = useCallback(async () => {
    setState('loading')
    const firebaseUser = userId?.startsWith('firebase:') ? userId : undefined

    // Both lookups run; a project with no analysis is not an error in either, and a
    // failure in one must not hide a run the other can still show.
    const [saved, stored, nextDataset] = await Promise.all([
      firebaseUser
        ? import('../projects/firebase-runs')
          .then(({ getProjectAnalysisRuns }) => getProjectAnalysisRuns(firebaseUser, projectId))
          .then((runs): SavedRuns => ({
            latest: runs[0] ? fromFirebase(runs[0]) : null,
            completed: (() => {
              const done = runs.find((run) => run.status === 'completed' && run.metrics)
              return done ? fromFirebase(done) : null
            })(),
          }))
          .catch((cause: unknown) => new Error(describe(cause, 'Could not read saved runs from Firebase.')))
        : Promise.resolve({ latest: null, completed: null } satisfies SavedRuns),
      api.pointCloud.analysis(datasetId)
        .then((run): SavedRuns => {
          const converted = fromBackend(run)
          return { latest: converted, completed: converted.status === 'completed' ? converted : null }
        })
        .catch((cause: unknown) => (
          cause instanceof ApiError && cause.status === 404
            ? { latest: null, completed: null } satisfies SavedRuns
            : new Error(describe(cause, 'Could not read the saved analysis from the API.'))
        )),
      api.pointCloud.state(datasetId).catch(() => null),
    ])
    if (!live.current) return

    const problems = [saved, stored].filter((item): item is Error => item instanceof Error)
    const fromSaved = saved instanceof Error ? null : saved
    const fromStored = stored instanceof Error ? null : stored
    const found = newer(fromSaved?.latest ?? null, fromStored?.latest ?? null)
    const completed = newer(fromSaved?.completed ?? null, fromStored?.completed ?? null)

    if (completed?.metrics) syncProjectRecord(projectId, completed.metrics)

    setDataset(nextDataset)
    setAnalysis(found)
    setLastCompleted(completed && completed.runId !== found?.runId ? completed : null)
    // A lookup that failed is only worth reporting when it left nothing to show; when a
    // run was read from the other source, the figures on the page are that run's own.
    setLoadError(found || problems.length === 0 ? null : problems.map((item) => item.message).join(' '))
    setState(found ? found.status : problems.length ? 'unavailable' : 'missing')
  }, [datasetId, projectId, userId])

  useEffect(() => { void reload() }, [reload])

  const blockedReason = useMemo(() => {
    if (!dataset) return 'The SiteTwin API could not be reached, so no analysis can be started.'
    if (!dataset.ready) {
      return 'Both the design model and the as-built scan have to be stored for this project before an analysis can run.'
    }
    if (!dataset.moduleAvailable) return 'The API cannot import the preprocessing module.'
    if (!dataset.registrationAvailable) return 'The API cannot import the registration module.'
    if (!dataset.deviationAvailable) return 'The API cannot import the deviation module.'
    return null
  }, [dataset])

  const start = useCallback(async () => {
    if (busy || blockedReason) return
    setBusy(true)
    setStartError(null)
    setState('running')
    try {
      const run = await api.pointCloud.runAnalysis(datasetId, { projectId }, token)
      if (!live.current) return
      const next = fromBackend(run)
      setAnalysis(next)
      setState(next.status)
      // A run that failed leaves the last completed one as the project's saved result.
      setLastCompleted((current) => (next.status === 'completed' ? null : current ?? analysis))
      if (next.status === 'completed') {
        if (next.metrics) syncProjectRecord(projectId, next.metrics)
        notify(`Analysis completed in ${(next.totalSeconds ?? 0).toFixed(2)} s.`)
      } else {
        notify(`Analysis failed during ${next.failedStage ?? 'processing'}. No results were saved for it.`)
      }
    } catch (cause: unknown) {
      if (!live.current) return
      // Nothing is invented for a run that never produced a result: the page falls back
      // to whatever was saved before, and says why this attempt did not run.
      setStartError(describe(cause, 'The analysis could not be started.'))
      await reload()
    } finally {
      if (live.current) setBusy(false)
    }
  }, [analysis, blockedReason, busy, datasetId, notify, projectId, reload, token])

  return {
    state,
    analysis,
    lastCompleted,
    datasetId,
    dataset,
    blockedReason,
    busy,
    loadError,
    startError,
    start,
    reload,
  }
}
