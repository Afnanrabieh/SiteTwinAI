// Reads the pipeline runs the backend published to Firestore.
//
// A completed registration or deviation run is written by the FastAPI service under
// `users/{uid}/projects/{projectId}/runs`, together with links to the files it produced.
// Reading them back here is what makes a run visible on a machine other than the one it
// ran on. Every value in a run document was measured by a processing module; nothing in
// this file computes a figure of its own.
import { collection, getDocs, limit, query } from 'firebase/firestore'
import { db } from '../auth/firebase'
import { getFirebaseUid } from './firebase-projects'
import type {
  DeviationParameters, DeviationSummary, FirebaseArtifact, RegistrationMetrics,
  RegistrationMethod, RegistrationVerdict, TransformationMagnitude,
} from '../../types/project'

/** Projects scanned per read, and runs per project. Enough for a session's history. */
const PROJECT_LIMIT = 40
const RUN_LIMIT = 25

interface SyncedRunBase {
  id: string
  projectId: string
  datasetId: string
  completedAt: string
  syncedAt: string | null
  artifacts: FirebaseArtifact[]
}

export type SyncedRun =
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

/** Only documents that carry the fields a stage needs are returned. */
function toRun(id: string, projectId: string, data: Record<string, unknown>): SyncedRun | null {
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

/**
 * Every published run for this user, newest first.
 *
 * Runs are read per project rather than with one collection-group query, so the
 * Firestore rules in firestore.rules are enough and no extra index is needed.
 */
export async function getSyncedRuns(userId: string): Promise<SyncedRun[]> {
  const uid = getFirebaseUid(userId)
  const projects = await getDocs(query(collection(db, 'users', uid, 'projects'), limit(PROJECT_LIMIT)))

  const perProject = await Promise.all(projects.docs.map(async (project) => {
    const runs = await getDocs(query(collection(project.ref, 'runs'), limit(RUN_LIMIT)))
    return runs.docs
      .map((run) => toRun(run.id, project.id, run.data()))
      .filter((run): run is SyncedRun => run !== null)
  }))

  return perProject.flat().sort((a, b) => b.completedAt.localeCompare(a.completedAt))
}
