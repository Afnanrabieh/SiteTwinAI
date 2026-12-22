import { collection, doc, getDocs, setDoc } from 'firebase/firestore'
import { db } from '../auth/firebase'
import type { Project } from './projects'

export interface FirebaseDashboardMetrics {
  totalProjects: number
  scansAnalyzed: number
  deviationsFlagged: number
  averageConformance: number | null
}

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

export async function getFirebaseDashboardMetrics(userId: string): Promise<FirebaseDashboardMetrics> {
  const snapshot = await getDocs(projectCollection(userId))
  const projects = snapshot.docs.map((item) => item.data())
  const analyzed = projects.filter((project) => project.analysisIsDemo !== true && project.status === 'Completed')
  const deviationsFlagged = analyzed.reduce((sum, project) => {
    const count = project.deviations
    return sum + (typeof count === 'number' && Number.isFinite(count) ? count : 0)
  }, 0)
  const conformanceValues = analyzed
    .map((project) => project.conformance)
    .filter((value): value is number => typeof value === 'number' && Number.isFinite(value))

  return {
    totalProjects: projects.length,
    scansAnalyzed: analyzed.length,
    deviationsFlagged,
    averageConformance: conformanceValues.length
      ? conformanceValues.reduce((sum, value) => sum + value, 0) / conformanceValues.length
      : null,
  }
}
