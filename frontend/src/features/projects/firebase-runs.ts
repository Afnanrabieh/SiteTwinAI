// Reads the pipeline runs the backend published to Firestore.
//
// A completed registration or deviation run is written by the FastAPI service under
// `users/{uid}/projects/{projectId}/runs`, together with links to the files it produced.
// Reading them back here is what makes a run visible on a machine other than the one it
// ran on. Every value in a run document was measured by a processing module; nothing in
// this file computes a figure of its own.
import { collection, getDocs, limit, query } from 'firebase/firestore'
import { db } from '../auth/firebase'
import { getFirebaseUid, toFirebaseProject, type FirebaseProjectRecord } from './firebase-projects'
import type {
  AnalysisArtifact, AnalysisMetrics, AnalysisStageName, AnalysisStageOutcome,
  AnalysisStatus, DeviationParameters, DeviationRegion, DeviationSummary, FirebaseArtifact,
  RegistrationMetrics, RegistrationMethod, RegistrationVerdict, TransformationMagnitude,
} from '../../types/project'

/** Projects read per overview, and runs per project. */
const PROJECT_LIMIT = 100
const RUN_LIMIT = 25

interface SyncedRunBase {
  id: string
  projectId: string
  datasetId: string
  completedAt: string
  syncedAt: string | null
  artifacts: FirebaseArtifact[]
}

/**
 * A whole-pipeline run as the backend published it.
 *
 * Unlike a stage run, this document is written twice: once when the run starts, so a
 * page can see that an analysis is in flight, and once when it ends. A run with
 * `status: 'running'` therefore has no `completedAt` and no metrics, and a run with
 * `status: 'failed'` has no metrics either -- a run that measured nothing has nothing
 * to report, and the UI must never fill that in.
 *
 * The document is narrower than the run the API returns: it holds the metrics, the stage
 * history, the regions and the parameters they were measured with. The clouds, the
 * per-cloud preprocessing tables and the transformation matrix stay on the backend's disk
 * and in Cloud Storage, referenced by name. See `analysis_document` in
 * `backend/app/services/firebase_sync.py`.
 */
export interface SyncedAnalysisRun {
  id: string
  stage: 'analysis'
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
  metrics: AnalysisMetrics | null
  /** The deviation regions this run measured, as the module classified them. */
  regions: DeviationRegion[]
  /** The tolerance and clustering settings the regions were measured with. */
  parameters: DeviationParameters | null
  /** The files the run wrote, as the backend referenced them on its own disk. */
  references: AnalysisArtifact[]
  /** The same files in Cloud Storage, when a bucket is configured. */
  artifacts: FirebaseArtifact[]
  /** True when the run held more regions than one Firestore document can carry. */
  regionsTruncated: boolean
  syncedAt: string | null
}

export type SyncedRun =
  | SyncedAnalysisRun
  | (SyncedRunBase & {
      stage: 'registration'
      method: RegistrationMethod
      before: RegistrationMetrics
      after: RegistrationMetrics
      verdict: RegistrationVerdict
      movement: TransformationMagnitude
    })
  | (SyncedRunBase & {
      stage: 'deviation'
      summary: DeviationSummary
      parameters: DeviationParameters
      regionCount: number
      /** True when the run held more regions than one Firestore document can carry. */
      regionsTruncated: boolean
    })

function asArtifacts(value: unknown): FirebaseArtifact[] {
  return Array.isArray(value) ? (value as FirebaseArtifact[]) : []
}

function asReferences(value: unknown): AnalysisArtifact[] {
  return Array.isArray(value) ? (value as AnalysisArtifact[]) : []
}

/**
 * One analysis document, or null when it is not one.
 *
 * `metrics` is only accepted from a run that says it completed. A document that claims
 * to be running or failed but carries figures anyway is read as having none, so a
 * half-written run can never be shown as a result.
 */
function toAnalysisRun(
  id: string,
  projectId: string,
  data: Record<string, unknown>,
): SyncedAnalysisRun | null {
  if (data.stage !== 'analysis') return null
  const status = data.status
  if (status !== 'running' && status !== 'completed' && status !== 'failed') return null
  const startedAt = typeof data.startedAt === 'string' ? data.startedAt : ''
  if (!startedAt) return null

  return {
    id,
    stage: 'analysis',
    runId: typeof data.runId === 'string' ? data.runId : id,
    projectId,
    datasetId: typeof data.datasetId === 'string' ? data.datasetId : projectId,
    status,
    startedAt,
    completedAt: typeof data.completedAt === 'string' ? data.completedAt : null,
    totalSeconds: typeof data.totalSeconds === 'number' ? data.totalSeconds : null,
    stages: Array.isArray(data.stages) ? (data.stages as AnalysisStageOutcome[]) : [],
    failedStage: (typeof data.failedStage === 'string' ? data.failedStage : null) as AnalysisStageName | null,
    error: typeof data.error === 'string' ? data.error : null,
    metrics: status === 'completed' && data.metrics ? (data.metrics as AnalysisMetrics) : null,
    regions: Array.isArray(data.regions) ? (data.regions as DeviationRegion[]) : [],
    parameters: (data.parameters ?? null) as DeviationParameters | null,
    references: asReferences(data.references),
    artifacts: asArtifacts(data.artifacts),
    regionsTruncated: data.regionsTruncated === true,
    syncedAt: typeof data.syncedAt === 'string' ? data.syncedAt : null,
  }
}

/** Only documents that carry the fields a stage needs are returned. */
function toRun(id: string, projectId: string, data: Record<string, unknown>): SyncedRun | null {
  const analysis = toAnalysisRun(id, projectId, data)
  if (analysis) return analysis

  const base: SyncedRunBase = {
    id,
    projectId,
    datasetId: typeof data.datasetId === 'string' ? data.datasetId : projectId,
    completedAt: typeof data.completedAt === 'string' ? data.completedAt : '',
    syncedAt: typeof data.syncedAt === 'string' ? data.syncedAt : null,
    artifacts: asArtifacts(data.artifacts),
  }
  if (!base.completedAt) return null

  if (data.stage === 'registration' && data.before && data.after && data.verdict) {
    return {
      ...base,
      stage: 'registration',
      method: data.method === 'fpfh' ? 'fpfh' : 'gravity',
      before: data.before as RegistrationMetrics,
      after: data.after as RegistrationMetrics,
      verdict: data.verdict as RegistrationVerdict,
      movement: (data.movement ?? { rotationDegrees: 0, translationMeters: 0 }) as TransformationMagnitude,
    }
  }
  if (data.stage === 'deviation' && data.summary) {
    return {
      ...base,
      stage: 'deviation',
      summary: data.summary as DeviationSummary,
      parameters: data.parameters as DeviationParameters,
      regionCount: Array.isArray(data.regions) ? data.regions.length : 0,
      regionsTruncated: data.regionsTruncated === true,
    }
  }
  return null
}

/** The signed-in user's projects and every run published under them. */
export interface FirebaseOverview {
  projects: FirebaseProjectRecord[]
  /** Newest first. */
  runs: SyncedRun[]
}

/**
 * Every project document and every published run for this user, in one pass.
 *
 * Runs are read per project rather than with one collection-group query, so the
 * Firestore rules in firestore.rules are enough and no extra index is needed. Only the
 * user's own path is read: `users/{uid}/projects/{projectId}/runs/{runId}`.
 */
export async function getFirebaseOverview(userId: string): Promise<FirebaseOverview> {
  const uid = getFirebaseUid(userId)
  const projects = await getDocs(query(collection(db, 'users', uid, 'projects'), limit(PROJECT_LIMIT)))

  const perProject = await Promise.all(projects.docs.map(async (project) => {
    const runs = await getDocs(query(collection(project.ref, 'runs'), limit(RUN_LIMIT)))
    return runs.docs
      .map((run) => toRun(run.id, project.id, run.data()))
      .filter((run): run is SyncedRun => run !== null)
  }))

  return {
    projects: projects.docs.map((project) => toFirebaseProject(project.id, project.data())),
    runs: perProject.flat().sort((a, b) => runTime(b).localeCompare(runTime(a))),
  }
}

/** Every published run for this user, newest first. */
export async function getSyncedRuns(userId: string): Promise<SyncedRun[]> {
  return (await getFirebaseOverview(userId)).runs
}

/** When a run happened, for ordering: a run still in flight is ordered by its start. */
export function runTime(run: SyncedRun): string {
  return run.stage === 'analysis' ? run.completedAt ?? run.startedAt : run.completedAt
}

/**
 * Every whole-pipeline run published for one project, newest first.
 *
 * This is what a project page reads when it is reopened: the saved analysis comes from
 * Firestore, so a run started on one machine is visible on another. Reading one
 * project's own subcollection keeps firestore.rules sufficient and needs no index.
 */
export async function getProjectAnalysisRuns(
  userId: string,
  projectId: string,
): Promise<SyncedAnalysisRun[]> {
  const uid = getFirebaseUid(userId)
  const snapshot = await getDocs(
    query(collection(db, 'users', uid, 'projects', projectId, 'runs'), limit(RUN_LIMIT)),
  )
  return snapshot.docs
    .map((run) => toAnalysisRun(run.id, projectId, run.data()))
    .filter((run): run is SyncedAnalysisRun => run !== null)
    .sort((a, b) => (b.completedAt ?? b.startedAt).localeCompare(a.completedAt ?? a.startedAt))
}

/** Every published run of one project, of any stage, newest first. */
export async function getProjectRuns(userId: string, projectId: string): Promise<SyncedRun[]> {
  const uid = getFirebaseUid(userId)
  const snapshot = await getDocs(
    query(collection(db, 'users', uid, 'projects', projectId, 'runs'), limit(RUN_LIMIT)),
  )
  return snapshot.docs
    .map((run) => toRun(run.id, projectId, run.data()))
    .filter((run): run is SyncedRun => run !== null)
    .sort((a, b) => runTime(b).localeCompare(runTime(a)))
}
