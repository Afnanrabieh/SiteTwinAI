import { collection, doc, setDoc } from 'firebase/firestore'
import { db } from '../auth/firebase'
import type { Project } from './projects'

export function getFirebaseUid(userId: string): string {
  return userId.startsWith('firebase:') ? userId.slice('firebase:'.length) : userId
}

function projectCollection(userId: string) {
  return collection(db, 'users', getFirebaseUid(userId), 'projects')
}

/**
 * Store one project's metadata.
 *
 * Firestore holds the project's fields and the names of the files the backend stored —
 * `datasetId`, each file's original and stored name, and its size. It never holds
 * point-cloud contents: those stay on disk in the dataset workspace, where the
 * preprocessing, registration and deviation services read them.
 */
export async function saveFirebaseProject(userId: string, project: Project): Promise<void> {
  const now = new Date().toISOString()
  await setDoc(doc(projectCollection(userId), project.id), {
    ...project,
    createdAt: project.createdAt ?? now,
    updatedAt: now,
    analysisIsDemo: false,
  })
}

/** What the backend recorded on the project document about its newest whole-pipeline run. */
export interface FirebaseProjectRecord extends Project {
  lastAnalysisStatus: 'running' | 'completed' | 'failed' | null
  lastAnalysisAt: string | null
}

const finite = (value: unknown, fallback = 0): number =>
  typeof value === 'number' && Number.isFinite(value) ? value : fallback
const text = (value: unknown, fallback = ''): string => (typeof value === 'string' ? value : fallback)

/**
 * One project document as the app's project record.
 *
 * Two writers share the document: the New Project form stores the whole record, and the
 * backend merges in the summary of each completed analysis (see `_project_summary` in
 * `backend/app/services/firebase_sync.py`). A document the backend created alone, for a
 * project whose own save failed, has only an id; it keeps that id as its name rather than
 * being given an invented one. Measured fields the backend stores as null are read as 0
 * here only because the record type requires a number; the dashboard and the project
 * page read figures from the run documents, never from these fields.
 */
export function toFirebaseProject(id: string, data: Record<string, unknown>): FirebaseProjectRecord {
  const status = data.status
  const last = data.lastAnalysisStatus
  return {
    id,
    name: text(data.name, id) || id,
    code: text(data.code),
    client: text(data.client),
    location: text(data.location),
    level: text(data.level),
    updatedAt: text(data.updatedAt),
    createdAt: typeof data.createdAt === 'string' ? data.createdAt : undefined,
    status: status === 'Completed' || status === 'Processing' || status === 'Failed' ? status : 'Pending',
    deviations: finite(data.deviations),
    maxDeviationMm: finite(data.maxDeviationMm),
    conformance: finite(data.conformance),
    points: finite(data.points),
    registrationRms: finite(data.registrationRms),
    files: Array.isArray(data.files) ? (data.files as Project['files']) : [],
    datasetId: typeof data.datasetId === 'string' ? data.datasetId : undefined,
    uploadStatus: data.uploadStatus === 'uploaded' ? 'uploaded' : 'none',
    lastAnalysisStatus: last === 'running' || last === 'completed' || last === 'failed' ? last : null,
    lastAnalysisAt: typeof data.lastAnalysisAt === 'string' ? data.lastAnalysisAt : null,
  }
}
