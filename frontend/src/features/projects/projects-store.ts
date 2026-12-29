// The project records this browser knows about.
//
// For a signed-in Firebase user the records in Firestore are the source of truth; this
// store is the local copy the project pages and the header read synchronously. It starts
// empty: there is no seed data, and nothing is shown for a project the user did not make.
import type { Project } from './projects'

const STORAGE_KEY = 'sitetwin.demo-projects.v1'

/**
 * Ids of the illustrative records earlier versions seeded this store with. A browser that
 * ran one of those versions still holds them in localStorage, so they are removed when
 * read. A record the user uploaded files for is never one of them, whatever its id.
 */
const LEGACY_SAMPLE_IDS = new Set([
  'prj-1042', 'prj-1038', 'prj-1035', 'prj-1031', 'prj-1029', 'prj-1024',
  'prj-1020', 'prj-1018', 'prj-1015', 'prj-1011', 'prj-1008', 'prj-1003',
])

function isLegacySample(project: Project): boolean {
  return LEGACY_SAMPLE_IDS.has(project.id) && project.uploadStatus !== 'uploaded' && !project.datasetId
}

function writeProjects(projects: Project[]): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(projects))
}

function readProjects(): Project[] {
  const saved = localStorage.getItem(STORAGE_KEY)
  if (!saved) return []
  const parsed: unknown = JSON.parse(saved)
  if (!Array.isArray(parsed)) throw new Error('Saved projects have an invalid format.')
  const projects = parsed as Project[]
  const kept = projects.filter((project) => !isLegacySample(project))
  if (kept.length !== projects.length) writeProjects(kept)
  return kept
}

export function getProjects(): Project[] {
  return readProjects()
}

export function getProject(id: string): Project | undefined {
  return readProjects().find((project) => project.id === id)
}

/**
 * Create and store a project record.
 *
 * `id` may be supplied by the caller. The New Project form needs it before the record
 * exists, because the dataset id is derived from it and the files are uploaded first:
 * nothing is written here until the backend has confirmed them, so a failed upload
 * leaves no project behind. Omitting it keeps the original generated id.
 */
export function createProject(
  input: Pick<Project, 'name' | 'client' | 'location' | 'level'>
    & Partial<Pick<Project, 'id' | 'datasetId' | 'uploadStatus' | 'createdAt'>>
    & { files?: Project['files'] },
): Project {
  const project: Project = {
    ...input,
    id: input.id ?? `project-${Date.now().toString(36)}`,
    code: `ST-${Math.floor(100 + Math.random() * 900)}`,
    updatedAt: 'Just now',
    status: 'Pending',
    deviations: 0,
    maxDeviationMm: 0,
    conformance: 0,
    points: 0,
    registrationRms: 0,
    files: input.files ?? [],
    createdAt: input.createdAt ?? new Date().toISOString(),
  }
  writeProjects([project, ...readProjects()])
  return project
}

export function saveProject(project: Project): void {
  const projects = readProjects()
  const index = projects.findIndex((item) => item.id === project.id)
  if (index >= 0) projects[index] = project
  else projects.unshift(project)
  writeProjects(projects)
}

/** Forget a deleted project, so the header menu and project pages stop offering it. */
export function removeProject(id: string): void {
  writeProjects(readProjects().filter((project) => project.id !== id))
}

/**
 * Bring the local copy in step with the projects read from Firestore.
 *
 * Each Firestore record replaces the local one with the same id, so a project created on
 * another machine can be opened here. Local records Firestore does not hold are kept:
 * a project whose Firebase save failed still exists in this browser, and removing it
 * would lose the only record of its uploaded files.
 */
export function cacheProjects(remote: Project[]): void {
  const byId = new Map(readProjects().map((project) => [project.id, project]))
  for (const project of remote) byId.set(project.id, { ...byId.get(project.id), ...project })
  writeProjects([...byId.values()])
}
